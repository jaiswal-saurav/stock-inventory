"""Agent commission account (decision Q19) and payments to agents.

An agent's account is a running balance, not bill-wise: commission is credited when a purchase made
through the agent is posted, payments are debited. Payments are never edited; a mistake is reversed
with an opposite entry dated the day of the reversal (cash ones also show in the cash book).
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func

from models import Agent, AgentLedgerEntry, AgentPayment, PaymentMethod, db, utcnow
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit, cash_service
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def _q(value):
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def commission_for(subtotal, percent):
    """Commission on the purchase value before GST, rounded half-up to paise."""
    return _q(Decimal(subtotal or 0) * Decimal(percent or 0) / 100)


def get_agent(business_id, agent_id, active_only=False, field="agent_id"):
    agent = db.session.execute(Agent.for_business(business_id).where(Agent.id == agent_id)).scalar_one_or_none()
    if agent is None:
        raise ValidationError("Agent not found.", {field: "Choose a valid agent"})
    if active_only and not agent.is_active:
        raise ValidationError("This agent is deactivated.", {field: "Agent is deactivated"})
    return agent


def lock_agent(business_id, agent_id):
    db.session.execute(db.select(Agent.id).where(Agent.business_id == business_id, Agent.id == agent_id)
                       .execution_options(populate_existing=True).with_for_update())


def post_commission(purchase, actor):
    """Credit the agent with the commission on a purchase being posted. No-op without agent or amount."""
    if not purchase.agent_id or purchase.commission_amount <= 0:
        return None
    entry = AgentLedgerEntry(
        business_id=purchase.business_id, agent_id=purchase.agent_id, entry_date=purchase.purchase_date,
        entry_type="commission", reference_type="purchase", reference_id=purchase.id,
        reference_no=purchase.number, credit=purchase.commission_amount, debit=ZERO,
        narration=f"Commission {purchase.commission_percent}% on {purchase.number} ({purchase.supplier.name})"[:255],
        created_by_id=actor.id)
    db.session.add(entry)
    return entry


# --- balances, ledger, statement --------------------------------------------------------

def agent_balance(business_id, agent_id):
    value = db.session.execute(
        db.select(func.coalesce(func.sum(AgentLedgerEntry.credit - AgentLedgerEntry.debit), 0))
        .where(AgentLedgerEntry.business_id == business_id, AgentLedgerEntry.agent_id == agent_id)).scalar_one()
    return _q(value)


def agent_summary(business_id, agent_id):
    e = AgentLedgerEntry
    opening, commission, paid, reversed_ = (_q(v) for v in db.session.execute(
        db.select(
            func.coalesce(func.sum(e.credit - e.debit).filter(e.entry_type == "opening"), 0),
            func.coalesce(func.sum(e.credit).filter(e.entry_type == "commission"), 0),
            func.coalesce(func.sum(e.debit).filter(e.entry_type == "payment"), 0),
            func.coalesce(func.sum(e.credit).filter(e.entry_type == "payment_reversal"), 0),
        ).where(e.business_id == business_id, e.agent_id == agent_id)).one())
    from models import Purchase
    purchases, purchase_value = db.session.execute(
        db.select(func.count(Purchase.id), func.coalesce(func.sum(Purchase.subtotal), 0))
        .where(Purchase.business_id == business_id, Purchase.agent_id == agent_id,
               Purchase.status == "posted")).one()
    return {"opening": opening, "commission": commission, "paid": paid - reversed_,
            "balance": agent_balance(business_id, agent_id), "purchases": purchases,
            "purchase_value": _q(purchase_value)}


def ledger_statement(business_id, agent_id):
    """Ledger rows with a running balance over the agent's whole history (right on every page)."""
    running = func.sum(AgentLedgerEntry.credit - AgentLedgerEntry.debit).over(
        partition_by=AgentLedgerEntry.agent_id, order_by=(AgentLedgerEntry.entry_date, AgentLedgerEntry.id))
    return (db.select(AgentLedgerEntry, running.label("running_balance"))
            .where(AgentLedgerEntry.business_id == business_id, AgentLedgerEntry.agent_id == agent_id)
            .subquery())


def serialize_entry(row):
    return {"id": row.id, "entry_date": _iso(row.entry_date), "entry_type": row.entry_type,
            "reference_type": row.reference_type, "reference_id": row.reference_id, "reference_no": row.reference_no,
            "debit": row.debit, "credit": row.credit, "narration": row.narration,
            "running_balance": _q(row.running_balance)}


def statement(business_id, agent_id, date_from, date_to):
    e = AgentLedgerEntry
    opening = _q(db.session.execute(
        db.select(func.coalesce(func.sum(e.credit - e.debit), 0))
        .where(e.business_id == business_id, e.agent_id == agent_id, e.entry_date < date_from)).scalar_one())
    entries = db.session.execute(
        db.select(e).where(e.business_id == business_id, e.agent_id == agent_id,
                           e.entry_date.between(date_from, date_to))
        .order_by(e.entry_date, e.id)).scalars().all()
    balance, rows = opening, []
    for entry in entries:
        balance += entry.credit - entry.debit
        rows.append({"entry_date": _iso(entry.entry_date), "entry_type": entry.entry_type,
                     "reference_no": entry.reference_no, "narration": entry.narration,
                     "debit": entry.debit, "credit": entry.credit, "balance": balance})
    return {"opening_balance": opening, "entries": rows,
            "total_debit": sum((r["debit"] for r in rows), ZERO),
            "total_credit": sum((r["credit"] for r in rows), ZERO), "closing_balance": balance}


# --- payments ---------------------------------------------------------------------------

def serialize_payment(payment):
    return {
        "id": payment.id, "number": payment.number, "status": payment.status,
        "agent": {"id": payment.agent.id, "code": payment.agent.code, "name": payment.agent.name},
        "agent_id": payment.agent_id, "payment_date": _iso(payment.payment_date), "amount": payment.amount,
        "payment_method": {"id": payment.payment_method.id, "name": payment.payment_method.name,
                           "kind": payment.payment_method.kind},
        "reference_no": payment.reference_no, "notes": payment.notes, "created_at": _iso(payment.created_at),
        "created_by": payment.created_by.full_name if payment.created_by else None,
        "reversed_at": _iso(payment.reversed_at), "reversal_date": _iso(payment.reversal_date),
        "reversal_reason": payment.reversal_reason,
    }


def get_payment(business_id, payment_id, for_update=False):
    stmt = AgentPayment.for_business(business_id).where(AgentPayment.id == payment_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=AgentPayment)
    payment = db.session.execute(stmt).unique().scalar_one_or_none()
    if payment is None:
        raise NotFound("Payment not found.")
    return payment


def create_payment(business_id, actor, data):
    """Pay an agent. Does not commit (atomic_idempotent commits). Paying more than is owed is allowed
    (an advance), like supplier payments."""
    agent = get_agent(business_id, data["agent_id"])
    method = db.session.execute(
        PaymentMethod.for_business(business_id).where(PaymentMethod.id == data["payment_method_id"])
    ).scalar_one_or_none()
    if method is None or not method.is_active:
        raise ValidationError("Choose an active payment method.", {"payment_method_id": "Choose a valid payment method"})
    cash_service.ensure_day_open(business_id, data["payment_date"], method)
    lock_agent(business_id, agent.id)
    payment = AgentPayment(
        business_id=business_id, number=next_number(business_id, "agent_payment"), agent_id=agent.id, agent=agent,
        payment_date=data["payment_date"], amount=data["amount"], payment_method_id=method.id,
        payment_method=method, reference_no=data.get("reference_no"), notes=data.get("notes"), status="posted",
        created_by_id=actor.id)
    db.session.add(payment)
    db.session.flush()
    db.session.add(AgentLedgerEntry(
        business_id=business_id, agent_id=agent.id, entry_date=payment.payment_date, entry_type="payment",
        reference_type="agent_payment", reference_id=payment.id, reference_no=payment.number,
        debit=payment.amount, credit=ZERO, created_by_id=actor.id,
        narration=(f"Payment {payment.number} ({method.name})"
                   + (f" ref {payment.reference_no}" if payment.reference_no else ""))[:255]))
    audit.record("agent_payment.created", entity_type="agent_payment", entity_id=payment.id,
                 details={"number": payment.number, "agent_id": agent.id, "amount": str(payment.amount)})
    db.session.flush()
    return payment


def reverse_payment(business_id, actor, payment_id, reason):
    payment = get_payment(business_id, payment_id, for_update=True)
    if payment.status == "reversed":
        raise Conflict("This payment was already reversed.", code="already_reversed")
    if not reason:
        raise BusinessRuleError("Give a reason for the reversal.")
    today = business_today(business_id)
    cash_service.ensure_day_open(business_id, today, payment.payment_method)
    lock_agent(business_id, payment.agent_id)
    payment.status = "reversed"
    payment.reversed_at = utcnow()
    payment.reversal_date = today
    payment.reversed_by_id = actor.id
    payment.reversal_reason = reason
    db.session.add(AgentLedgerEntry(
        business_id=business_id, agent_id=payment.agent_id, entry_date=today, entry_type="payment_reversal",
        reference_type="agent_payment", reference_id=payment.id, reference_no=payment.number,
        debit=ZERO, credit=payment.amount, narration=f"Reversal of {payment.number}: {reason}"[:255],
        created_by_id=actor.id))
    audit.record("agent_payment.reversed", entity_type="agent_payment", entity_id=payment.id,
                 details={"number": payment.number, "amount": str(payment.amount), "reason": reason})
    db.session.flush()
    return payment
