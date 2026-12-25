"""Supplier ledger (amount the shop owes each supplier) and supplier payments."""
from decimal import Decimal

from sqlalchemy import func

from models import PaymentMethod, Purchase, Supplier, SupplierAllocation, SupplierLedgerEntry, SupplierPayment, db, utcnow
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit, cash_service
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
BILL_TYPES = ("purchase", "opening")             # credit entries: what the shop owes
CREDIT_TYPES = ("payment", "supplier_return", "opening")  # debit entries: what settles bills


# --- bill-wise allocation ----------------------------------------------------------------

def _allocated(column):
    """Correlated sum of active allocations on a ledger entry, via `column` (bill_entry_id or credit_entry_id)."""
    return (db.select(func.coalesce(func.sum(SupplierAllocation.amount), 0))
            .where(column == SupplierLedgerEntry.id, SupplierAllocation.voided_at.is_(None))
            .correlate(SupplierLedgerEntry).scalar_subquery())


def bills_select(business_id, supplier_id=None):
    """Bills (posted purchases and opening amounts owed) with paid and outstanding amounts."""
    paid = _allocated(SupplierAllocation.bill_entry_id)
    stmt = (db.select(SupplierLedgerEntry.id, SupplierLedgerEntry.supplier_id, SupplierLedgerEntry.entry_date,
                      SupplierLedgerEntry.entry_type, SupplierLedgerEntry.reference_id, SupplierLedgerEntry.reference_no,
                      SupplierLedgerEntry.credit.label("amount"), paid.label("paid"),
                      (SupplierLedgerEntry.credit - paid).label("outstanding"),
                      Purchase.supplier_invoice_no, Supplier.name.label("supplier_name"))
            .join(Supplier, Supplier.id == SupplierLedgerEntry.supplier_id)
            .outerjoin(Purchase, (SupplierLedgerEntry.reference_type == "purchase")
                       & (Purchase.id == SupplierLedgerEntry.reference_id))
            .where(SupplierLedgerEntry.business_id == business_id,
                   SupplierLedgerEntry.entry_type.in_(BILL_TYPES), SupplierLedgerEntry.credit > 0))
    if supplier_id is not None:
        stmt = stmt.where(SupplierLedgerEntry.supplier_id == supplier_id)
    return stmt


def _credits_select(business_id, supplier_id):
    """Payments (not reversed), goods returned and opening advances, with what is still unallocated."""
    used = _allocated(SupplierAllocation.credit_entry_id)
    reversed_payment = (db.select(SupplierPayment.id).where(
        SupplierPayment.id == SupplierLedgerEntry.reference_id, SupplierPayment.status == "reversed")
        .correlate(SupplierLedgerEntry).exists())
    return (db.select(SupplierLedgerEntry.id, (SupplierLedgerEntry.debit - used).label("unallocated"))
            .where(SupplierLedgerEntry.business_id == business_id, SupplierLedgerEntry.supplier_id == supplier_id,
                   SupplierLedgerEntry.entry_type.in_(CREDIT_TYPES), SupplierLedgerEntry.debit > 0,
                   ~((SupplierLedgerEntry.entry_type == "payment") & reversed_payment)))


def lock_supplier(business_id, supplier_id):
    """Serialise allocation work per supplier."""
    db.session.execute(db.select(Supplier.id).where(Supplier.business_id == business_id, Supplier.id == supplier_id)
                       .execution_options(populate_existing=True).with_for_update())


def _open_bills(business_id, supplier_id):
    sq = bills_select(business_id, supplier_id).subquery()
    return db.session.execute(db.select(sq.c.id, sq.c.outstanding).where(sq.c.outstanding > 0)
                              .order_by(sq.c.entry_date, sq.c.id)).all()


def _add_allocation(business_id, supplier_id, bill_id, credit_id, amount, actor, is_auto):
    db.session.add(SupplierAllocation(business_id=business_id, supplier_id=supplier_id, bill_entry_id=bill_id,
                                      credit_entry_id=credit_id, amount=amount, is_auto=is_auto,
                                      created_by_id=actor.id if actor else None))
    db.session.flush()


def allocate_to_bills(business_id, supplier_id, credit_entry, allocations, actor, is_auto=False):
    """Apply a new credit to bills the user chose: [{bill_id, amount}]. Raises on any invalid line."""
    open_bills = {bill_id: outstanding for bill_id, outstanding in _open_bills(business_id, supplier_id)}
    total, seen = ZERO, set()
    for i, item in enumerate(allocations):
        bill_id, amount = item["bill_id"], Decimal(item["amount"]).quantize(CENT)
        if bill_id in seen:
            raise ValidationError("Each bill can appear once.", {f"allocations.{i}.bill_id": "Duplicate bill"})
        seen.add(bill_id)
        if bill_id not in open_bills:
            raise ValidationError("That bill is not open for this supplier.", {f"allocations.{i}.bill_id": "Not an open bill"})
        if amount <= 0 or amount > open_bills[bill_id]:
            raise ValidationError(f"Enter up to {open_bills[bill_id]} for this bill.",
                                  {f"allocations.{i}.amount": f"At most {open_bills[bill_id]}"})
        total += amount
    if total > credit_entry.debit:
        raise ValidationError("The bills add up to more than the payment.", {"allocations": "More than the amount"})
    for item in allocations:
        _add_allocation(business_id, supplier_id, item["bill_id"], credit_entry.id,
                        Decimal(item["amount"]).quantize(CENT), actor, is_auto=is_auto)


def auto_apply(business_id, supplier_id, actor=None):
    """Match unallocated credits to open bills, oldest first, until one side runs out."""
    lock_supplier(business_id, supplier_id)
    bills = [[bill_id, Decimal(out)] for bill_id, out in _open_bills(business_id, supplier_id)]
    if not bills:
        return
    sq = _credits_select(business_id, supplier_id).subquery()
    credits = [[cid, Decimal(left)] for cid, left in db.session.execute(
        db.select(sq.c.id, sq.c.unallocated).where(sq.c.unallocated > 0).order_by(sq.c.id)).all()]
    bi = ci = 0
    while bi < len(bills) and ci < len(credits):
        amount = min(bills[bi][1], credits[ci][1])
        _add_allocation(business_id, supplier_id, bills[bi][0], credits[ci][0], amount, actor, is_auto=True)
        bills[bi][1] -= amount
        credits[ci][1] -= amount
        bi += bills[bi][1] == 0
        ci += credits[ci][1] == 0


def void_allocations(credit_entry_id):
    db.session.execute(db.update(SupplierAllocation).where(
        SupplierAllocation.credit_entry_id == credit_entry_id, SupplierAllocation.voided_at.is_(None))
        .values(voided_at=utcnow()))


def unallocated_total(business_id, supplier_id):
    sq = _credits_select(business_id, supplier_id).subquery()
    value = db.session.execute(db.select(func.coalesce(func.sum(sq.c.unallocated), 0))).scalar_one()
    return Decimal(value).quantize(CENT)


def serialize_bill(row, today=None):
    data = {"id": row.id, "entry_date": _iso(row.entry_date), "entry_type": row.entry_type,
            "purchase_id": row.reference_id if row.entry_type == "purchase" else None,
            "number": row.reference_no if row.entry_type == "purchase" else "Opening balance",
            "supplier_invoice_no": row.supplier_invoice_no, "supplier_id": row.supplier_id,
            "supplier_name": row.supplier_name,
            "amount": Decimal(row.amount).quantize(CENT), "paid": Decimal(row.paid).quantize(CENT),
            "outstanding": Decimal(row.outstanding).quantize(CENT)}
    data["status"] = "paid" if data["outstanding"] == 0 else ("partly_paid" if data["paid"] > 0 else "unpaid")
    if today is not None:
        data["age_days"] = (today - row.entry_date).days
    return data


def allocations_for_entry(entry_id, side):
    """Allocations of one credit (side='credit') or one bill (side='bill'), with the other side's reference."""
    other = SupplierLedgerEntry
    mine, theirs = ((SupplierAllocation.credit_entry_id, SupplierAllocation.bill_entry_id) if side == "credit"
                    else (SupplierAllocation.bill_entry_id, SupplierAllocation.credit_entry_id))
    rows = db.session.execute(
        db.select(SupplierAllocation, other.entry_type, other.reference_no, other.reference_id, other.entry_date)
        .join(other, other.id == theirs).where(mine == entry_id).order_by(SupplierAllocation.id)).all()
    return [{"id": a.id, "amount": a.amount, "is_auto": a.is_auto, "voided": a.voided_at is not None,
             "entry_id": getattr(a, theirs.key), "entry_type": etype, "reference_no": ref_no or "Opening balance",
             "reference_id": ref_id, "entry_date": _iso(edate), "created_at": _iso(a.created_at)}
            for a, etype, ref_no, ref_id, edate in rows]


def payment_entry(payment):
    return db.session.execute(db.select(SupplierLedgerEntry).where(
        SupplierLedgerEntry.reference_type == "supplier_payment", SupplierLedgerEntry.reference_id == payment.id,
        SupplierLedgerEntry.entry_type == "payment")).scalar_one()


def supplier_balance(business_id, supplier_id):
    value = db.session.execute(
        db.select(func.coalesce(func.sum(SupplierLedgerEntry.credit - SupplierLedgerEntry.debit), 0))
        .where(SupplierLedgerEntry.business_id == business_id, SupplierLedgerEntry.supplier_id == supplier_id)
    ).scalar_one()
    return Decimal(value).quantize(Decimal("0.01"))


def supplier_summary(business_id, supplier_id):
    totals = db.session.execute(
        db.select(
            func.coalesce(func.sum(SupplierLedgerEntry.credit).filter(SupplierLedgerEntry.entry_type == "purchase"), 0),
            func.coalesce(func.sum(SupplierLedgerEntry.debit).filter(
                SupplierLedgerEntry.entry_type == "payment"), 0)
            - func.coalesce(func.sum(SupplierLedgerEntry.credit).filter(
                SupplierLedgerEntry.entry_type == "payment_reversal"), 0),
            func.coalesce(func.sum(SupplierLedgerEntry.credit - SupplierLedgerEntry.debit).filter(
                SupplierLedgerEntry.entry_type == "opening"), 0),
            func.coalesce(func.sum(SupplierLedgerEntry.debit).filter(
                SupplierLedgerEntry.entry_type == "supplier_return"), 0),
        ).where(SupplierLedgerEntry.business_id == business_id, SupplierLedgerEntry.supplier_id == supplier_id)
    ).one()
    purchased, paid, opening, returned = (Decimal(v).quantize(Decimal("0.01")) for v in totals)
    sq = bills_select(business_id, supplier_id).subquery()
    open_count, overdue_since = db.session.execute(
        db.select(func.count(sq.c.id), func.min(sq.c.entry_date)).where(sq.c.outstanding > 0)).one()
    return {"opening": opening, "purchased": purchased, "paid": paid, "returned": returned,
            "balance": supplier_balance(business_id, supplier_id),
            "advance": unallocated_total(business_id, supplier_id), "open_bills": open_count,
            "oldest_open_bill_date": _iso(overdue_since)}


def ledger_statement(business_id, supplier_id):
    """SELECT of ledger rows with a running balance (window over the supplier's whole history,
    so the balance is right on every page)."""
    running = func.sum(SupplierLedgerEntry.credit - SupplierLedgerEntry.debit).over(
        partition_by=SupplierLedgerEntry.supplier_id,
        order_by=(SupplierLedgerEntry.entry_date, SupplierLedgerEntry.id))
    return (db.select(SupplierLedgerEntry, running.label("running_balance"))
            .where(SupplierLedgerEntry.business_id == business_id, SupplierLedgerEntry.supplier_id == supplier_id)
            .subquery())


def serialize_entry(row):
    return {
        "id": row.id, "entry_date": _iso(row.entry_date), "entry_type": row.entry_type,
        "reference_type": row.reference_type, "reference_id": row.reference_id, "reference_no": row.reference_no,
        "debit": row.debit, "credit": row.credit, "narration": row.narration,
        "running_balance": Decimal(row.running_balance).quantize(Decimal("0.01")),
    }


# --- payments ---------------------------------------------------------------------------

def serialize_payment(payment):
    return {
        "id": payment.id, "number": payment.number, "status": payment.status,
        "supplier": {"id": payment.supplier.id, "code": payment.supplier.code, "name": payment.supplier.name},
        "supplier_id": payment.supplier_id, "payment_date": _iso(payment.payment_date), "amount": payment.amount,
        "payment_method": {"id": payment.payment_method.id, "name": payment.payment_method.name,
                           "kind": payment.payment_method.kind},
        "reference_no": payment.reference_no, "notes": payment.notes,
        "created_at": _iso(payment.created_at),
        "created_by": payment.created_by.full_name if payment.created_by else None,
        "reversed_at": _iso(payment.reversed_at), "reversal_reason": payment.reversal_reason,
    }


def payment_detail(payment):
    data = serialize_payment(payment)
    allocations = allocations_for_entry(payment_entry(payment).id, "credit")
    data["allocations"] = allocations
    data["unallocated"] = (payment.amount - sum((a["amount"] for a in allocations if not a["voided"]), ZERO)
                           if payment.status == "posted" else ZERO)
    return data


def get_payment(business_id, payment_id, for_update=False):
    stmt = SupplierPayment.for_business(business_id).where(SupplierPayment.id == payment_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=SupplierPayment)
    payment = db.session.execute(stmt).unique().scalar_one_or_none()
    if payment is None:
        raise NotFound("Payment not found.")
    return payment


def create_payment(business_id, actor, data):
    """Record a payment to a supplier. Does not commit (atomic_idempotent commits)."""
    supplier = db.session.execute(
        Supplier.for_business(business_id).where(Supplier.id == data["supplier_id"])).scalar_one_or_none()
    if supplier is None:
        raise ValidationError("Supplier not found.", {"supplier_id": "Choose a valid supplier"})
    method = db.session.execute(
        PaymentMethod.for_business(business_id).where(PaymentMethod.id == data["payment_method_id"])
    ).scalar_one_or_none()
    if method is None or not method.is_active:
        raise ValidationError("Choose an active payment method.", {"payment_method_id": "Choose a valid payment method"})

    cash_service.ensure_day_open(business_id, data["payment_date"], method)
    lock_supplier(business_id, supplier.id)
    payment = SupplierPayment(
        business_id=business_id, number=next_number(business_id, "supplier_payment"), supplier_id=supplier.id,
        supplier=supplier, payment_method=method, payment_date=data["payment_date"], amount=data["amount"],
        payment_method_id=method.id, reference_no=data.get("reference_no"), notes=data.get("notes"),
        status="posted", created_by_id=actor.id)
    db.session.add(payment)
    db.session.flush()
    entry = SupplierLedgerEntry(
        business_id=business_id, supplier_id=supplier.id, entry_date=payment.payment_date, entry_type="payment",
        reference_type="supplier_payment", reference_id=payment.id, reference_no=payment.number,
        debit=payment.amount, credit=ZERO, narration=f"Payment {payment.number} ({method.name})"
        + (f" ref {payment.reference_no}" if payment.reference_no else ""), created_by_id=actor.id)
    db.session.add(entry)
    db.session.flush()
    if data.get("allocations"):
        allocate_to_bills(business_id, supplier.id, entry, data["allocations"], actor)
    auto_apply(business_id, supplier.id, actor)
    audit.record("supplier_payment.created", entity_type="supplier_payment", entity_id=payment.id,
                 details={"number": payment.number, "supplier_id": supplier.id, "amount": str(payment.amount)})
    db.session.flush()
    return payment


def reverse_payment(business_id, actor, payment_id, reason):
    """Cancel a mistaken payment with an opposite ledger entry. Does not commit."""
    payment = get_payment(business_id, payment_id, for_update=True)
    if payment.status == "reversed":
        raise Conflict("This payment was already reversed.", code="already_reversed")
    if not reason:
        raise BusinessRuleError("Give a reason for the reversal.")
    cash_service.ensure_day_open(business_id, business_today(business_id), payment.payment_method)
    lock_supplier(business_id, payment.supplier_id)
    payment.status = "reversed"
    payment.reversed_at = utcnow()
    payment.reversed_by_id = actor.id
    payment.reversal_reason = reason
    db.session.add(SupplierLedgerEntry(
        business_id=business_id, supplier_id=payment.supplier_id, entry_date=business_today(business_id),
        entry_type="payment_reversal", reference_type="supplier_payment", reference_id=payment.id,
        reference_no=payment.number, debit=ZERO, credit=payment.amount,
        narration=f"Reversal of {payment.number}: {reason}"[:255], created_by_id=actor.id))
    db.session.flush()
    # The bills it paid open again; any other advance is matched to them.
    void_allocations(payment_entry(payment).id)
    auto_apply(business_id, payment.supplier_id, actor)
    audit.record("supplier_payment.reversed", entity_type="supplier_payment", entity_id=payment.id,
                 details={"number": payment.number, "amount": str(payment.amount), "reason": reason})
    db.session.flush()
    return payment
