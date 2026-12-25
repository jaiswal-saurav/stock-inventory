"""Bundles: read side for Phase 2 (QR labels, scanning and splitting arrive in Phase 3)."""
from models import Bundle, db
from utils.http import NotFound

from .catalog_service import _iso


def serialize_bundle(bundle):
    return {
        "id": bundle.id, "code": bundle.code, "status": bundle.status,
        "product": {"id": bundle.product.id, "sku": bundle.product.sku, "name": bundle.product.name,
                    "design_no": bundle.product.design_no},
        "product_id": bundle.product_id, "supplier_id": bundle.supplier_id, "purchase_id": bundle.purchase_id,
        "purchase_number": bundle.purchase.number if bundle.purchase else None,
        "pieces_total": bundle.pieces_total, "pieces_available": bundle.pieces_available,
        "purchase_price_per_bundle": bundle.purchase_price_per_bundle,
        "selling_price_per_bundle": bundle.selling_price_per_bundle,
        "received_at": _iso(bundle.received_at),
    }


def serialize_movement(m):
    return {"id": m.id, "movement_type": m.movement_type, "quantity": m.quantity, "balance_after": m.balance_after,
            "reference_type": m.reference_type, "reference_id": m.reference_id, "note": m.note,
            "created_at": _iso(m.created_at)}


def get_bundle(business_id, bundle_id):
    bundle = db.session.execute(Bundle.for_business(business_id).where(Bundle.id == bundle_id)).unique().scalar_one_or_none()
    if bundle is None:
        raise NotFound("Bundle not found.")
    return bundle
