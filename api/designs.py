"""Design QRs: one per supplier + design code (decision Q17). See services/design_service.py."""
from flask import g, jsonify, request

from models import LABEL_LAYOUTS, DesignQr, Supplier, db
from services import bundle_service, design_service
from utils.auth import has_permission, require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate, parse_bool
from utils.validation import Validator, json_body

from . import api_v1, int_filter


def _with_cost():
    return has_permission("purchases.view")


@api_v1.get("/designs")
@require_permission("bundles.view")
def list_designs():
    """GET /designs?q&supplier_id&in_stock=true|false&sort=design_code|supplier|available_pieces|last_received"""
    stmt = design_service.list_select(g.business_id)
    cols = stmt.selected_columns
    available = db.func.coalesce(cols.available_pieces, 0)

    def in_stock(stmt, raw):
        value = parse_bool(raw, "in_stock")
        if value is None:
            return stmt
        return stmt.where(available > 0 if value else available == 0)

    return jsonify(paginate(
        stmt,
        sortable={"design_code": DesignQr.design_key, "supplier": Supplier.name,
                  "available_pieces": available,
                  "last_received": cols.last_received, "print_count": DesignQr.print_count},
        default_sort="design_code",
        searchable=(DesignQr.design_code, DesignQr.design_key, Supplier.name),
        filters={"supplier_id": int_filter(DesignQr.supplier_id, "supplier_id"), "in_stock": in_stock},
        tiebreak=DesignQr.id,
        rows=True,
        serialize=lambda row: design_service.serialize_design(row[0], {
            "colours": row[1], "open_bundles": row[2], "available_pieces": row[3], "last_received": row[4]}),
    ))


@api_v1.get("/designs/<int:design_id>")
@require_permission("bundles.view")
def get_design(design_id):
    design = design_service.get_design(g.business_id, design_id)
    return ok(design_service.design_detail(g.business_id, design, with_cost=_with_cost()))


@api_v1.post("/designs/<int:design_id>/pick")
@require_permission("invoices.create")
def pick_from_design(design_id):
    """Which bundles give `pieces` of one colour, oldest first. Body {product_id, pieces,
    taken?: [{bundle_id, pieces}] (already on the bill)}. Nothing is reserved; the bill does that."""
    body = json_body()
    data = (Validator(body).ref("product_id", required=True)
            .integer("pieces", required=True, minimum=1, maximum=100000).validate())
    taken = {}
    for i, item in enumerate(body.get("taken") or []):
        t = (Validator(item if isinstance(item, dict) else {}).ref("bundle_id", required=True)
             .integer("pieces", required=True, minimum=0, maximum=100000).validate())
        taken[t["bundle_id"]] = taken.get(t["bundle_id"], 0) + t["pieces"]
    design = design_service.get_design(g.business_id, design_id)
    plan = design_service.pick(g.business_id, design.id, data["product_id"], data["pieces"], taken)
    return ok({"design": design_service.serialize_design(design),
               "bundles": [{**bundle_service.serialize_bundle(b, with_cost=_with_cost()),
                            "product_stock": bundle_service.product_stock(g.business_id, b), "pieces": n}
                           for b, n in plan]})


def _ids():
    raw = request.args.get("ids") or ""
    try:
        return [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise ValidationError("'ids' must be a comma-separated list of numbers", {"ids": "invalid"})


@api_v1.get("/designs/labels")
@require_permission("qr.print")
def design_labels():
    """GET /designs/labels?ids=1,2 — label data for design QRs printed on their own."""
    return ok({"layout": bundle_service.label_layout(g.business_id),
               "labels": design_service.labels(g.business_id, _ids())})


@api_v1.post("/designs/print-log")
@require_permission("qr.print")
@atomic_idempotent
def design_print_log():
    data = (Validator(json_body())
            .id_list("design_ids", required=True)
            .choice("layout", LABEL_LAYOUTS, required=True)
            .integer("copies", minimum=1, maximum=20)
            .validate())
    return ok(design_service.record_print(g.business_id, g.user, data["design_ids"], data["layout"],
                                          data.get("copies") or 1), 201)
