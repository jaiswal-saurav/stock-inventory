from flask import g, jsonify, request

from models import BUNDLE_STATUSES, LABEL_LAYOUTS, Bundle, Product, db
from services import bundle_service, design_service
from utils.auth import has_permission, require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, int_filter


def _with_cost():
    # Purchase cost is visible to those who can see purchases; billing staff see selling prices only.
    return has_permission("purchases.view")


def _serialize(bundle):
    return bundle_service.serialize_bundle(bundle, with_cost=_with_cost())


@api_v1.get("/bundles")
@require_permission("bundles.view")
def list_bundles():
    """GET /bundles?page&page_size&q&sort&order&status&open&printed&product_id&supplier_id&purchase_id&parent_id"""
    def status_filter(stmt, raw):
        if raw not in BUNDLE_STATUSES:
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(Bundle.status == raw)

    def bool_arg(name):
        def apply(stmt, raw):
            if raw not in ("true", "false"):
                raise ValidationError(f"'{name}' must be true or false", {name: "invalid"})
            return stmt, raw == "true"
        return apply

    def printed_filter(stmt, raw):
        stmt, value = bool_arg("printed")(stmt, raw)
        return stmt.where(Bundle.print_count > 0 if value else Bundle.print_count == 0)

    def open_filter(stmt, raw):
        stmt, value = bool_arg("open")(stmt, raw)
        cond = Bundle.status.in_(("available", "partially_sold"))
        return stmt.where(cond if value else ~cond)

    sortable = {"code": Bundle.id, "product": Product.name, "pieces_available": Bundle.pieces_available,
                "selling_price_per_bundle": Bundle.selling_price_per_bundle, "received_at": Bundle.received_at,
                "status": Bundle.status, "print_count": Bundle.print_count}

    return jsonify(paginate(
        db.select(Bundle).join(Product, Product.id == Bundle.product_id).where(Bundle.business_id == g.business_id),
        sortable=sortable,
        default_sort="-received_at",
        searchable=(Bundle.code, Product.name, Product.sku, Product.design_no),
        filters={
            "status": status_filter,
            "open": open_filter,
            "printed": printed_filter,
            "product_id": int_filter(Bundle.product_id, "product_id"),
            "supplier_id": int_filter(Bundle.supplier_id, "supplier_id"),
            "purchase_id": int_filter(Bundle.purchase_id, "purchase_id"),
            "parent_id": int_filter(Bundle.parent_bundle_id, "parent_id"),
            "design_qr_id": int_filter(Bundle.design_qr_id, "design_qr_id"),
        },
        serialize=_serialize,
    ))


@api_v1.get("/bundles/<int:bundle_id>")
@require_permission("bundles.view")
def get_bundle(bundle_id):
    bundle = bundle_service.get_bundle(g.business_id, bundle_id)
    return ok(bundle_service.bundle_detail(g.business_id, bundle, with_cost=_with_cost()))


@api_v1.get("/scan/<path:token>")
@require_permission("bundles.view")
def scan_bundle(token):
    """Resolve a scanned QR token. kind 'design' (a design QR: the design with its colours and open
    bundles, oldest first) or kind 'bundle'. 404 unknown, 410 replaced bundle label."""
    design = design_service.by_token(g.business_id, (token or "").strip())
    if design is not None:
        return ok({"kind": "design", **design_service.design_detail(g.business_id, design, with_cost=_with_cost())})
    bundle = bundle_service.scan(g.business_id, token)
    return ok({"kind": "bundle", **_serialize(bundle),
               "product_stock": bundle_service.product_stock(g.business_id, bundle)})


@api_v1.post("/bundles/<int:bundle_id>/split")
@require_permission("bundles.split")
@atomic_idempotent
def split_bundle(bundle_id):
    data = (Validator(json_body())
            .integer("pieces", required=True, minimum=1, maximum=100000)
            .string("note", max_length=200)
            .validate())
    parent, child = bundle_service.split_bundle(g.business_id, g.user, bundle_id, data["pieces"], data.get("note"))
    return ok({"parent": _serialize(parent), "child": _serialize(child)}, 201)


@api_v1.post("/bundles/<int:bundle_id>/qr")
@require_permission("qr.print")
@atomic_idempotent
def replace_bundle_qr(bundle_id):
    """Revoke the current QR (lost/damaged label) and issue a new one for the same bundle."""
    data = Validator(json_body()).string("reason", required=True, max_length=255).validate()
    bundle = bundle_service.replace_qr(g.business_id, g.user, bundle_id, data["reason"])
    return ok(bundle_service.bundle_detail(g.business_id, bundle, with_cost=_with_cost()))


def _label_ids():
    raw = request.args.get("ids")
    if raw is None:
        return None
    try:
        return [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise ValidationError("'ids' must be a comma-separated list of numbers", {"ids": "invalid"})


@api_v1.get("/bundles/labels")
@require_permission("qr.print")
def get_labels():
    """GET /bundles/labels?ids=1,2,3 | ?purchase_id=7 — label data; reading it is not logged as a print."""
    purchase_id = request.args.get("purchase_id")
    if purchase_id is not None:
        try:
            purchase_id = int(purchase_id)
        except ValueError:
            raise ValidationError("'purchase_id' must be a number", {"purchase_id": "invalid"})
    ids = _label_ids()
    if ids is None and purchase_id is None:
        raise ValidationError("Give ids or purchase_id.")
    return ok({"layout": bundle_service.label_layout(g.business_id),
               "labels": bundle_service.labels(g.business_id, ids, purchase_id if ids is None else None)})


@api_v1.post("/bundles/print-log")
@require_permission("qr.print")
@atomic_idempotent
def log_print():
    """Record that labels were sent to the printer: {bundle_ids[], layout, copies?, qr?: bundle|design}."""
    data = (Validator(json_body())
            .id_list("bundle_ids", required=True)
            .choice("layout", LABEL_LAYOUTS, required=True)
            .integer("copies", minimum=1, maximum=20)
            .choice("qr", ("bundle", "design"))
            .validate())
    result = bundle_service.record_print(g.business_id, g.user, data["bundle_ids"], data["layout"],
                                         data.get("copies") or 1, data.get("qr") or "bundle")
    return ok(result, 201)
