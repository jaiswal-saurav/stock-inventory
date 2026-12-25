"""Inventory: reservations, stock adjustments with approval, supplier returns, stock counts,
summary and reconciliation.

Decisions (25 Dec 2026):
* Invoices (Phase 5) reserve pieces on confirmation (available -> reserved) and post the sale on
  dispatch (reserved -> sold). Cancelling releases them (reserved -> available).
* Adjustments change stock only when approved. Approvers need inventory.approve and may not approve
  their own request; the Owner's own requests apply immediately.
* Returning pieces to the supplier also debits the supplier ledger with their cost plus GST at the
  purchase rate (a debit note), in the same transaction.
* One stock location.

Nothing here commits: endpoints are wrapped by atomic_idempotent or commit once themselves.
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func

from models import (
    ADJUSTMENT_ACTIONS, BUCKET_COLUMNS, Bundle, PurchaseLine, StockAdjustment, StockCount, StockCountLine,
    StockMovement, StockReservation, Supplier, SupplierLedgerEntry, User, db, utcnow,
)
from utils.http import BusinessRuleError, Conflict, Forbidden, NotFound, ValidationError

from . import audit, stock
from .bundle_service import get_bundle, scan
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

CENT = Decimal("0.01")
ACTION_LABELS = {
    "mark_damaged": "Mark damaged", "quarantine": "Quarantine", "release": "Release from quarantine",
    "restore": "Restore to stock", "write_off": "Write off", "return_to_supplier": "Return to supplier",
    "found": "Add found pieces",
}


def _round(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _names(user_ids):
    ids = {i for i in user_ids if i}
    if not ids:
        return {}
    return {u.id: u.full_name for u in db.session.execute(db.select(User).where(User.id.in_(ids))).scalars()}


# --- reservations (used by invoices in Phase 5) ---------------------------------------------

def reserve(business_id, actor, bundle_id, pieces, reference_type, reference_id, note=None):
    """Promise pieces to a document: available -> reserved. Another cashier can't sell them."""
    bundle = get_bundle(business_id, bundle_id, for_update=True)
    stock.move(bundle, "available", "reserved", pieces, movement_type="reserve", actor=actor,
               reference_type=reference_type, reference_id=reference_id, note=note)
    reservation = StockReservation(business_id=business_id, bundle_id=bundle.id, product_id=bundle.product_id,
                                   pieces=pieces, status="active", reference_type=reference_type,
                                   reference_id=reference_id, note=note, created_by_id=actor.id)
    db.session.add(reservation)
    db.session.flush()
    return reservation


def _get_reservation(business_id, reservation_id):
    res = db.session.execute(
        db.select(StockReservation).where(StockReservation.business_id == business_id,
                                          StockReservation.id == reservation_id)
        .execution_options(populate_existing=True).with_for_update(of=StockReservation)).unique().scalar_one_or_none()
    if res is None:
        raise NotFound("Reservation not found.")
    if res.status != "active":
        raise Conflict(f"This reservation is already {res.status}.", code="reservation_closed")
    return res


def release(business_id, actor, reservation_id, note=None):
    """Give promised pieces back: reserved -> available (e.g. invoice cancelled)."""
    res = _get_reservation(business_id, reservation_id)
    bundle = get_bundle(business_id, res.bundle_id, for_update=True)
    stock.move(bundle, "reserved", "available", res.pieces, movement_type="release", actor=actor,
               reference_type=res.reference_type, reference_id=res.reference_id, note=note)
    res.status, res.closed_at, res.closed_by_id = "released", utcnow(), actor.id
    db.session.flush()
    return res


def consume(business_id, actor, reservation_id, note=None):
    """Goods handed over: reserved -> sold."""
    res = _get_reservation(business_id, reservation_id)
    bundle = get_bundle(business_id, res.bundle_id, for_update=True)
    stock.move(bundle, "reserved", "sold", res.pieces, movement_type="sale", actor=actor,
               reference_type=res.reference_type, reference_id=res.reference_id, note=note)
    res.status, res.closed_at, res.closed_by_id = "consumed", utcnow(), actor.id
    db.session.flush()
    return res


def serialize_reservation(r):
    return {"id": r.id, "bundle_id": r.bundle_id, "bundle_code": r.bundle.code, "product_id": r.product_id,
            "product_name": r.bundle.product.name, "pieces": r.pieces, "status": r.status,
            "reference_type": r.reference_type, "reference_id": r.reference_id, "note": r.note,
            "created_at": _iso(r.created_at), "closed_at": _iso(r.closed_at)}


# --- adjustments -----------------------------------------------------------------------

def supplier_return_value(bundle, pieces):
    """Debit note value for returning pieces: cost share + GST at the purchase line's rate."""
    taxable = _round(Decimal(bundle.purchase_price_per_bundle) * pieces / bundle.pieces_total)
    rate = Decimal("0")
    if bundle.purchase_line_id:
        rate = db.session.get(PurchaseLine, bundle.purchase_line_id).gst_rate or Decimal("0")
    tax = _round(taxable * rate / 100)
    return taxable, tax, taxable + tax


def serialize_adjustment(a, names=None, with_value=False):
    names = names if names is not None else _names([a.requested_by_id, a.decided_by_id])
    data = {
        "id": a.id, "number": a.number, "status": a.status, "action": a.action,
        "action_label": ACTION_LABELS.get(a.action, a.action),
        "from_bucket": a.from_bucket, "to_bucket": a.to_bucket, "pieces": a.pieces, "reason": a.reason,
        "bundle": {"id": a.bundle.id, "code": a.bundle.code, "status": a.bundle.status,
                   "pieces_available": a.bundle.pieces_available},
        "product": {"id": a.bundle.product.id, "name": a.bundle.product.name, "sku": a.bundle.product.sku,
                    "design_no": a.bundle.product.design_no},
        "stock_count_id": a.stock_count_id, "supplier_id": a.supplier_id,
        "requested_by_id": a.requested_by_id, "requested_by": names.get(a.requested_by_id),
        "requested_at": _iso(a.created_at),
        "decided_by": names.get(a.decided_by_id), "decided_at": _iso(a.decided_at), "decision_note": a.decision_note,
    }
    if with_value:
        data["debit_amount"] = a.debit_amount
        if a.action == "return_to_supplier" and a.status == "pending":
            data["debit_amount_preview"] = supplier_return_value(a.bundle, a.pieces)[2]
    return data


def _settle_return(business_id, supplier_id, bundle, entry, actor):
    """A debit note first reduces the bill the goods came on, then anything else open (oldest first)."""
    from . import supplier_account_service as accounts
    accounts.lock_supplier(business_id, supplier_id)
    if bundle.purchase_id:
        bill = db.session.execute(db.select(SupplierLedgerEntry.id).where(
            SupplierLedgerEntry.business_id == business_id, SupplierLedgerEntry.entry_type == "purchase",
            SupplierLedgerEntry.reference_id == bundle.purchase_id)).scalar_one_or_none()
        outstanding = dict(accounts._open_bills(business_id, supplier_id)).get(bill)
        if outstanding:
            accounts.allocate_to_bills(business_id, supplier_id, entry,
                                       [{"bill_id": bill, "amount": min(Decimal(outstanding), entry.debit)}], actor,
                                       is_auto=True)
    accounts.auto_apply(business_id, supplier_id, actor)


def get_adjustment(business_id, adjustment_id, for_update=False):
    stmt = db.select(StockAdjustment).where(StockAdjustment.business_id == business_id,
                                            StockAdjustment.id == adjustment_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=StockAdjustment)
    adj = db.session.execute(stmt).unique().scalar_one_or_none()
    if adj is None:
        raise NotFound("Adjustment not found.")
    return adj


def request_adjustment(business_id, actor, bundle_id, action, pieces, reason, from_bucket=None, stock_count_id=None):
    """Create an adjustment request. The Owner's own requests are applied straight away."""
    if action not in ADJUSTMENT_ACTIONS:
        raise ValidationError("Unknown action.", {"action": "invalid"})
    sources, target = ADJUSTMENT_ACTIONS[action]
    if sources:
        from_bucket = from_bucket or sources[0]
        if from_bucket not in sources:
            raise ValidationError(f"'{ACTION_LABELS[action]}' can take pieces from: {', '.join(sources)}.",
                                  {"from_bucket": "Not allowed for this action"})
    else:
        from_bucket = None
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Give a reason.", {"reason": "This field is required"})

    bundle = get_bundle(business_id, bundle_id)
    if from_bucket and pieces > stock.bucket(bundle, from_bucket):
        raise ValidationError(
            f"{bundle.code} has only {stock.bucket(bundle, from_bucket)} {stock.BUCKET_LABELS[from_bucket]} pieces.",
            {"pieces": f"At most {stock.bucket(bundle, from_bucket)}"})
    if action == "return_to_supplier" and not bundle.supplier_id:
        raise BusinessRuleError("This bundle has no supplier to return to.", code="no_supplier")

    adj = StockAdjustment(
        business_id=business_id, number=next_number(business_id, "stock_adjustment"), bundle_id=bundle.id,
        product_id=bundle.product_id, action=action, from_bucket=from_bucket, to_bucket=target, pieces=pieces,
        reason=reason[:255], status="pending", stock_count_id=stock_count_id,
        supplier_id=bundle.supplier_id if action == "return_to_supplier" else None, requested_by_id=actor.id)
    db.session.add(adj)
    db.session.flush()
    audit.record("stock_adjustment.requested", entity_type="stock_adjustment", entity_id=adj.id,
                 details={"number": adj.number, "bundle": bundle.code, "action": action, "pieces": pieces})
    if actor.is_owner:
        _apply(business_id, actor, adj, "Owner's own adjustment")
    return adj


def _apply(business_id, actor, adj, note=None):
    """Approve and apply in the current transaction."""
    bundle = get_bundle(business_id, adj.bundle_id, for_update=True)
    now = utcnow()
    text = f"{adj.number}: {adj.reason}"
    stock.move(bundle, adj.from_bucket, adj.to_bucket, adj.pieces, movement_type=f"adjust_{adj.action}",
               actor=actor, reference_type="stock_adjustment", reference_id=adj.id, note=text[:255], now=now,
               found=adj.action == "found")
    if adj.action == "return_to_supplier":
        taxable, tax, total = supplier_return_value(bundle, adj.pieces)
        adj.debit_amount = total
        if total > 0:
            entry = SupplierLedgerEntry(
                business_id=business_id, supplier_id=adj.supplier_id, entry_date=business_today(business_id),
                entry_type="supplier_return", reference_type="stock_adjustment", reference_id=adj.id,
                reference_no=adj.number, debit=total, credit=Decimal("0"),
                narration=f"Goods returned: {adj.pieces} pcs of {bundle.code} ({bundle.product.name})"[:255],
                created_by_id=actor.id)
            db.session.add(entry)
            db.session.flush()
            _settle_return(business_id, adj.supplier_id, bundle, entry, actor)
    adj.status, adj.decided_by_id, adj.decided_at = "approved", actor.id, now
    adj.decision_note = (note or "").strip()[:255] or None
    audit.record("stock_adjustment.approved", entity_type="stock_adjustment", entity_id=adj.id,
                 details={"number": adj.number, "bundle": bundle.code, "action": adj.action, "pieces": adj.pieces,
                          "debit_amount": str(adj.debit_amount) if adj.debit_amount is not None else None})
    db.session.flush()
    return adj


def approve_adjustment(business_id, actor, adjustment_id, note=None):
    adj = get_adjustment(business_id, adjustment_id, for_update=True)
    if adj.status != "pending":
        raise Conflict(f"{adj.number} is already {adj.status}.", code="already_decided")
    if adj.requested_by_id == actor.id and not actor.is_owner:
        raise Forbidden("You can't approve your own adjustment. Ask another approver.", code="own_request")
    return _apply(business_id, actor, adj, note)


def reject_adjustment(business_id, actor, adjustment_id, note):
    note = (note or "").strip()
    if not note:
        raise ValidationError("Give a reason for rejecting.", {"note": "This field is required"})
    adj = get_adjustment(business_id, adjustment_id, for_update=True)
    if adj.status != "pending":
        raise Conflict(f"{adj.number} is already {adj.status}.", code="already_decided")
    adj.status, adj.decided_by_id, adj.decided_at, adj.decision_note = "rejected", actor.id, utcnow(), note[:255]
    audit.record("stock_adjustment.rejected", entity_type="stock_adjustment", entity_id=adj.id,
                 details={"number": adj.number, "note": note[:255]})
    db.session.flush()
    return adj


def cancel_adjustment(business_id, actor, adjustment_id, can_approve):
    adj = get_adjustment(business_id, adjustment_id, for_update=True)
    if adj.status != "pending":
        raise Conflict(f"{adj.number} is already {adj.status}.", code="already_decided")
    if adj.requested_by_id != actor.id and not can_approve:
        raise Forbidden("Only the person who asked, or an approver, can cancel this request.")
    adj.status, adj.decided_by_id, adj.decided_at = "cancelled", actor.id, utcnow()
    audit.record("stock_adjustment.cancelled", entity_type="stock_adjustment", entity_id=adj.id,
                 details={"number": adj.number})
    db.session.flush()
    return adj


# --- stock counts ----------------------------------------------------------------------

def get_count(business_id, count_id, for_update=False):
    stmt = db.select(StockCount).where(StockCount.business_id == business_id, StockCount.id == count_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update()
    count = db.session.execute(stmt).scalar_one_or_none()
    if count is None:
        raise NotFound("Stock count not found.")
    return count


def _in_scope_stmt(business_id, count):
    from models import Product
    stmt = db.select(Bundle).join(Product, Product.id == Bundle.product_id).where(Bundle.business_id == business_id)
    if count.product_id:
        stmt = stmt.where(Bundle.product_id == count.product_id)
    if count.category_id:
        stmt = stmt.where(Product.category_id == count.category_id)
    return stmt


def start_count(business_id, actor, category_id=None, product_id=None, note=None):
    open_count = db.session.execute(
        db.select(StockCount).where(StockCount.business_id == business_id, StockCount.status == "open")
        .execution_options(populate_existing=True).with_for_update()).scalar_one_or_none()
    if open_count:
        raise Conflict(f"Stock count {open_count.number} is still open. Finish or cancel it first.",
                       code="count_open", details={"id": open_count.id})
    count = StockCount(business_id=business_id, number=next_number(business_id, "stock_count"), status="open",
                       category_id=category_id, product_id=product_id, note=(note or "").strip()[:255] or None,
                       started_by_id=actor.id)
    db.session.add(count)
    db.session.flush()
    audit.record("stock_count.started", entity_type="stock_count", entity_id=count.id, details={"number": count.number})
    return count


def _require_open(count):
    if count.status != "open":
        raise Conflict(f"Stock count {count.number} is {count.status}.", code="count_closed")


def record_count(business_id, actor, count_id, counted_pieces, bundle_id=None, token=None):
    """Record (or correct) the pieces found in one bundle."""
    count = get_count(business_id, count_id, for_update=True)
    _require_open(count)
    bundle = scan(business_id, token) if token else get_bundle(business_id, bundle_id)
    in_scope = db.session.execute(_in_scope_stmt(business_id, count).where(Bundle.id == bundle.id)).first()
    if not in_scope:
        raise BusinessRuleError(f"{bundle.code} ({bundle.product.name}) is not part of this count.",
                                code="out_of_scope")
    expected = bundle.pieces_available + bundle.pieces_reserved
    line = db.session.execute(
        db.select(StockCountLine).where(StockCountLine.stock_count_id == count.id, StockCountLine.bundle_id == bundle.id)
    ).unique().scalar_one_or_none()
    if line is None:
        line = StockCountLine(business_id=business_id, stock_count_id=count.id, bundle_id=bundle.id)
        db.session.add(line)
    line.expected_pieces, line.counted_pieces, line.counted_by_id = expected, counted_pieces, actor.id
    db.session.flush()
    return line


def remove_count_line(business_id, count_id, line_id):
    count = get_count(business_id, count_id, for_update=True)
    _require_open(count)
    line = db.session.execute(db.select(StockCountLine).where(
        StockCountLine.stock_count_id == count.id, StockCountLine.id == line_id)).unique().scalar_one_or_none()
    if line is None:
        raise NotFound("Line not found.")
    db.session.delete(line)
    db.session.flush()


def serialize_count_line(line, names):
    b = line.bundle
    return {"id": line.id, "bundle_id": b.id, "bundle_code": b.code, "product_name": b.product.name,
            "sku": b.product.sku, "design_no": b.product.design_no, "expected_pieces": line.expected_pieces,
            "counted_pieces": line.counted_pieces, "difference": line.counted_pieces - line.expected_pieces,
            "counted_by": names.get(line.counted_by_id), "counted_at": _iso(line.updated_at)}


def serialize_count(count, detail=False):
    names = _names([count.started_by_id, count.finished_by_id])
    lines = db.session.execute(
        db.select(StockCountLine).where(StockCountLine.stock_count_id == count.id).order_by(StockCountLine.updated_at.desc())
    ).unique().scalars().all()
    data = {
        "id": count.id, "number": count.number, "status": count.status, "note": count.note,
        "category_id": count.category_id, "product_id": count.product_id,
        "started_by": names.get(count.started_by_id), "started_at": _iso(count.created_at),
        "finished_by": names.get(count.finished_by_id), "finished_at": _iso(count.finished_at),
        "counted_bundles": len(lines),
        "differences": sum(1 for line in lines if line.counted_pieces != line.expected_pieces),
    }
    if detail:
        names.update(_names([line.counted_by_id for line in lines]))
        data["lines"] = [serialize_count_line(line, names) for line in lines]
        counted_ids = {line.bundle_id for line in lines}
        # In-scope bundles with sellable pieces that nobody has counted yet.
        pending = db.session.execute(
            _in_scope_stmt(count.business_id, count)
            .where((Bundle.pieces_available + Bundle.pieces_reserved) > 0).order_by(Bundle.id)).unique().scalars().all()
        data["not_counted"] = [{"bundle_id": b.id, "bundle_code": b.code, "product_name": b.product.name,
                                "expected_pieces": b.pieces_available + b.pieces_reserved}
                               for b in pending if b.id not in counted_ids]
        data["scope"] = _scope_label(count)
        adjustments = db.session.execute(db.select(StockAdjustment).where(StockAdjustment.stock_count_id == count.id)
                                         .order_by(StockAdjustment.id)).unique().scalars().all()
        data["adjustments"] = [serialize_adjustment(a) for a in adjustments]
    return data


def _scope_label(count):
    from models import Product, ProductCategory
    if count.product_id:
        return f"Product: {db.session.get(Product, count.product_id).name}"
    if count.category_id:
        return f"Category: {db.session.get(ProductCategory, count.category_id).name}"
    return "All stock"


def finish_count(business_id, actor, count_id):
    """Close the count and raise one adjustment per difference (shortfall: write off missing
    pieces; surplus: add found pieces). Uncounted bundles are listed, never written off."""
    count = get_count(business_id, count_id, for_update=True)
    _require_open(count)
    lines = db.session.execute(db.select(StockCountLine).where(StockCountLine.stock_count_id == count.id)
                               .order_by(StockCountLine.id)).unique().scalars().all()
    created = []
    for line in lines:
        diff = line.counted_pieces - line.expected_pieces
        if diff == 0:
            continue
        reason = f"Stock count {count.number}: counted {line.counted_pieces}, expected {line.expected_pieces}"
        if diff < 0:
            created.append(request_adjustment(business_id, actor, line.bundle_id, "write_off", -diff,
                                              reason + " (missing)", from_bucket="available", stock_count_id=count.id))
        else:
            created.append(request_adjustment(business_id, actor, line.bundle_id, "found", diff,
                                              reason + " (found)", stock_count_id=count.id))
    count.status, count.finished_at, count.finished_by_id = "finished", utcnow(), actor.id
    audit.record("stock_count.finished", entity_type="stock_count", entity_id=count.id,
                 details={"number": count.number, "lines": len(lines), "adjustments": [a.number for a in created]})
    db.session.flush()
    return count


def cancel_count(business_id, actor, count_id):
    count = get_count(business_id, count_id, for_update=True)
    _require_open(count)
    count.status, count.finished_at, count.finished_by_id = "cancelled", utcnow(), actor.id
    audit.record("stock_count.cancelled", entity_type="stock_count", entity_id=count.id, details={"number": count.number})
    db.session.flush()
    return count


# --- summary and reconciliation ---------------------------------------------------------

def bucket_totals(business_id):
    cols = [func.coalesce(func.sum(getattr(Bundle, c)), 0).label(b) for b, c in BUCKET_COLUMNS.items()]
    row = db.session.execute(db.select(*cols).where(Bundle.business_id == business_id)).one()
    return {b: int(getattr(row, b)) for b in BUCKET_COLUMNS}


def stock_value(business_id):
    """Value at cost of pieces still in the shop (available + reserved), per bundle at its per-piece cost."""
    value = db.session.execute(
        db.select(func.coalesce(func.sum(
            func.round(Bundle.purchase_price_per_bundle * (Bundle.pieces_available + Bundle.pieces_reserved)
                       / Bundle.pieces_total, 2)), 0)).where(Bundle.business_id == business_id)).scalar_one()
    return Decimal(value).quantize(CENT)


def reconcile(business_id):
    """Check every bucket of every bundle against the sum of its movements."""
    sums = {}
    for bundle_id, bucket_name, total in db.session.execute(
            db.select(StockMovement.bundle_id, StockMovement.bucket, func.sum(StockMovement.quantity))
            .where(StockMovement.business_id == business_id)
            .group_by(StockMovement.bundle_id, StockMovement.bucket)):
        sums[(bundle_id, bucket_name)] = int(total)
    mismatches, checked = [], 0
    for bundle in db.session.execute(db.select(Bundle).where(Bundle.business_id == business_id)).unique().scalars():
        checked += 1
        for name in BUCKET_COLUMNS:
            have, ledger = stock.bucket(bundle, name), sums.get((bundle.id, name), 0)
            if have != ledger:
                mismatches.append({"bundle_id": bundle.id, "bundle_code": bundle.code, "bucket": name,
                                   "bundle_value": have, "ledger_value": ledger})
    return {"ok": not mismatches, "checked_bundles": checked, "mismatches": mismatches[:100]}


def pending_adjustments(business_id):
    return db.session.execute(db.select(func.count(StockAdjustment.id)).where(
        StockAdjustment.business_id == business_id, StockAdjustment.status == "pending")).scalar_one()


def supplier_name(supplier_id):
    s = db.session.get(Supplier, supplier_id) if supplier_id else None
    return s.name if s else None
