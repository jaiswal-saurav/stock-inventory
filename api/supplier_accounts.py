"""Supplier ledger, bills (bill-wise outstanding), statements and supplier payments."""
from decimal import Decimal, InvalidOperation

from flask import g, jsonify, request
from sqlalchemy import func

from models import Business, Supplier, SupplierLedgerEntry, SupplierPayment, db
from services import party_service, supplier_account_service as svc
from services.clock import business_today
from utils.auth import require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


@api_v1.get("/suppliers/<int:supplier_id>/summary")
@require_permission("supplier_ledger.view")
def supplier_summary(supplier_id):
    party_service.get_party("supplier", g.business_id, supplier_id)
    return ok(svc.supplier_summary(g.business_id, supplier_id))


@api_v1.get("/suppliers/<int:supplier_id>/ledger")
@require_permission("supplier_ledger.view")
def supplier_ledger(supplier_id):
    """GET /suppliers/<id>/ledger?page&page_size&sort=entry_date&order&entry_type&date_from&date_to
    Each row carries the running balance after it (computed over the whole history)."""
    party_service.get_party("supplier", g.business_id, supplier_id)
    sq = svc.ledger_statement(g.business_id, supplier_id)

    def type_filter(stmt, raw):
        return stmt.where(sq.c.entry_type == raw)

    return jsonify(paginate(
        db.select(sq),
        sortable={"entry_date": sq.c.entry_date},
        default_sort="-entry_date",
        searchable=(sq.c.reference_no, sq.c.narration),
        filters={"entry_type": type_filter,
                 "date_from": date_filter(sq.c.entry_date, "date_from", ">="),
                 "date_to": date_filter(sq.c.entry_date, "date_to", "<=")},
        serialize=svc.serialize_entry, tiebreak=sq.c.id, rows=True,
    ))


# --- bills -------------------------------------------------------------------------------

def _bills(supplier_id=None):
    """GET ...?status=open|paid&q&supplier_id&date_from&date_to; sort entry_date, outstanding, amount, supplier."""
    sq = svc.bills_select(g.business_id, supplier_id).subquery()
    today = business_today(g.business_id)

    def status_filter(stmt, raw):
        if raw == "open":
            return stmt.where(sq.c.outstanding > 0)
        if raw == "paid":
            return stmt.where(sq.c.outstanding == 0)
        raise ValidationError("Unknown status", {"status": "invalid"})

    return jsonify(paginate(
        db.select(sq),
        sortable={"entry_date": sq.c.entry_date, "outstanding": sq.c.outstanding, "amount": sq.c.amount,
                  "supplier": sq.c.supplier_name},
        default_sort="entry_date",
        searchable=(sq.c.reference_no, sq.c.supplier_invoice_no, sq.c.supplier_name),
        filters={"status": status_filter,
                 "supplier_id": int_filter(sq.c.supplier_id, "supplier_id"),
                 "date_from": date_filter(sq.c.entry_date, "date_from", ">="),
                 "date_to": date_filter(sq.c.entry_date, "date_to", "<=")},
        serialize=lambda row: svc.serialize_bill(row, today), tiebreak=sq.c.id, rows=True,
    ))


@api_v1.get("/suppliers/<int:supplier_id>/bills")
@require_permission("supplier_ledger.view")
def supplier_bills(supplier_id):
    party_service.get_party("supplier", g.business_id, supplier_id)
    return _bills(supplier_id)


@api_v1.get("/supplier-bills")
@require_permission("supplier_ledger.view")
def all_supplier_bills():
    return _bills()


@api_v1.get("/suppliers/<int:supplier_id>/statement")
@require_permission("supplier_ledger.view")
def supplier_statement(supplier_id):
    """Printable statement: ?date_from&date_to (default: this financial year to today)."""
    supplier = party_service.get_party("supplier", g.business_id, supplier_id)
    data = Validator(dict(request.args)).date("date_from").date("date_to").validate()
    today = business_today(g.business_id)
    date_to = data.get("date_to") or today
    fy_start = today.replace(month=4, day=1) if today.month >= 4 else today.replace(year=today.year - 1, month=4, day=1)
    date_from = data.get("date_from") or fy_start
    if date_from > date_to:
        raise ValidationError("'From' is after 'To'.", {"date_from": "After the end date"})
    base = db.select(SupplierLedgerEntry).where(SupplierLedgerEntry.business_id == g.business_id,
                                                SupplierLedgerEntry.supplier_id == supplier_id)
    opening = db.session.execute(
        db.select(func.coalesce(func.sum(SupplierLedgerEntry.credit - SupplierLedgerEntry.debit), 0))
        .where(SupplierLedgerEntry.business_id == g.business_id, SupplierLedgerEntry.supplier_id == supplier_id,
               SupplierLedgerEntry.entry_date < date_from)).scalar_one()
    entries = db.session.execute(base.where(SupplierLedgerEntry.entry_date.between(date_from, date_to))
                                 .order_by(SupplierLedgerEntry.entry_date, SupplierLedgerEntry.id)).scalars().all()
    balance = Decimal(opening).quantize(Decimal("0.01"))
    rows = []
    for e in entries:
        balance += e.credit - e.debit
        rows.append({"entry_date": e.entry_date.isoformat(), "entry_type": e.entry_type, "reference_no": e.reference_no,
                     "narration": e.narration, "debit": e.debit, "credit": e.credit, "balance": balance})
    sq = svc.bills_select(g.business_id, supplier_id).subquery()
    open_bills = [svc.serialize_bill(r, today) for r in db.session.execute(
        db.select(sq).where(sq.c.outstanding > 0).order_by(sq.c.entry_date, sq.c.id)).all()]
    business = db.session.get(Business, g.business_id)
    return ok({
        "business": {"name": business.name, "gstin": business.gstin, "phone": business.phone,
                     "address": ", ".join(filter(None, [business.address_line1, business.address_line2, business.city,
                                                       business.state, business.pincode]))},
        "supplier": party_service.serialize_party("supplier", supplier),
        "date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "generated_on": today.isoformat(),
        "opening_balance": Decimal(opening).quantize(Decimal("0.01")), "entries": rows,
        "total_debit": sum((r["debit"] for r in rows), Decimal("0.00")),
        "total_credit": sum((r["credit"] for r in rows), Decimal("0.00")),
        "closing_balance": balance, "open_bills": open_bills,
        "advance": svc.unallocated_total(g.business_id, supplier_id),
    })


def _allocations(body):
    raw = body.get("allocations")
    if raw in (None, []):
        return None
    if not isinstance(raw, list) or len(raw) > 200:
        raise ValidationError("Allocations must be a list.", {"allocations": "Must be a list"})
    out = []
    for i, item in enumerate(raw):
        try:
            bill_id, amount = int(item["bill_id"]), Decimal(str(item["amount"]))
        except (KeyError, TypeError, ValueError, InvalidOperation):
            raise ValidationError("Each allocation needs a bill and an amount.", {f"allocations.{i}": "Invalid"})
        if amount != amount.quantize(Decimal("0.01")):
            raise ValidationError("Use at most 2 decimal places.", {f"allocations.{i}.amount": "At most 2 decimals"})
        out.append({"bill_id": bill_id, "amount": amount})
    return out


@api_v1.get("/supplier-payments")
@require_permission("supplier_ledger.view")
def list_supplier_payments():
    """GET /supplier-payments?page&page_size&q&sort&order&status&supplier_id&payment_method_id&date_from&date_to"""
    def status_filter(stmt, raw):
        if raw not in ("posted", "reversed"):
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(SupplierPayment.status == raw)

    return jsonify(paginate(
        db.select(SupplierPayment).join(Supplier, Supplier.id == SupplierPayment.supplier_id)
        .where(SupplierPayment.business_id == g.business_id),
        sortable={"payment_date": SupplierPayment.payment_date, "number": SupplierPayment.id,
                  "amount": SupplierPayment.amount, "supplier": Supplier.name, "status": SupplierPayment.status},
        default_sort="-payment_date",
        searchable=(SupplierPayment.number, SupplierPayment.reference_no, Supplier.name, Supplier.code),
        filters={
            "status": status_filter,
            "supplier_id": int_filter(SupplierPayment.supplier_id, "supplier_id"),
            "payment_method_id": int_filter(SupplierPayment.payment_method_id, "payment_method_id"),
            "date_from": date_filter(SupplierPayment.payment_date, "date_from", ">="),
            "date_to": date_filter(SupplierPayment.payment_date, "date_to", "<="),
        },
        serialize=svc.serialize_payment,
    ))


@api_v1.post("/supplier-payments")
@require_permission("supplier_payments.create")
@atomic_idempotent
def create_supplier_payment():
    body = json_body()
    data = (Validator(body)
            .ref("supplier_id", required=True)
            .ref("payment_method_id", required=True)
            .decimal("amount", required=True, minimum=0.01, maximum=999999999)
            .date("payment_date")
            .string("reference_no", max_length=50)
            .string("notes", max_length=255)
            .validate())
    data["payment_date"] = data.get("payment_date") or business_today(g.business_id)
    if data["payment_date"] > business_today(g.business_id):
        raise ValidationError("Payment date can't be in the future.", {"payment_date": "Can't be in the future"})
    data["allocations"] = _allocations(body)
    payment = svc.create_payment(g.business_id, g.user, data)
    return ok(svc.payment_detail(payment), 201)


@api_v1.get("/supplier-payments/<int:payment_id>")
@require_permission("supplier_ledger.view")
def get_supplier_payment(payment_id):
    return ok(svc.payment_detail(svc.get_payment(g.business_id, payment_id)))


@api_v1.post("/supplier-payments/<int:payment_id>/reverse")
@require_permission("supplier_payments.reverse")
@atomic_idempotent
def reverse_supplier_payment(payment_id):
    data = Validator(json_body()).string("reason", required=True, max_length=200).validate()
    payment = svc.reverse_payment(g.business_id, g.user, payment_id, data["reason"])
    return ok(svc.payment_detail(payment))
