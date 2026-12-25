"""Customer accounts: ledger, bills, statement, outstanding list, receipts and refunds."""
from decimal import Decimal, InvalidOperation

from flask import g, jsonify, request
from sqlalchemy import func

from models import Business, Customer, CustomerLedgerEntry, CustomerPayment, CustomerRefund, db
from services import customer_account_service as svc, party_service
from services.clock import business_today
from utils.auth import require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


def _customer(customer_id):
    return party_service.get_party("customer", g.business_id, customer_id)


@api_v1.get("/customers/<int:customer_id>/summary")
@require_permission("ledger.view")
def customer_account_summary(customer_id):
    _customer(customer_id)
    return ok(svc.customer_summary(g.business_id, customer_id))


@api_v1.get("/customers/<int:customer_id>/ledger")
@require_permission("ledger.view")
def customer_ledger(customer_id):
    """GET /customers/<id>/ledger?page&page_size&sort=entry_date&order&entry_type&date_from&date_to"""
    _customer(customer_id)
    sq = svc.ledger_statement(g.business_id, customer_id)
    return jsonify(paginate(
        db.select(sq), sortable={"entry_date": sq.c.entry_date}, default_sort="-entry_date",
        searchable=(sq.c.reference_no, sq.c.narration),
        filters={"entry_type": lambda stmt, raw: stmt.where(sq.c.entry_type == raw),
                 "date_from": date_filter(sq.c.entry_date, "date_from", ">="),
                 "date_to": date_filter(sq.c.entry_date, "date_to", "<=")},
        serialize=svc.serialize_entry, tiebreak=sq.c.id, rows=True,
    ))


def _bills(customer_id=None):
    sq = svc.bills_select(g.business_id, customer_id).subquery()
    today = business_today(g.business_id)
    due = func.coalesce(sq.c.due_date, sq.c.entry_date)

    def status_filter(stmt, raw):
        if raw == "open":
            return stmt.where(sq.c.outstanding > 0)
        if raw == "overdue":
            return stmt.where(sq.c.outstanding > 0, due < today)
        if raw == "paid":
            return stmt.where(sq.c.outstanding == 0)
        raise ValidationError("Unknown status", {"status": "invalid"})

    return jsonify(paginate(
        db.select(sq),
        sortable={"entry_date": sq.c.entry_date, "due_date": due, "outstanding": sq.c.outstanding,
                  "amount": sq.c.amount, "customer": sq.c.customer_name},
        default_sort="due_date", searchable=(sq.c.reference_no, sq.c.customer_name),
        filters={"status": status_filter, "customer_id": int_filter(sq.c.customer_id, "customer_id"),
                 "date_from": date_filter(sq.c.entry_date, "date_from", ">="),
                 "date_to": date_filter(sq.c.entry_date, "date_to", "<=")},
        serialize=lambda row: svc.serialize_bill(row, today), tiebreak=sq.c.id, rows=True,
    ))


@api_v1.get("/customers/<int:customer_id>/bills")
@require_permission("ledger.view")
def customer_open_bills(customer_id):
    _customer(customer_id)
    return _bills(customer_id)


@api_v1.get("/customer-bills")
@require_permission("ledger.view")
def all_customer_bills():
    return _bills()


@api_v1.get("/receivables")
@require_permission("ledger.view")
def receivables():
    """Customers with a balance: ?q&status=due|overdue|advance|over_limit&sort=balance|overdue|oldest_due|name"""
    sq = svc.receivables_select(g.business_id)
    today = business_today(g.business_id)

    def status_filter(stmt, raw):
        if raw == "due":
            return stmt.where(sq.c.balance > 0)
        if raw == "overdue":
            return stmt.where(sq.c.overdue > 0)
        if raw == "advance":
            return stmt.where(sq.c.balance < 0)
        if raw == "over_limit":
            return stmt.where(sq.c.credit_limit.is_not(None), sq.c.balance > sq.c.credit_limit)
        raise ValidationError("Unknown status", {"status": "invalid"})

    return jsonify(paginate(
        db.select(sq),
        sortable={"balance": sq.c.balance, "overdue": sq.c.overdue, "oldest_due": sq.c.oldest_due, "name": sq.c.name,
                  "last_payment": sq.c.last_payment_date},
        default_sort="-overdue", searchable=(sq.c.name, sq.c.code, sq.c.phone, sq.c.city),
        filters={"status": status_filter},
        serialize=lambda row: svc.serialize_receivable(row, today), tiebreak=sq.c.id, rows=True,
    ))


@api_v1.get("/receivables/summary")
@require_permission("ledger.view")
def receivables_summary():
    sq = svc.receivables_select(g.business_id)
    receivable, overdue, customers, advance = db.session.execute(db.select(
        func.coalesce(func.sum(sq.c.balance).filter(sq.c.balance > 0), 0),
        func.coalesce(func.sum(sq.c.overdue), 0),
        func.count(sq.c.id).filter(sq.c.balance > 0),
        func.coalesce(-func.sum(sq.c.balance).filter(sq.c.balance < 0), 0))).one()
    return ok({"receivable": svc._q(receivable), "overdue": svc._q(overdue), "customers_owing": customers,
               "advances": svc._q(advance)})


@api_v1.get("/customers/<int:customer_id>/statement")
@require_permission("ledger.view")
def customer_statement(customer_id):
    customer = _customer(customer_id)
    data = Validator(dict(request.args)).date("date_from").date("date_to").validate()
    today = business_today(g.business_id)
    date_to = data.get("date_to") or today
    fy_start = today.replace(month=4, day=1) if today.month >= 4 else today.replace(year=today.year - 1, month=4, day=1)
    date_from = data.get("date_from") or fy_start
    if date_from > date_to:
        raise ValidationError("'From' is after 'To'.", {"date_from": "After the end date"})
    e = CustomerLedgerEntry
    scope = (e.business_id == g.business_id, e.customer_id == customer_id)
    opening = svc._q(db.session.execute(db.select(func.coalesce(func.sum(e.debit - e.credit), 0))
                                        .where(*scope, e.entry_date < date_from)).scalar_one())
    entries = db.session.execute(db.select(e).where(*scope, e.entry_date.between(date_from, date_to))
                                 .order_by(e.entry_date, e.id)).scalars().all()
    balance, rows = opening, []
    for x in entries:
        balance += x.debit - x.credit
        rows.append({"entry_date": x.entry_date.isoformat(), "entry_type": x.entry_type, "reference_no": x.reference_no,
                     "narration": x.narration, "debit": x.debit, "credit": x.credit, "balance": balance})
    sq = svc.bills_select(g.business_id, customer_id).subquery()
    open_bills = [svc.serialize_bill(r, today) for r in db.session.execute(
        db.select(sq).where(sq.c.outstanding > 0).order_by(func.coalesce(sq.c.due_date, sq.c.entry_date), sq.c.id)).all()]
    business = db.session.get(Business, g.business_id)
    return ok({
        "business": {"name": business.name, "legal_name": business.legal_name, "gstin": business.gstin,
                     "phone": business.phone,
                     "address": ", ".join(filter(None, [business.address_line1, business.address_line2, business.city,
                                                       business.state, business.pincode]))},
        "customer": party_service.serialize_party("customer", customer),
        "date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "generated_on": today.isoformat(),
        "opening_balance": opening, "entries": rows,
        "total_debit": sum((r["debit"] for r in rows), Decimal("0.00")),
        "total_credit": sum((r["credit"] for r in rows), Decimal("0.00")),
        "closing_balance": balance, "open_bills": open_bills,
        "advance": svc.unallocated_total(g.business_id, customer_id),
        "overdue": sum((b["outstanding"] for b in open_bills if b["overdue_days"] > 0), Decimal("0.00")),
    })


# --- receipts ----------------------------------------------------------------------------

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


def _past_or_today(value, field, label):
    if value > business_today(g.business_id):
        raise ValidationError(f"{label} can't be in the future.", {field: "Can't be in the future"})


@api_v1.get("/payments")
@require_permission("payments.view")
def list_payments():
    """GET /payments?page&page_size&q&sort&order&status&customer_id&payment_method_id&kind&date_from&date_to"""
    from models import PaymentMethod

    def status_filter(stmt, raw):
        if raw not in ("posted", "reversed"):
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(CustomerPayment.status == raw)

    def kind_filter(stmt, raw):
        return stmt.where(PaymentMethod.kind.in_([k for k in raw.split(",") if k]))

    return jsonify(paginate(
        db.select(CustomerPayment).join(Customer, Customer.id == CustomerPayment.customer_id)
        .join(PaymentMethod, PaymentMethod.id == CustomerPayment.payment_method_id)
        .where(CustomerPayment.business_id == g.business_id),
        sortable={"payment_date": CustomerPayment.payment_date, "number": CustomerPayment.id,
                  "amount": CustomerPayment.amount, "customer": Customer.name, "status": CustomerPayment.status},
        default_sort="-payment_date",
        searchable=(CustomerPayment.number, CustomerPayment.reference_no, Customer.name, Customer.code, Customer.phone),
        filters={"status": status_filter, "kind": kind_filter,
                 "customer_id": int_filter(CustomerPayment.customer_id, "customer_id"),
                 "payment_method_id": int_filter(CustomerPayment.payment_method_id, "payment_method_id"),
                 "date_from": date_filter(CustomerPayment.payment_date, "date_from", ">="),
                 "date_to": date_filter(CustomerPayment.payment_date, "date_to", "<=")},
        serialize=svc.serialize_payment,
    ))


@api_v1.post("/payments")
@require_permission("payments.create")
@atomic_idempotent
def create_payment():
    body = json_body()
    data = (Validator(body).ref("customer_id", required=True).ref("payment_method_id", required=True)
            .decimal("amount", required=True, minimum=0.01, maximum=999999999).date("payment_date")
            .ref("invoice_id").string("reference_no", max_length=50).string("notes", max_length=255).validate())
    data["payment_date"] = data.get("payment_date") or business_today(g.business_id)
    _past_or_today(data["payment_date"], "payment_date", "Payment date")
    data["allocations"] = _allocations(body)
    payment = svc.create_payment(g.business_id, g.user, data)
    return ok(svc.payment_detail(payment), 201)


@api_v1.get("/payments/<int:payment_id>")
@require_permission("payments.view")
def get_payment(payment_id):
    data = svc.payment_detail(svc.get_payment(g.business_id, payment_id))
    business = db.session.get(Business, g.business_id)
    data["seller"] = {"name": business.name, "legal_name": business.legal_name, "gstin": business.gstin,
                      "phone": business.phone,
                      "address": ", ".join(filter(None, [business.address_line1, business.address_line2, business.city,
                                                        business.state, business.pincode]))}
    return ok(data)


@api_v1.post("/payments/<int:payment_id>/reverse")
@require_permission("payments.reverse")
@atomic_idempotent
def reverse_payment(payment_id):
    data = Validator(json_body()).string("reason", required=True, max_length=200).validate()
    return ok(svc.payment_detail(svc.reverse_payment(g.business_id, g.user, payment_id, data["reason"])))


# --- refunds -----------------------------------------------------------------------------

@api_v1.get("/refunds")
@require_permission("payments.view")
def list_refunds():
    return jsonify(paginate(
        db.select(CustomerRefund).join(Customer, Customer.id == CustomerRefund.customer_id)
        .where(CustomerRefund.business_id == g.business_id),
        sortable={"refund_date": CustomerRefund.refund_date, "amount": CustomerRefund.amount, "customer": Customer.name},
        default_sort="-refund_date", searchable=(CustomerRefund.number, Customer.name, CustomerRefund.reference_no),
        filters={"customer_id": int_filter(CustomerRefund.customer_id, "customer_id"),
                 "date_from": date_filter(CustomerRefund.refund_date, "date_from", ">="),
                 "date_to": date_filter(CustomerRefund.refund_date, "date_to", "<=")},
        serialize=svc.serialize_refund,
    ))


@api_v1.post("/refunds")
@require_permission("returns.settle")
@atomic_idempotent
def create_refund():
    data = (Validator(json_body()).ref("customer_id", required=True).ref("payment_method_id", required=True)
            .decimal("amount", required=True, minimum=0.01, maximum=999999999).date("refund_date")
            .ref("goods_return_id").string("reference_no", max_length=50).string("notes", max_length=255).validate())
    data["refund_date"] = data.get("refund_date") or business_today(g.business_id)
    _past_or_today(data["refund_date"], "refund_date", "Refund date")
    return ok(svc.serialize_refund(svc.create_refund(g.business_id, g.user, data)), 201)


@api_v1.get("/refunds/<int:refund_id>")
@require_permission("payments.view")
def get_refund(refund_id):
    return ok(svc.serialize_refund(svc.get_refund(g.business_id, refund_id)))
