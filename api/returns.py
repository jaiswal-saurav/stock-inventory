"""Goods returns (GR), inspection, approval and credit notes."""
from flask import g, jsonify

from models import RETURN_STATUSES, Customer, GoodsReturn, Invoice, db
from services import invoice_service, return_service as svc
from services.clock import business_today
from utils.auth import has_permission, require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


def _with_cost():
    return has_permission("purchases.view")


def _lines(body, required):
    raw = body.get("lines")
    if raw is None:
        if required:
            raise ValidationError("Choose at least one item to return.", {"lines": "Required"})
        return None
    if not isinstance(raw, list) or len(raw) > 300:
        raise ValidationError("Lines must be a list.", {"lines": "Must be a list"})
    out = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValidationError("Invalid line.", {f"lines.{i}": "Invalid"})
        out.append(Validator(item).ref("invoice_line_id", required=True)
                   .integer("pieces", required=True, minimum=1, maximum=100000).validate())
    return out


def _detail(gr):
    return svc.return_detail(g.business_id, gr, with_cost=_with_cost())


@api_v1.get("/goods-returns")
@require_permission("returns.view")
def list_returns():
    """GET /goods-returns?q&status&customer_id&invoice_id&pending_inspection=true&date_from&date_to"""
    def status_filter(stmt, raw):
        values = [v for v in raw.split(",") if v]
        if not values or any(v not in RETURN_STATUSES for v in values):
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(GoodsReturn.status.in_(values))

    def pending_filter(stmt, raw):
        from models import GoodsReturnLine
        pending = db.select(GoodsReturnLine.id).where(GoodsReturnLine.goods_return_id == GoodsReturn.id,
                                                      GoodsReturnLine.condition == "pending").exists()
        return stmt.where(GoodsReturn.status == "draft", pending if raw == "true" else ~pending)

    return jsonify(paginate(
        db.select(GoodsReturn).join(Customer, Customer.id == GoodsReturn.customer_id)
        .join(Invoice, Invoice.id == GoodsReturn.invoice_id).where(GoodsReturn.business_id == g.business_id),
        sortable={"return_date": GoodsReturn.return_date, "number": GoodsReturn.id, "total": GoodsReturn.total,
                  "customer": Customer.name, "status": GoodsReturn.status},
        default_sort="-number",
        searchable=(GoodsReturn.number, GoodsReturn.credit_note_no, Invoice.number, Customer.name, Customer.phone),
        filters={"status": status_filter, "pending_inspection": pending_filter,
                 "customer_id": int_filter(GoodsReturn.customer_id, "customer_id"),
                 "invoice_id": int_filter(GoodsReturn.invoice_id, "invoice_id"),
                 "date_from": date_filter(GoodsReturn.return_date, "date_from", ">="),
                 "date_to": date_filter(GoodsReturn.return_date, "date_to", "<=")},
        serialize=lambda gr: svc.serialize_return(gr),
    ))


@api_v1.get("/invoices/<int:invoice_id>/returnable")
@require_permission("returns.create")
def returnable_lines(invoice_id):
    invoice = invoice_service.get_invoice(g.business_id, invoice_id)
    return ok({"invoice_id": invoice.id, "number": invoice.number, "delivery_status": invoice.delivery_status,
               "lines": svc.returnable(invoice)})


@api_v1.post("/goods-returns")
@require_permission("returns.create")
@atomic_idempotent
def create_return():
    body = json_body()
    data = (Validator(body).ref("invoice_id", required=True).date("return_date")
            .string("reason", required=True, max_length=255).string("notes", max_length=255).validate())
    data["return_date"] = data.get("return_date") or business_today(g.business_id)
    if data["return_date"] > business_today(g.business_id):
        raise ValidationError("Return date can't be in the future.", {"return_date": "Can't be in the future"})
    data["lines"] = _lines(body, required=True)
    return ok(_detail(svc.create_return(g.business_id, g.user, data)), 201)


@api_v1.get("/goods-returns/<int:return_id>")
@require_permission("returns.view")
def get_return(return_id):
    return ok(_detail(svc.get_return(g.business_id, return_id)))


@api_v1.patch("/goods-returns/<int:return_id>")
@require_permission("returns.create")
@atomic_idempotent
def update_return(return_id):
    body = json_body()
    data = (Validator(body).date("return_date").string("reason", max_length=255).string("notes", max_length=255)
            .validate())
    data["lines"] = _lines(body, required=False)
    return ok(_detail(svc.update_return(g.business_id, g.user, return_id, data)))


@api_v1.post("/goods-returns/<int:return_id>/inspect")
@require_permission("returns.inspect")
@atomic_idempotent
def inspect_return(return_id):
    body = json_body()
    raw = body.get("lines")
    if not isinstance(raw, list) or not raw:
        raise ValidationError("Give a condition for each item.", {"lines": "Required"})
    items = [Validator(x if isinstance(x, dict) else {}).ref("line_id", required=True)
             .choice("condition", ("good", "damaged", "supplier_return"), required=True)
             .string("note", max_length=255).validate() for x in raw]
    return ok(_detail(svc.inspect(g.business_id, g.user, return_id, items)))


@api_v1.post("/goods-returns/<int:return_id>/approve")
@require_permission("returns.approve")
@atomic_idempotent
def approve_return(return_id):
    return ok(_detail(svc.approve(g.business_id, g.user, return_id)))


@api_v1.post("/goods-returns/<int:return_id>/cancel")
@require_permission("returns.create")
@atomic_idempotent
def cancel_return(return_id):
    data = Validator(json_body()).string("reason", required=True, max_length=255).validate()
    return ok(_detail(svc.cancel(g.business_id, g.user, return_id, data["reason"])))
