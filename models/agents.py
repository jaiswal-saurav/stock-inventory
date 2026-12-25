"""Agents (brokers) the shop buys through, their commission account and payments to them.

Decision Q19 (25 Dec 2026): each agent has a default commission %, editable on each purchase, on
the purchase value before GST. Posting the purchase credits the agent's account; the shop pays the
agent like a supplier (payments with reversal, cash ones in the cash book).

agent ledger: credit = the shop owes the agent more (opening balance, commission on a purchase,
              a payment reversed); debit = the shop owes less (payment).
balance payable = SUM(credit - debit)
"""
from decimal import Decimal

from .base import BaseModel, BusinessScopedMixin, db, utcnow
from .partners import PartyMixin

ZERO = Decimal("0.00")
AGENT_ENTRY_TYPES = ("opening", "commission", "payment", "payment_reversal")


def money(**kw):
    return db.Column(db.Numeric(14, 2), nullable=False, default=ZERO, **kw)


class Agent(PartyMixin, BaseModel):
    """opening_balance = commission the shop owed the agent when it started using the system."""

    __tablename__ = "agents"
    __table_args__ = (
        db.UniqueConstraint("business_id", "code", name="uq_agents_business_id_code"),
        db.CheckConstraint("commission_percent >= 0 AND commission_percent <= 100", name="commission_percent_range"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    commission_percent = db.Column(db.Numeric(5, 2), nullable=False, default=ZERO, server_default="0")


class AgentLedgerEntry(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE)."""

    __tablename__ = "agent_ledger_entries"
    __table_args__ = (
        db.CheckConstraint("debit >= 0 AND credit >= 0", name="amounts_non_negative"),
        db.CheckConstraint("(debit > 0) <> (credit > 0)", name="one_side_only"),
        db.CheckConstraint("entry_type IN (" + ", ".join(f"'{t}'" for t in AGENT_ENTRY_TYPES) + ")",
                           name="entry_type_valid"),
        db.Index("ix_agent_ledger_agent_date", "agent_id", "entry_date", "id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = db.Column(db.Integer, db.ForeignKey("agents.id", ondelete="RESTRICT"), nullable=False)
    entry_date = db.Column(db.Date, nullable=False)
    entry_type = db.Column(db.String(20), nullable=False)
    reference_type = db.Column(db.String(30))
    reference_id = db.Column(db.Integer)
    reference_no = db.Column(db.String(50))
    debit = money()
    credit = money()
    narration = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class AgentPayment(BusinessScopedMixin, BaseModel):
    """Commission paid to an agent. Never edited; a mistake is reversed (dated the day of the reversal)."""

    __tablename__ = "agent_payments"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_agent_payments_business_id_number"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.CheckConstraint("status IN ('posted', 'reversed')", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    agent_id = db.Column(db.Integer, db.ForeignKey("agents.id", ondelete="RESTRICT"), nullable=False, index=True)
    payment_date = db.Column(db.Date, nullable=False, index=True)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    payment_method_id = db.Column(db.Integer, db.ForeignKey("payment_methods.id", ondelete="RESTRICT"), nullable=False)
    reference_no = db.Column(db.String(50))
    notes = db.Column(db.String(255))
    status = db.Column(db.String(20), nullable=False, default="posted")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversed_at = db.Column(db.DateTime(timezone=True))
    reversal_date = db.Column(db.Date)
    reversed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason = db.Column(db.String(255))

    agent = db.relationship("Agent", lazy="joined")
    payment_method = db.relationship("PaymentMethod", lazy="joined")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
