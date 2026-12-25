"""The one place where a bundle's piece buckets change.

Each bundle keeps its pieces in buckets (see models.inventory.STOCK_BUCKETS). Every change goes
through move(): it checks there are enough pieces in the source bucket, updates both buckets,
writes one stock movement per bucket touched (so each bucket always equals the sum of its
movements) and refreshes the bundle status. The caller must hold a row lock on the bundle
(SELECT ... FOR UPDATE) and commit once; the database's non-negative and conservation checks
are the last line of defence.
"""
from models import BUCKET_COLUMNS, StockMovement, db, utcnow
from utils.http import BusinessRuleError

BUCKET_LABELS = {
    "available": "available", "reserved": "reserved", "damaged": "damaged", "quarantined": "quarantined",
    "sold": "sold", "supplier_returned": "returned to supplier", "written_off": "written off", "split_out": "split out",
}


def derive_status(bundle):
    """Status summarises the buckets: open while any sellable/promised pieces remain."""
    if bundle.pieces_available + bundle.pieces_reserved > 0:
        return "partially_sold" if bundle.pieces_sold > 0 else "available"
    if bundle.pieces_quarantined > 0:
        return "quarantined"
    if bundle.pieces_damaged > 0:
        return "damaged"
    if bundle.pieces_sold > 0:
        return "sold"
    if bundle.pieces_split_out > 0:
        return "split"
    if bundle.pieces_supplier_returned > 0:
        return "returned"
    return "written_off"


def bucket(bundle, name):
    return getattr(bundle, BUCKET_COLUMNS[name])


def on_hand(bundle):
    """Pieces physically in the bundle: sellable, promised or set aside."""
    return bundle.pieces_available + bundle.pieces_reserved + bundle.pieces_damaged + bundle.pieces_quarantined


def move(bundle, from_bucket, to_bucket, pieces, *, movement_type, actor, reference_type=None, reference_id=None,
         note=None, now=None, found=False):
    """Move `pieces` from one bucket to another (from_bucket=None with found=True adds new pieces)."""
    if pieces <= 0:
        raise BusinessRuleError("Pieces must be more than zero.")
    now = now or utcnow()
    common = dict(business_id=bundle.business_id, bundle_id=bundle.id, product_id=bundle.product_id,
                  movement_type=movement_type, reference_type=reference_type, reference_id=reference_id,
                  note=note, created_by_id=actor.id if actor else None, created_at=now)
    if from_bucket is not None:
        have = bucket(bundle, from_bucket)
        if pieces > have:
            raise BusinessRuleError(
                f"Bundle {bundle.code} has only {have} {BUCKET_LABELS[from_bucket]} pieces; {pieces} needed.",
                details={"bundle_code": bundle.code, "bucket": from_bucket, "available": have},
                code="insufficient_stock")
        setattr(bundle, BUCKET_COLUMNS[from_bucket], have - pieces)
        db.session.add(StockMovement(bucket=from_bucket, quantity=-pieces, balance_after=have - pieces, **common))
    elif not found:
        raise ValueError("from_bucket is required unless pieces are found")
    if to_bucket is not None:
        have = bucket(bundle, to_bucket)
        setattr(bundle, BUCKET_COLUMNS[to_bucket], have + pieces)
        db.session.add(StockMovement(bucket=to_bucket, quantity=pieces, balance_after=have + pieces, **common))
    if found:
        bundle.pieces_found += pieces
    bundle.status = derive_status(bundle)
    return bundle
