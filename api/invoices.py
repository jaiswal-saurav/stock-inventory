"""Invoices (bills), orders and delivery tracking."""
from flask import g, jsonify, request

from models import (
    DELIVERY_METHODS, DELIVERY_STATUSES, DOC_TYPES, ORDER_STATUSES, PAYMENT_STATUSES, Customer, Invoice, InvoiceEvent,
    db,
)
from services import invoice_service
from utils.auth import has_permission, require_permission
from utils.http import Forbidden, ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


def _with_cost():
    return has_permission("purchases.view")


def _choice_filter(column, name, options):
    def apply(stmt, raw):
        values = [v for v in raw.split(",") if v]
        if not values or any(v not in options for v in values):
            raise ValidationError(f"Unknown {name}", {name: "invalid"})
        return stmt.where(column.in_(values))
    return apply


def _list(base_stmt):
    return jsonify(paginate(
        base_stmt.outerjoin(Customer, Customer.id == Invoice.customer_id).where(Invoice.business_id == g.business_id),
        sortable={"invoice_date": Invoice.invoice_date, "number": Invoice.number, "total": Invoice.total,
                  "customer": Customer.name, "order_status": Invoice.order_status,
                  "delivery_status": Invoice.delivery_status, "created_at": Invoice.created_at},
        default_sort="-created_at",
        searchable=(Invoice.number, Invoice.customer_name, Customer.name, Customer.code, Customer.phone,
                    Invoice.tracking_no, Invoice.transporter),
        filters={
            "doc_type": _choice_filter(Invoice.doc_type, "doc_type", DOC_TYPES),
            "order_status": _choice_filter(Invoice.order_status, "order_status", ORDER_STATUSES),
            "delivery_status": _choice_filter(Invoice.delivery_status, "delivery_status", DELIVERY_STATUSES),
            "payment_status": _choice_filter(Invoice.payment_status, "payment_status", PAYMENT_STATUSES),
            "customer_id": int_filter(Invoice.customer_id, "customer_id"),
            "date_from": date_filter(Invoice.invoice_date, "date_from", ">="),
            "date_to": date_filter(Invoice.invoice_date, "date_to", "<="),
        },
        serialize=invoice_service.serialize_invoice,
    ))


@api_v1.get("/invoices")
@require_permission("invoices.view")
def list_invoices():
    """GET /invoices?page&page_size&q&sort&order&doc_type&order_status&delivery_status&payment_status
    &customer_id&date_from&date_to   (statuses accept a comma-separated list)"""
    return _list(db.select(Invoice))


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
             .ref("bundle_id", required=True)
             .integer("pieces", required=True, minimum=1, maximum=100000)
             .decimal("rate_per_piece", minimum=0, maximum=9999999)
             .decimal("discount_percent", minimum=0, maximum=100))
        errors.update({f"lines.{i}.{k}": msg for k, msg in v.errors.items()})
        lines.append(v.clean)
    return lines


def _invoice_body():
    body = json_body()
    v = (Validator(body)
         .choice("doc_type", DOC_TYPES)
         .ref("customer_id")
         .date("invoice_date")
         .date("due_date")
         .decimal("bill_discount", minimum=0, maximum=999999999)
         .string("override_reason", max_length=255)
         .string("delivery_address", max_length=1000)
         .string("notes", max_length=2000))
    lines = _lines(body, v.errors)
    data = v.validate()
    if lines is not None:
        data["lines"] = lines
    return data


def _detail(invoice):
    return invoice_service.invoice_detail(g.business_id, invoice, with_cost=_with_cost())


@api_v1.post("/invoices")
@require_permission("invoices.create")
def create_invoice():
    invoice = invoice_service.create_draft(g.business_id, g.user, _invoice_body(), has_permission("prices.override"))
    return ok(_detail(invoice), 201)


@api_v1.get("/invoices/<int:invoice_id>")
@require_permission("invoices.view", "orders.view")
def get_invoice(invoice_id):
    return ok(_detail(invoice_service.get_invoice(g.business_id, invoice_id)))


@api_v1.patch("/invoices/<int:invoice_id>")
@require_permission("invoices.create")
def update_invoice(invoice_id):
    invoice = invoice_service.update_draft(g.business_id, g.user, invoice_id, _invoice_body(),
                                           has_permission("prices.override"))
    return ok(_detail(invoice))


@api_v1.delete("/invoices/<int:invoice_id>")
@require_permission("invoices.create")
def delete_invoice(invoice_id):
    invoice_service.delete_draft(g.business_id, invoice_id)
    return "", 204


@api_v1.post("/invoices/<int:invoice_id>/confirm")
@require_permission("invoices.confirm")
@atomic_idempotent
def confirm_invoice(invoice_id):
    """Body (all optional): credit_override_reason; payment {amount, payment_method_id, reference_no};
    edit_reason (required when the draft edits a confirmed bill; the bill keeps its number and is returned)."""
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        raise ValidationError("Request body must be a JSON object")
    data = (Validator(body).string("credit_override_reason", max_length=255)
            .string("edit_reason", max_length=255).validate())
    payment = None
    if body.get("payment"):
        if not has_permission("payments.create"):
            raise Forbidden("You can't take payments.")
        raw = body["payment"] if isinstance(body["payment"], dict) else {}
        payment = (Validator(raw).decimal("amount", required=True, minimum=0.01, maximum=999999999)
                   .ref("payment_method_id", required=True).string("reference_no", max_length=50).validate())
    invoice = invoice_service.confirm(g.business_id, g.user, invoice_id, has_permission("prices.override"),
                                      has_permission("invoices.edit"), has_permission("credit.override"),
                                      data.get("credit_override_reason"), payment, data.get("edit_reason"))
    return ok(_detail(invoice))


def _delivery_body(require_method):
    body = json_body()
    v = (Validator(body)
         .choice("delivery_method", DELIVERY_METHODS, required=require_method)
         .choice("status", DELIVERY_STATUSES)
         .string("transporter", max_length=150)
         .string("tracking_no", max_length=100)
         .string("vehicle_no", max_length=30, upper=True)
         .string("delivery_address", max_length=1000)
         .date("dispatch_date")
         .date("expected_delivery_date")
         .string("note", max_length=255))
    return v.validate()


@api_v1.post("/invoices/<int:invoice_id>/dispatch")
@require_permission("invoices.dispatch")
@atomic_idempotent
def dispatch_invoice(invoice_id):
    invoice = invoice_service.dispatch(g.business_id, g.user, invoice_id, _delivery_body(True))
    return ok(_detail(invoice))


@api_v1.post("/invoices/<int:invoice_id>/cancel")
@require_permission("invoices.cancel")
@atomic_idempotent
def cancel_invoice(invoice_id):
    data = Validator(json_body()).string("reason", required=True, max_length=255).validate()
    invoice = invoice_service.cancel(g.business_id, g.user, invoice_id, data["reason"])
    return ok(_detail(invoice))


@api_v1.post("/invoices/<int:invoice_id>/edit")
@require_permission("invoices.edit")
@atomic_idempotent
def edit_invoice(invoice_id):
    """Start editing a confirmed bill (decision Q18): returns a draft copy; confirm it with edit_reason."""
    if not has_permission("invoices.create"):
        raise Forbidden("You don't have permission to create bills.")
    draft = invoice_service.edit(g.business_id, g.user, invoice_id)
    return ok(_detail(draft), 201)


@api_v1.get("/invoices/<int:invoice_id>/revisions")
@require_permission("invoices.view", "orders.view")
def invoice_revisions(invoice_id):
    invoice = invoice_service.get_invoice(g.business_id, invoice_id)
    return ok([invoice_service.serialize_revision(r) for r in invoice_service.revisions(invoice.id)])


@api_v1.get("/invoices/<int:invoice_id>/revisions/<int:revision_no>")
@require_permission("invoices.view", "orders.view")
def invoice_revision(invoice_id, revision_no):
    """An earlier version of an edited bill, as it was (header, customer, lines, totals)."""
    invoice_service.get_invoice(g.business_id, invoice_id)
    revision = invoice_service.get_revision(g.business_id, invoice_id, revision_no)
    data = invoice_service.serialize_revision(revision, with_snapshot=True)
    if not _with_cost():
        for line in data["snapshot"].get("lines", []):
            line.pop("cost_amount", None)
            line.pop("margin", None)
        data["snapshot"].pop("cost_total", None)
    return ok(data)


# --- orders / delivery --------------------------------------------------------------------

@api_v1.get("/orders")
@require_permission("orders.view")
def list_orders():
    """Confirmed bills seen as orders. Same filters as /invoices (drafts are excluded)."""
    return _list(db.select(Invoice).where(Invoice.order_status != "draft"))


@api_v1.get("/orders/<int:invoice_id>/delivery-events")
@require_permission("orders.view")
def list_delivery_events(invoice_id):
    invoice_service.get_invoice(g.business_id, invoice_id)
    events = db.session.execute(db.select(InvoiceEvent).where(
        InvoiceEvent.business_id == g.business_id, InvoiceEvent.invoice_id == invoice_id)
        .order_by(InvoiceEvent.id)).scalars()
    return ok([invoice_service.serialize_event(e) for e in events])


@api_v1.post("/orders/<int:invoice_id>/delivery-events")
@require_permission("orders.manage")
@atomic_idempotent
def add_delivery_event(invoice_id):
    invoice = invoice_service.add_delivery_event(g.business_id, g.user, invoice_id, _delivery_body(False))
    return ok(_detail(invoice), 201)
