from flask import g, jsonify

from models import Purchase, Supplier, db
from services import purchase_service
from services.clock import business_today
from utils.auth import has_permission, require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import HSN_RE, Validator, json_body

from . import api_v1, date_filter, int_filter

STATUSES = ("draft", "posted", "cancelled")


@api_v1.get("/purchases")
@require_permission("purchases.view")
def list_purchases():
    """GET /purchases?page&page_size&q&sort&order&status&supplier_id&agent_id&date_from&date_to"""
    def status_filter(stmt, raw):
        if raw not in STATUSES:
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(Purchase.status == raw)

    return jsonify(paginate(
        db.select(Purchase).join(Supplier, Supplier.id == Purchase.supplier_id)
        .where(Purchase.business_id == g.business_id),
        sortable={"purchase_date": Purchase.purchase_date, "number": Purchase.number, "total": Purchase.total,
                  "supplier": Supplier.name, "status": Purchase.status, "created_at": Purchase.created_at},
        default_sort="-purchase_date",
        searchable=(Purchase.number, Purchase.supplier_invoice_no, Supplier.name, Supplier.code),
        filters={
            "status": status_filter,
            "supplier_id": int_filter(Purchase.supplier_id, "supplier_id"),
            "agent_id": int_filter(Purchase.agent_id, "agent_id"),
            "date_from": date_filter(Purchase.purchase_date, "date_from", ">="),
            "date_to": date_filter(Purchase.purchase_date, "date_to", "<="),
        },
        serialize=purchase_service.serialize_purchase,
    ))


def _lines(body, errors):
    raw = body.get("lines")
    if raw is None:
        return None
    if not isinstance(raw, list):
        errors["lines"] = "Must be a list"
        return None
    lines = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            errors[f"lines.{i}"] = "Invalid line"
            continue
        v = (Validator(item)
             .ref("product_id", required=True)
             .integer("bundle_count", required=True, minimum=1, maximum=purchase_service.MAX_BUNDLES_PER_LINE)
             .integer("pieces_per_bundle", required=True, minimum=1, maximum=purchase_service.MAX_PIECES_PER_BUNDLE)
             .decimal("purchase_price_per_bundle", required=True, minimum=0, maximum=99999999)
             .decimal("selling_price_per_bundle", required=True, minimum=0, maximum=99999999)
             .decimal("gst_rate", minimum=0, maximum=40)
             .string("hsn_code", max_length=8, pattern=HSN_RE, message="HSN code is 4, 6 or 8 digits"))
        errors.update({f"lines.{i}.{k}": msg for k, msg in v.errors.items()})
        lines.append(v.clean)
    return lines


def _purchase_body(creating):
    body = json_body()
    v = (Validator(body)
         .ref("supplier_id", required=creating)
         .string("supplier_invoice_no", max_length=50)
         .date("supplier_invoice_date")
         .date("purchase_date")
         .ref("agent_id")
         .decimal("commission_percent", minimum=0, maximum=100)
         .decimal("round_off", minimum=-0.99, maximum=0.99)
         .string("notes", max_length=2000))
    lines = _lines(body, v.errors)
    data = v.validate()
    if lines is not None:
        data["lines"] = lines
    return data


@api_v1.post("/purchases")
@require_permission("purchases.manage")
def create_purchase():
    data = _purchase_body(True)
    data.setdefault("purchase_date", None)
    data["purchase_date"] = data["purchase_date"] or business_today(g.business_id)
    purchase = purchase_service.create_draft(g.business_id, g.user, data)
    return ok(purchase_service.serialize_purchase(purchase, with_lines=True), 201)


@api_v1.get("/purchases/<int:purchase_id>")
@require_permission("purchases.view")
def get_purchase(purchase_id):
    purchase = purchase_service.get_purchase(g.business_id, purchase_id)
    data = purchase_service.serialize_purchase(purchase, with_lines=True)
    if purchase.status == "posted" and has_permission("supplier_ledger.view"):
        from services import supplier_account_service as accounts
        sq = accounts.bills_select(g.business_id, purchase.supplier_id).subquery()
        bill = db.session.execute(db.select(sq).where(sq.c.entry_type == "purchase",
                                                      sq.c.reference_id == purchase.id)).first()
        if bill:
            data["payment"] = {**accounts.serialize_bill(bill),
                               "allocations": accounts.allocations_for_entry(bill.id, "bill")}
    return ok(data)


@api_v1.patch("/purchases/<int:purchase_id>")
@require_permission("purchases.manage")
def update_purchase(purchase_id):
    purchase = purchase_service.update_draft(g.business_id, purchase_id, _purchase_body(False))
    return ok(purchase_service.serialize_purchase(purchase, with_lines=True))


@api_v1.delete("/purchases/<int:purchase_id>")
@require_permission("purchases.manage")
def delete_purchase(purchase_id):
    purchase_service.delete_draft(g.business_id, purchase_id)
    return "", 204


@api_v1.post("/purchases/<int:purchase_id>/post")
@require_permission("purchases.receive")
@atomic_idempotent
def post_purchase(purchase_id):
    purchase = purchase_service.post_purchase(g.business_id, g.user, purchase_id)
    return ok(purchase_service.serialize_purchase(purchase, with_lines=True))
