"""Expenses and other income, cash <-> bank transfers, and the daily cash close.

Cash in hand is not stored: the cash book adds up every posted entry paid in cash
(payment methods of kind 'cash') from the business's cash start date, plus the difference
recorded at each day close. A closed day locks its cash entries until the owner reopens it.
"""
from .base import BaseModel, BusinessScopedMixin, db
from .sales import _in

EXPENSE_KINDS = ("expense", "income")
TRANSFER_KINDS = ("deposit", "withdrawal")  # deposit: cash -> bank; withdrawal: bank -> cash

DEFAULT_EXPENSE_CATEGORIES = [
    ("Rent", "expense"), ("Electricity", "expense"), ("Salary and wages", "expense"),
    ("Transport and freight", "expense"), ("Packing material", "expense"), ("Tea and refreshments", "expense"),
    ("Repairs and maintenance", "expense"), ("Other expense", "expense"),
    ("Commission received", "income"), ("Interest received", "income"), ("Other income", "income"),
]


class ExpenseCategory(BusinessScopedMixin, BaseModel):
    __tablename__ = "expense_categories"
    __table_args__ = (
        db.UniqueConstraint("business_id", "kind", "name", name="uq_expense_categories_business_kind_name"),
        db.CheckConstraint(_in("kind", EXPENSE_KINDS), name="kind_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(10), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Expense(BusinessScopedMixin, BaseModel):
    """An expense paid or other income received. Never edited; reversed with a reason."""

    __tablename__ = "expenses"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_expenses_business_id_number"),
        db.CheckConstraint(_in("kind", EXPENSE_KINDS), name="kind_valid"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.CheckConstraint("status IN ('posted', 'reversed')", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    kind = db.Column(db.String(10), nullable=False, index=True)
    entry_date = db.Column(db.Date, nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("expense_categories.id", ondelete="RESTRICT"), nullable=False,
                            index=True)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    payment_method_id = db.Column(db.Integer, db.ForeignKey("payment_methods.id", ondelete="RESTRICT"), nullable=False)
    party_name = db.Column(db.String(150))  # paid to / received from
    reference_no = db.Column(db.String(50))
    notes = db.Column(db.String(255))
    attachment_path = db.Column(db.String(255))  # relative to the upload folder
    attachment_name = db.Column(db.String(150))
    attachment_type = db.Column(db.String(50))
    status = db.Column(db.String(20), nullable=False, default="posted")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversed_at = db.Column(db.DateTime(timezone=True))
    reversal_date = db.Column(db.Date)
    reversed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason = db.Column(db.String(255))

    category = db.relationship("ExpenseCategory", lazy="joined")
    payment_method = db.relationship("PaymentMethod", lazy="joined")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    reversed_by = db.relationship("User", foreign_keys=[reversed_by_id])


class CashTransfer(BusinessScopedMixin, BaseModel):
    """Cash deposited in the bank, or withdrawn from it for the till."""

    __tablename__ = "cash_transfers"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_cash_transfers_business_id_number"),
        db.CheckConstraint(_in("kind", TRANSFER_KINDS), name="kind_valid"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.CheckConstraint("status IN ('posted', 'reversed')", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    kind = db.Column(db.String(12), nullable=False)
    transfer_date = db.Column(db.Date, nullable=False, index=True)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    reference_no = db.Column(db.String(50))
    notes = db.Column(db.String(255))
    status = db.Column(db.String(20), nullable=False, default="posted")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversed_at = db.Column(db.DateTime(timezone=True))
    reversal_date = db.Column(db.Date)
    reversed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason = db.Column(db.String(255))

    created_by = db.relationship("User", foreign_keys=[created_by_id])


class DayClose(BusinessScopedMixin, BaseModel):
    """Counted cash at the end of a day. At most one 'closed' row per day; reopening keeps the row."""

    __tablename__ = "day_closes"
    __table_args__ = (
        db.CheckConstraint("status IN ('closed', 'reopened')", name="status_valid"),
        db.CheckConstraint("counted_cash >= 0", name="counted_non_negative"),
        db.Index("uq_day_closes_closed", "business_id", "close_date", unique=True,
                 postgresql_where=db.text("status = 'closed'")),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    close_date = db.Column(db.Date, nullable=False, index=True)
    opening_cash = db.Column(db.Numeric(14, 2), nullable=False)
    cash_in = db.Column(db.Numeric(14, 2), nullable=False)
    cash_out = db.Column(db.Numeric(14, 2), nullable=False)
    expected_cash = db.Column(db.Numeric(14, 2), nullable=False)
    counted_cash = db.Column(db.Numeric(14, 2), nullable=False)
    difference = db.Column(db.Numeric(14, 2), nullable=False)  # counted - expected
    note = db.Column(db.String(255))
    status = db.Column(db.String(10), nullable=False, default="closed")
    closed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reopened_at = db.Column(db.DateTime(timezone=True))
    reopened_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reopen_reason = db.Column(db.String(255))

    closed_by = db.relationship("User", foreign_keys=[closed_by_id])
    reopened_by = db.relationship("User", foreign_keys=[reopened_by_id])
