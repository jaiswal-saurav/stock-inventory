from flask import g, jsonify

from models import BUNDLE_STATUSES, Bundle, Product, StockMovement, db
from services import bundle_service
from utils.auth import require_permission
from utils.http import ValidationError, ok
from utils.listing import paginate

from . import api_v1, int_filter


@api_v1.get("/bundles")
@require_permission("bundles.view")
def list_bundles():
    """GET /bundles?page&page_size&q&sort&order&status&product_id&supplier_id&purchase_id&in_stock"""
    def status_filter(stmt, raw):
        if raw not in BUNDLE_STATUSES:
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(Bundle.status == raw)

    return jsonify(paginate(
        db.select(Bundle).join(Product, Product.id == Bundle.product_id).where(Bundle.business_id == g.business_id),
        sortable={"code": Bundle.id, "product": Product.name, "pieces_available": Bundle.pieces_available,
                  "selling_price_per_bundle": Bundle.selling_price_per_bundle, "received_at": Bundle.received_at,
                  "status": Bundle.status},
        default_sort="-received_at",
        searchable=(Bundle.code, Product.name, Product.sku, Product.design_no),
        filters={
            "status": status_filter,
            "product_id": int_filter(Bundle.product_id, "product_id"),
            "supplier_id": int_filter(Bundle.supplier_id, "supplier_id"),
            "purchase_id": int_filter(Bundle.purchase_id, "purchase_id"),
        },
        serialize=bundle_service.serialize_bundle,
    ))


@api_v1.get("/bundles/<int:bundle_id>")
@require_permission("bundles.view")
def get_bundle(bundle_id):
    bundle = bundle_service.get_bundle(g.business_id, bundle_id)
    movements = db.session.execute(
        db.select(StockMovement).where(StockMovement.business_id == g.business_id, StockMovement.bundle_id == bundle.id)
        .order_by(StockMovement.created_at, StockMovement.id)).scalars()
    data = bundle_service.serialize_bundle(bundle)
    data["movements"] = [bundle_service.serialize_movement(m) for m in movements]
    return ok(data)
