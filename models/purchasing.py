"""Purchases (supplier bills), supplier ledger and supplier payments."""
from decimal import Decimal

from .base import BaseModel, BusinessScopedMixin, db, utcnow

ZERO = Decimal("0.00")


def money(**kw):
    return db.Column(db.Numeric(14, 2), nullable=False, default=ZERO, **kw)


class Purchase(BusinessScopedMixin, BaseModel):
    """draft -> posted. Posting creates bundles, stock movements and the supplier ledger entry."""

    __tablename__ = "purchases"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_purchases_business_id_number"),
        db.CheckConstraint("status IN ('draft', 'posted', 'cancelled')", name="status_valid"),
        db.CheckConstraint("commission_percent >= 0 AND commission_percent <= 100", name="commission_percent_range"),
        db.CheckConstraint("round_off > -1 AND round_off < 1", name="round_off_range"),
        # The same supplier bill can't be entered twice.
        db.Index("uq_purchases_supplier_bill", "business_id", "supplier_id", "supplier_invoice_no", unique=True,
                 postgresql_where=db.text("supplier_invoice_no IS NOT NULL AND status <> 'cancelled'")),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30))  # assigned when posted
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    supplier_invoice_no = db.Column(db.String(50))
    supplier_invoice_date = db.Column(db.Date)
    purchase_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="draft", index=True)
    is_interstate = db.Column(db.Boolean, nullable=False, default=False)
    subtotal = money()
    cgst_total = money()
    sgst_total = money()
    igst_total = money()
    tax_total = money()
    round_off = db.Column(db.Numeric(4, 2), nullable=False, default=ZERO)
    total = money()
    notes = db.Column(db.Text)
    # Bought through an agent (decision Q19): commission % of the value before GST, owed to the agent.
    agent_id = db.Column(db.Integer, db.ForeignKey("agents.id", ondelete="RESTRICT"), index=True)
    commission_percent = db.Column(db.Numeric(5, 2), nullable=False, default=ZERO, server_default="0")
    commission_amount = money(server_default="0")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    posted_at = db.Column(db.DateTime(timezone=True))
    posted_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    supplier = db.relationship("Supplier", lazy="joined")
    agent = db.relationship("Agent", lazy="joined")
    lines = db.relationship("PurchaseLine", back_populates="purchase", order_by="PurchaseLine.line_no",
                            cascade="all, delete-orphan", lazy="selectin")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    posted_by = db.relationship("User", foreign_keys=[posted_by_id])


class PurchaseLine(BusinessScopedMixin, BaseModel):
    """Prices are per bundle and exclude GST."""

    __tablename__ = "purchase_lines"
    __table_args__ = (
        db.CheckConstraint("bundle_count > 0", name="bundle_count_positive"),
        db.CheckConstraint("pieces_per_bundle > 0", name="pieces_per_bundle_positive"),
        db.CheckConstraint("purchase_price_per_bundle >= 0", name="purchase_price_non_negative"),
        db.CheckConstraint("selling_price_per_bundle >= 0", name="selling_price_non_negative"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchases.id", ondelete="CASCADE"), nullable=False, index=True)
    line_no = db.Column(db.Integer, nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    bundle_count = db.Column(db.Integer, nullable=False)
    pieces_per_bundle = db.Column(db.Integer, nullable=False)
    purchase_price_per_bundle = db.Column(db.Numeric(12, 2), nullable=False)
    selling_price_per_bundle = db.Column(db.Numeric(12, 2), nullable=False)
    hsn_code = db.Column(db.String(8))
    gst_rate = db.Column(db.Numeric(5, 2), nullable=False, default=ZERO)
    taxable_amount = money()
    cgst_amount = money()
    sgst_amount = money()
    igst_amount = money()
    tax_amount = money()
    line_total = money()

    purchase = db.relationship("Purchase", back_populates="lines")
    product = db.relationship("Product", lazy="joined")


class SupplierLedgerEntry(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE).

    credit = the shop owes the supplier more (opening balance, posted purchase)
    debit  = the shop owes less (payment; goods returned to the supplier = debit note)
    balance payable = SUM(credit - debit)
    """

    __tablename__ = "supplier_ledger_entries"
    __table_args__ = (
        db.CheckConstraint("debit >= 0 AND credit >= 0", name="amounts_non_negative"),
        db.CheckConstraint("(debit > 0) <> (credit > 0)", name="one_side_only"),
        db.CheckConstraint("entry_type IN ('opening', 'purchase', 'payment', 'payment_reversal', 'supplier_return')",
                           name="entry_type_valid"),
        db.Index("ix_supplier_ledger_supplier_date", "supplier_id", "entry_date", "id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False)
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


class SupplierPayment(BusinessScopedMixin, BaseModel):
    """Money paid to a supplier. Never edited; a mistake is corrected by reversing it."""

    __tablename__ = "supplier_payments"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_supplier_payments_business_id_number"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.CheckConstraint("status IN ('posted', 'reversed')", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    payment_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    payment_method_id = db.Column(db.Integer, db.ForeignKey("payment_methods.id", ondelete="RESTRICT"), nullable=False)
    reference_no = db.Column(db.String(50))
    notes = db.Column(db.String(255))
    status = db.Column(db.String(20), nullable=False, default="posted")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversed_at = db.Column(db.DateTime(timezone=True))
    reversed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reversal_reason = db.Column(db.String(255))

    supplier = db.relationship("Supplier", lazy="joined")
    payment_method = db.relationship("PaymentMethod", lazy="joined")
    created_by = db.relationship("User", foreign_keys=[created_by_id])


class SupplierAllocation(BusinessScopedMixin, db.Model):
    """Which bill a payment (or debit note) settles.

    A *bill* is a credit ledger entry (posted purchase, or an opening balance owed).
    A *credit* is a debit ledger entry (payment, goods returned, or an opening advance).
    Bill outstanding = bill amount - active allocations to it; a credit's unallocated part is an advance.
    After every change the service keeps, per supplier: no open bill while an unallocated credit exists.
    Allocations are only ever voided (when a payment is reversed), never edited.
    """

    __tablename__ = "supplier_allocations"
    __table_args__ = (
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.Index("ix_supplier_allocations_bill", "bill_entry_id", postgresql_where=db.text("voided_at IS NULL")),
        db.Index("ix_supplier_allocations_credit", "credit_entry_id", postgresql_where=db.text("voided_at IS NULL")),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    bill_entry_id = db.Column(db.BigInteger, db.ForeignKey("supplier_ledger_entries.id", ondelete="RESTRICT"), nullable=False)
    credit_entry_id = db.Column(db.BigInteger, db.ForeignKey("supplier_ledger_entries.id", ondelete="RESTRICT"),
                                nullable=False)
    amount = db.Column(db.Numeric(14, 2), nullable=False)
    is_auto = db.Column(db.Boolean, nullable=False, default=True)  # False = chosen by the user
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    voided_at = db.Column(db.DateTime(timezone=True))
