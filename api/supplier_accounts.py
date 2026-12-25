"""Supplier ledger and supplier payments."""
from flask import g, jsonify

from models import Supplier, SupplierPayment, db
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
    data = (Validator(json_body())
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
    payment = svc.create_payment(g.business_id, g.user, data)
    return ok(svc.serialize_payment(payment), 201)


@api_v1.get("/supplier-payments/<int:payment_id>")
@require_permission("supplier_ledger.view")
def get_supplier_payment(payment_id):
    return ok(svc.serialize_payment(svc.get_payment(g.business_id, payment_id)))


@api_v1.post("/supplier-payments/<int:payment_id>/reverse")
@require_permission("supplier_payments.reverse")
@atomic_idempotent
def reverse_supplier_payment(payment_id):
    data = Validator(json_body()).string("reason", required=True, max_length=200).validate()
    payment = svc.reverse_payment(g.business_id, g.user, payment_id, data["reason"])
    return ok(svc.serialize_payment(payment))
