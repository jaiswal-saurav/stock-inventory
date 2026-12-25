"""Customer accounts: ledger, receipts (payments received), bill-wise allocations and refunds.

Mirrors the supplier side (models.purchasing) with the signs turned round:

  debit  = the customer owes more   (opening balance owed, confirmed bill, refund paid out,
                                       reversal of a receipt)
  credit = the customer owes less   (receipt, credit note from a goods return, cancelled bill,
                                       opening advance)
  balance receivable = SUM(debit - credit)   (negative = the shop holds the customer's money)
"""
from .base import BaseModel, BusinessScopedMixin, db, utcnow
from .sales import money

CUSTOMER_ENTRY_TYPES = ("opening", "invoice", "invoice_cancel", "invoice_revision", "payment", "payment_reversal",
                        "credit_note", "refund")


class CustomerLedgerEntry(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE)."""

    __tablename__ = "customer_ledger_entries"
    __table_args__ = (
        db.CheckConstraint("debit >= 0 AND credit >= 0", name="amounts_non_negative"),
        db.CheckConstraint("(debit > 0) <> (credit > 0)", name="one_side_only"),
        db.CheckConstraint("entry_type IN (" + ", ".join(f"'{t}'" for t in CUSTOMER_ENTRY_TYPES) + ")",
                           name="entry_type_valid"),
        db.Index("ix_customer_ledger_customer_date", "customer_id", "entry_date", "id"),
        db.Index("ix_customer_ledger_reference", "reference_type", "reference_id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    entry_date = db.Column(db.Date, nullable=False)
    due_date = db.Column(db.Date)  # bills only: when the amount falls due
    entry_type = db.Column(db.String(20), nullable=False)
    reference_type = db.Column(db.String(30))
    reference_id = db.Column(db.Integer)
    reference_no = db.Column(db.String(50))
    debit = money()
    credit = money()
    narration = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class CustomerPayment(BusinessScopedMixin, BaseModel):
    """Money received from a customer (a receipt). Never edited; a mistake is reversed."""

    __tablename__ = "customer_payments"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_customer_payments_business_id_number"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.CheckConstraint("status IN ('posted', 'reversed')", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    payment_date = db.Column(db.Date, nullable=False, index=True)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    payment_method_id = db.Column(db.Integer, db.ForeignKey("payment_methods.id", ondelete="RESTRICT"), nullable=False)
    reference_no = db.Column(db.String(50))  # UPI transaction id, cheque no. ... (never card data)
    notes = db.Column(db.String(255))
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="SET NULL"))  # taken at the counter
    status = db.Column(db.String(20), nullable=False, default="posted")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversed_at = db.Column(db.DateTime(timezone=True))
    reversal_date = db.Column(db.Date)
    reversed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason = db.Column(db.String(255))

    customer = db.relationship("Customer", lazy="joined")
    payment_method = db.relationship("PaymentMethod", lazy="joined")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    reversed_by = db.relationship("User", foreign_keys=[reversed_by_id])


class CustomerAllocation(BusinessScopedMixin, db.Model):
    """Which bill a credit settles.

    A *bill* is a debit ledger entry: a confirmed bill, an opening amount owed, or a refund paid out.
    A *credit* is a credit ledger entry: a receipt, a credit note, an opening advance, or the
    cancellation of a bill (always allocated in full to that bill).
    Bill outstanding = amount - active allocations; a credit's unallocated part is the customer's advance.
    The service keeps, per customer: no open bill while an unallocated credit exists.
    Allocations are only ever voided, never edited.
    """

    __tablename__ = "customer_allocations"
    __table_args__ = (
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.Index("ix_customer_allocations_bill", "bill_entry_id", postgresql_where=db.text("voided_at IS NULL")),
        db.Index("ix_customer_allocations_credit", "credit_entry_id", postgresql_where=db.text("voided_at IS NULL")),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    bill_entry_id = db.Column(db.BigInteger, db.ForeignKey("customer_ledger_entries.id", ondelete="RESTRICT"),
                              nullable=False)
    credit_entry_id = db.Column(db.BigInteger, db.ForeignKey("customer_ledger_entries.id", ondelete="RESTRICT"),
                                nullable=False)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    is_auto = db.Column(db.Boolean, nullable=False, default=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    voided_at = db.Column(db.DateTime(timezone=True))


class CustomerRefund(BusinessScopedMixin, BaseModel):
    """Money paid back to a customer out of their credit (advance or credit note)."""

    __tablename__ = "customer_refunds"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_customer_refunds_business_id_number"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    refund_date = db.Column(db.Date, nullable=False, index=True)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    payment_method_id = db.Column(db.Integer, db.ForeignKey("payment_methods.id", ondelete="RESTRICT"), nullable=False)
    goods_return_id = db.Column(db.Integer, db.ForeignKey("goods_returns.id", ondelete="RESTRICT"), index=True)
    reference_no = db.Column(db.String(50))
    notes = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    customer = db.relationship("Customer", lazy="joined")
    payment_method = db.relationship("PaymentMethod", lazy="joined")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
