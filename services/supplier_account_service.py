"""Supplier ledger (amount the shop owes each supplier) and supplier payments."""
from decimal import Decimal

from sqlalchemy import func

from models import PaymentMethod, Supplier, SupplierLedgerEntry, SupplierPayment, db, utcnow
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ZERO = Decimal("0.00")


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
    return {"opening": opening, "purchased": purchased, "paid": paid, "returned": returned,
            "balance": supplier_balance(business_id, supplier_id)}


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


def get_payment(business_id, payment_id, for_update=False):
    stmt = SupplierPayment.for_business(business_id).where(SupplierPayment.id == payment_id)
    if for_update:
        stmt = stmt.with_for_update(of=SupplierPayment)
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

    payment = SupplierPayment(
        business_id=business_id, number=next_number(business_id, "supplier_payment"), supplier_id=supplier.id,
        supplier=supplier, payment_method=method, payment_date=data["payment_date"], amount=data["amount"],
        payment_method_id=method.id, reference_no=data.get("reference_no"), notes=data.get("notes"),
        status="posted", created_by_id=actor.id)
    db.session.add(payment)
    db.session.flush()
    db.session.add(SupplierLedgerEntry(
        business_id=business_id, supplier_id=supplier.id, entry_date=payment.payment_date, entry_type="payment",
        reference_type="supplier_payment", reference_id=payment.id, reference_no=payment.number,
        debit=payment.amount, credit=ZERO, narration=f"Payment {payment.number} ({method.name})"
        + (f" ref {payment.reference_no}" if payment.reference_no else ""), created_by_id=actor.id))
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
    payment.status = "reversed"
    payment.reversed_at = utcnow()
    payment.reversed_by_id = actor.id
    payment.reversal_reason = reason
    db.session.add(SupplierLedgerEntry(
        business_id=business_id, supplier_id=payment.supplier_id, entry_date=business_today(business_id),
        entry_type="payment_reversal", reference_type="supplier_payment", reference_id=payment.id,
        reference_no=payment.number, debit=ZERO, credit=payment.amount,
        narration=f"Reversal of {payment.number}: {reason}"[:255], created_by_id=actor.id))
    audit.record("supplier_payment.reversed", entity_type="supplier_payment", entity_id=payment.id,
                 details={"number": payment.number, "amount": str(payment.amount), "reason": reason})
    db.session.flush()
    return payment
