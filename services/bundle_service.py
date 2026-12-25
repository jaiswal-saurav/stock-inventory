"""Bundles: QR identity, scanning, label printing and splitting.

A bundle is the physical, labelled packet; pieces are the stock unit. Rules:

* One active QR token per bundle. The token is random (it encodes no price, quantity or id).
  Replacing a lost label revokes the old token and issues a new one; the bundle stays the same.
* Printing a label never creates a bundle. Every print is logged (first print or reprint).
* Splitting moves N available pieces from a parent into a new child bundle in one transaction.
  The child's cost and selling price are the parent's per-piece rates x N (rounded half-up to paise),
  so the per-piece rate, and the value of stock, is kept. The parent keeps its original quantity and
  prices; when no pieces are left it is closed with status "split".
"""
import secrets
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func

from models import (
    OPEN_BUNDLE_STATUSES, Bundle, BundleQrCode, BusinessSettings, PurchaseLine, QrPrintLog, StockAdjustment,
    StockMovement, db, utcnow,
)
from utils.http import BusinessRuleError, Gone, NotFound, ValidationError

from . import audit, stock
from .catalog_service import _iso
from .sequences import next_number

CENT = Decimal("0.01")
MAX_LABELS = 500


def _round(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def per_piece(amount, pieces):
    return _round(Decimal(amount) / pieces)


# --- serialisation ----------------------------------------------------------------------

def serialize_bundle(bundle, with_cost=False):
    product = bundle.product
    data = {
        "id": bundle.id, "code": bundle.code, "status": bundle.status,
        "product": {"id": product.id, "sku": product.sku, "name": product.name, "design_no": product.design_no,
                    "color": product.color, "fabric": product.fabric, "hsn_code": product.hsn_code,
                    "gst_rate": product.gst_rate},
        "product_id": bundle.product_id, "supplier_id": bundle.supplier_id, "purchase_id": bundle.purchase_id,
        "purchase_number": bundle.purchase.number if bundle.purchase else None,
        "parent_bundle_id": bundle.parent_bundle_id,
        "parent_code": bundle.parent.code if bundle.parent_bundle_id else None,
        "pieces_total": bundle.pieces_total, "pieces_available": bundle.pieces_available,
        "pieces_reserved": bundle.pieces_reserved, "pieces_damaged": bundle.pieces_damaged,
        "pieces_quarantined": bundle.pieces_quarantined, "pieces_sold": bundle.pieces_sold,
        "pieces_supplier_returned": bundle.pieces_supplier_returned, "pieces_written_off": bundle.pieces_written_off,
        "pieces_split_out": bundle.pieces_split_out, "pieces_found": bundle.pieces_found,
        "pieces_on_hand": stock.on_hand(bundle),
        "selling_price_per_bundle": bundle.selling_price_per_bundle,
        "selling_rate_per_piece": per_piece(bundle.selling_price_per_bundle, bundle.pieces_total),
        "received_at": _iso(bundle.received_at),
        "print_count": bundle.print_count, "last_printed_at": _iso(bundle.last_printed_at),
        "design_qr_id": bundle.design_qr_id,
        "design_code": bundle.design_qr.design_code if bundle.design_qr_id else None,
    }
    # Cost is shown only to people who may see purchases (not, e.g., billing staff at the counter).
    if with_cost:
        data["purchase_price_per_bundle"] = bundle.purchase_price_per_bundle
        data["purchase_rate_per_piece"] = per_piece(bundle.purchase_price_per_bundle, bundle.pieces_total)
    return data


def serialize_movement(m):
    return {"id": m.id, "movement_type": m.movement_type, "bucket": m.bucket, "quantity": m.quantity,
            "balance_after": m.balance_after,
            "reference_type": m.reference_type, "reference_id": m.reference_id, "note": m.note,
            "created_at": _iso(m.created_at)}


def _user_name(user_id, names):
    return names.get(user_id) if user_id else None


def product_stock(business_id, bundle):
    """Product-level stock, so scanning a bundle can warn when the design is running low."""
    from services.catalog_service import is_low
    available = int(db.session.execute(db.select(func.coalesce(func.sum(Bundle.pieces_available), 0)).where(
        Bundle.business_id == business_id, Bundle.product_id == bundle.product_id)).scalar_one())
    return {"available_pieces": available, "reorder_level": bundle.product.reorder_level,
            "low_stock": is_low(bundle.product.reorder_level, available)}


def bundle_detail(business_id, bundle, with_cost=False):
    """Bundle with its movements, lineage, QR history and print log."""
    from models import User

    data = serialize_bundle(bundle, with_cost)
    movements = db.session.execute(
        db.select(StockMovement).where(StockMovement.business_id == business_id, StockMovement.bundle_id == bundle.id)
        .order_by(StockMovement.created_at, StockMovement.id)).scalars().all()
    children = db.session.execute(
        Bundle.for_business(business_id).where(Bundle.parent_bundle_id == bundle.id).order_by(Bundle.id)
    ).unique().scalars().all()
    codes = db.session.execute(
        db.select(BundleQrCode).where(BundleQrCode.business_id == business_id, BundleQrCode.bundle_id == bundle.id)
        .order_by(BundleQrCode.id)).scalars().all()
    prints = db.session.execute(
        db.select(QrPrintLog).where(QrPrintLog.business_id == business_id, QrPrintLog.bundle_id == bundle.id)
        .order_by(QrPrintLog.printed_at.desc(), QrPrintLog.id.desc()).limit(50)).scalars().all()

    user_ids = {c.created_by_id for c in codes} | {c.revoked_by_id for c in codes} | {p.printed_by_id for p in prints}
    user_ids.discard(None)
    names = {u.id: u.full_name for u in db.session.execute(
        db.select(User).where(User.id.in_(user_ids))).scalars()} if user_ids else {}

    data["movements"] = [serialize_movement(m) for m in movements]
    data["children"] = [{"id": c.id, "code": c.code, "pieces_total": c.pieces_total,
                         "pieces_available": c.pieces_available, "status": c.status,
                         "received_at": _iso(c.created_at)} for c in children]
    data["qr_codes"] = [{"id": c.id, "status": c.status, "created_at": _iso(c.created_at),
                         "created_by": _user_name(c.created_by_id, names), "revoked_at": _iso(c.revoked_at),
                         "revoked_by": _user_name(c.revoked_by_id, names), "revoke_reason": c.revoke_reason,
                         # The token is printed on the label anyway; only the active one is useful to show.
                         "token": c.token if c.status == "active" else None} for c in codes]
    data["print_log"] = [{"id": p.id, "printed_at": _iso(p.printed_at), "printed_by": _user_name(p.printed_by_id, names),
                          "layout": p.layout, "copies": p.copies, "is_reprint": p.is_reprint} for p in prints]
    data["qr_token"] = bundle.qr_token
    data["product_stock"] = product_stock(business_id, bundle)
    if with_cost:
        # Lets the adjustment dialog preview a supplier-return debit note (cost share + GST at this rate).
        line = db.session.get(PurchaseLine, bundle.purchase_line_id) if bundle.purchase_line_id else None
        data["purchase_gst_rate"] = line.gst_rate if line else None
    from services.inventory_service import serialize_adjustment  # local: inventory_service imports this module
    adjustments = db.session.execute(
        db.select(StockAdjustment).where(StockAdjustment.business_id == business_id,
                                         StockAdjustment.bundle_id == bundle.id)
        .order_by(StockAdjustment.id.desc()).limit(50)).unique().scalars().all()
    data["adjustments"] = [serialize_adjustment(a, with_value=with_cost) for a in adjustments]
    return data


# --- lookups ---------------------------------------------------------------------------

def get_bundle(business_id, bundle_id, for_update=False):
    stmt = Bundle.for_business(business_id).where(Bundle.id == bundle_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Bundle)
    bundle = db.session.execute(stmt).unique().scalar_one_or_none()
    if bundle is None:
        raise NotFound("Bundle not found.")
    return bundle


def scan(business_id, token):
    """Resolve a scanned QR token. Revoked tokens say which bundle they belonged to."""
    token = (token or "").strip()
    if not token or len(token) > 64:
        raise NotFound("No bundle has this QR code.")
    bundle = db.session.execute(
        Bundle.for_business(business_id).where(Bundle.qr_token == token)).unique().scalar_one_or_none()
    if bundle is not None:
        return bundle
    old = db.session.execute(
        db.select(BundleQrCode).where(BundleQrCode.business_id == business_id, BundleQrCode.token == token)
    ).scalar_one_or_none()
    if old is not None:
        code = db.session.get(Bundle, old.bundle_id).code
        raise Gone(f"This label was replaced. Use the new label of bundle {code}.",
                   details={"bundle_id": old.bundle_id, "bundle_code": code}, code="qr_revoked")
    raise NotFound("No bundle has this QR code.")


# --- QR identity -----------------------------------------------------------------------

def issue_qr(bundle, actor):
    """Give a new (flushed) bundle its first QR token."""
    token = secrets.token_urlsafe(24)
    bundle.qr_token = token
    db.session.add(BundleQrCode(business_id=bundle.business_id, bundle_id=bundle.id, token=token, status="active",
                                created_by_id=actor.id if actor else None))
    return token


def _active_qr(bundle):
    return db.session.execute(
        db.select(BundleQrCode).where(BundleQrCode.bundle_id == bundle.id, BundleQrCode.status == "active")
    ).scalar_one()


def replace_qr(business_id, actor, bundle_id, reason):
    """Revoke the bundle's current QR (lost/damaged label) and issue a new one. Does not commit."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Give a reason for replacing the QR code.", {"reason": "This field is required"})
    bundle = get_bundle(business_id, bundle_id, for_update=True)
    if bundle.status not in OPEN_BUNDLE_STATUSES + ("damaged", "quarantined"):
        raise BusinessRuleError(f"Bundle {bundle.code} is {bundle.status}; its label can't be replaced.",
                                code="bundle_closed")
    old = _active_qr(bundle)
    old.status, old.revoked_at, old.revoked_by_id, old.revoke_reason = "revoked", utcnow(), actor.id, reason[:255]
    db.session.flush()  # free the "one active QR per bundle" slot before adding the new one
    token = secrets.token_urlsafe(24)
    bundle.qr_token = token
    db.session.add(BundleQrCode(business_id=business_id, bundle_id=bundle.id, token=token, status="active",
                                created_by_id=actor.id))
    audit.record("bundle.qr_replaced", entity_type="bundle", entity_id=bundle.id,
                 details={"code": bundle.code, "reason": reason[:255]})
    db.session.flush()
    return bundle


# --- labels ----------------------------------------------------------------------------

def label_layout(business_id):
    return db.session.execute(
        db.select(BusinessSettings.label_layout).where(BusinessSettings.business_id == business_id)).scalar_one()


def _printable(business_id, bundle_ids=None, purchase_id=None, lock=False):
    stmt = Bundle.for_business(business_id)
    if bundle_ids is not None:
        if not bundle_ids:
            raise ValidationError("Choose at least one bundle.", {"bundle_ids": "Choose at least one bundle"})
        if len(bundle_ids) > MAX_LABELS:
            raise ValidationError(f"Print at most {MAX_LABELS} labels at a time.", {"bundle_ids": "Too many"})
        stmt = stmt.where(Bundle.id.in_(bundle_ids))
    elif purchase_id is not None:
        stmt = stmt.where(Bundle.purchase_id == purchase_id, Bundle.status.in_(OPEN_BUNDLE_STATUSES))
    else:
        raise ValidationError("Choose bundles or a purchase.")
    stmt = stmt.order_by(Bundle.id)
    if lock:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Bundle)
    bundles = db.session.execute(stmt).unique().scalars().all()
    if bundle_ids is not None and len(bundles) != len(set(bundle_ids)):
        raise NotFound("Some bundles were not found.")
    if len(bundles) > MAX_LABELS:
        raise ValidationError(f"Print at most {MAX_LABELS} labels at a time.")
    closed = [b.code for b in bundles if b.status not in OPEN_BUNDLE_STATUSES]
    if closed:
        raise BusinessRuleError(f"These bundles have no pieces left to label: {', '.join(closed[:10])}.",
                                code="bundle_closed")
    return bundles


def serialize_label(bundle):
    p = bundle.product
    d = bundle.design_qr
    return {"bundle_id": bundle.id, "code": bundle.code, "token": bundle.qr_token,
            "design_token": d.token if d else None, "design_code": d.design_code if d else None,
            "supplier_name": d.supplier.name if d else None,
            "product_name": p.name, "sku": p.sku, "design_no": p.design_no, "color": p.color, "fabric": p.fabric,
            "pieces": bundle.pieces_available, "pieces_total": bundle.pieces_total,
            "received_on": bundle.received_at.date().isoformat(), "print_count": bundle.print_count}


def labels(business_id, bundle_ids=None, purchase_id=None):
    """Label data for printing. Reading it does not count as a print."""
    return [serialize_label(b) for b in _printable(business_id, bundle_ids, purchase_id)]


def record_print(business_id, actor, bundle_ids, layout, copies=1, qr_kind="bundle"):
    """Log that labels were sent to the printer. qr_kind: which QR the label carried, the bundle's own
    or its design QR (billing scans the design QR). Does not commit."""
    bundles = _printable(business_id, bundle_ids, lock=True)
    if qr_kind == "design" and any(b.design_qr_id is None for b in bundles):
        raise BusinessRuleError("Some bundles have no design QR (no supplier); print their bundle QR instead.",
                                code="no_design_qr")
    now = utcnow()
    reprints = 0
    for bundle in bundles:
        is_reprint = bundle.print_count > 0
        reprints += is_reprint
        db.session.add(QrPrintLog(business_id=business_id, bundle_id=bundle.id, qr_code_id=_active_qr(bundle).id,
                                  qr_kind=qr_kind, design_qr_id=bundle.design_qr_id if qr_kind == "design" else None,
                                  layout=layout, copies=copies, is_reprint=is_reprint, printed_by_id=actor.id,
                                  printed_at=now))
        bundle.print_count += 1
        bundle.last_printed_at = now
    audit.record("bundle.labels_printed", entity_type="bundle", entity_id=bundles[0].id if len(bundles) == 1 else None,
                 details={"bundles": len(bundles), "reprints": reprints, "layout": layout, "copies": copies,
                          "qr": qr_kind,
                          "codes": [b.code for b in bundles[:50]]})
    db.session.flush()
    return {"printed": len(bundles), "reprints": reprints}


# --- split -----------------------------------------------------------------------------

def split_bundle(business_id, actor, bundle_id, pieces, note=None):
    """Move `pieces` available pieces into a new child bundle. Does not commit."""
    parent = get_bundle(business_id, bundle_id, for_update=True)
    if parent.status not in OPEN_BUNDLE_STATUSES:
        raise BusinessRuleError(f"Bundle {parent.code} is {parent.status} and can't be split.",
                                code="bundle_not_splittable")
    if pieces > parent.pieces_available:
        raise ValidationError(f"Only {parent.pieces_available} pieces are available in {parent.code}.",
                              {"pieces": f"At most {parent.pieces_available}"})

    child = Bundle(
        business_id=business_id, code=next_number(business_id, "bundle"), qr_token=secrets.token_urlsafe(24),
        product_id=parent.product_id, supplier_id=parent.supplier_id, purchase_id=parent.purchase_id,
        purchase_line_id=parent.purchase_line_id, parent_bundle_id=parent.id, design_qr_id=parent.design_qr_id,
        pieces_total=pieces, pieces_available=pieces,
        # Same per-piece rates as the parent (proportional), so the cost basis carries over.
        purchase_price_per_bundle=_round(parent.purchase_price_per_bundle * pieces / parent.pieces_total),
        selling_price_per_bundle=_round(parent.selling_price_per_bundle * pieces / parent.pieces_total),
        status="available", received_at=parent.received_at)
    db.session.add(child)
    db.session.flush()
    db.session.add(BundleQrCode(business_id=business_id, bundle_id=child.id, token=child.qr_token, status="active",
                                created_by_id=actor.id))

    now = utcnow()
    note = (note or "").strip()[:200] or None
    # Parent: available -> split_out (closes when nothing is left); child: new pieces in available.
    stock.move(parent, "available", "split_out", pieces, movement_type="split_out", actor=actor,
               reference_type="bundle", reference_id=child.id, now=now,
               note=f"Split into {child.code}" + (f": {note}" if note else ""))
    db.session.add(StockMovement(
        business_id=business_id, bundle_id=child.id, product_id=child.product_id, movement_type="split_in",
        bucket="available", quantity=pieces, balance_after=pieces, reference_type="bundle", reference_id=parent.id,
        note=f"Split from {parent.code}" + (f": {note}" if note else ""), created_by_id=actor.id, created_at=now))
    audit.record("bundle.split", entity_type="bundle", entity_id=parent.id,
                 details={"parent": parent.code, "child": child.code, "pieces": pieces,
                          "parent_remaining": parent.pieces_available})
    db.session.flush()
    return parent, child
