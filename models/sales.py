"""Sales: invoices (tax invoices and estimates), their lines and the order / delivery history.

One invoice row is also the customer's order: it carries three separate statuses
(order, delivery, payment). Lines are bundle-based: a line sells some or all pieces of one
bundle, with the selling rate, cost, discount and tax copied onto the line when it is saved
and frozen once the invoice is confirmed.
"""
from decimal import Decimal

from .base import BaseModel, BusinessScopedMixin, db, utcnow

ZERO = Decimal("0.00")

DOC_TYPES = ("tax_invoice", "estimate")
ORDER_STATUSES = ("draft", "confirmed", "processing", "completed", "cancelled")
DELIVERY_STATUSES = ("in_shop", "ready_for_dispatch", "dispatched", "on_the_way", "reached_destination",
                     "delivered", "failed_returned")
PAYMENT_STATUSES = ("unpaid", "partially_paid", "paid", "overpaid")
DELIVERY_METHODS = ("pickup", "transport", "own_vehicle", "courier")


def money(**kw):
    return db.Column(db.Numeric(14, 2), nullable=False, default=ZERO, **kw)


def _in(column, values):
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class Invoice(BusinessScopedMixin, BaseModel):
    """draft -> confirmed (number, stock reserved) -> dispatched (stock sold) ... or cancelled."""

    __tablename__ = "invoices"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_invoices_business_id_number"),
        db.CheckConstraint(_in("doc_type", DOC_TYPES), name="doc_type_valid"),
        db.CheckConstraint(_in("order_status", ORDER_STATUSES), name="order_status_valid"),
        db.CheckConstraint(_in("delivery_status", DELIVERY_STATUSES), name="delivery_status_valid"),
        db.CheckConstraint(_in("payment_status", PAYMENT_STATUSES), name="payment_status_valid"),
        db.CheckConstraint("delivery_method IS NULL OR " + _in("delivery_method", DELIVERY_METHODS),
                           name="delivery_method_valid"),
        db.CheckConstraint("round_off >= -0.50 AND round_off <= 0.50", name="round_off_range"),
        db.CheckConstraint("bill_discount >= 0", name="bill_discount_non_negative"),
        db.CheckConstraint("order_status = 'draft' OR number IS NOT NULL", name="number_when_confirmed"),
        # At most one open amendment draft per invoice.
        db.Index("uq_invoices_open_amendment", "replaces_invoice_id", unique=True,
                 postgresql_where=db.text("replaces_invoice_id IS NOT NULL AND order_status = 'draft'")),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    doc_type = db.Column(db.String(12), nullable=False, default="tax_invoice")
    number = db.Column(db.String(30))  # assigned on confirmation
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    invoice_date = db.Column(db.Date, nullable=False, index=True)
    due_date = db.Column(db.Date)
    order_status = db.Column(db.String(12), nullable=False, default="draft", index=True)
    delivery_status = db.Column(db.String(20), nullable=False, default="in_shop", index=True)
    payment_status = db.Column(db.String(15), nullable=False, default="unpaid", index=True)

    # Customer details copied at confirmation, so the printed bill never changes.
    customer_name = db.Column(db.String(200))
    customer_phone = db.Column(db.String(30))
    customer_gstin = db.Column(db.String(15))
    customer_address = db.Column(db.Text)
    place_of_supply = db.Column(db.String(2))  # GST state code
    is_interstate = db.Column(db.Boolean, nullable=False, default=False)

    gross_total = money()           # lines at their rates, before any discount
    line_discount_total = money()
    bill_discount = money()         # amount off the whole bill (spread over lines for tax)
    subtotal = money()              # taxable value
    cgst_total = money()
    sgst_total = money()
    igst_total = money()
    tax_total = money()
    round_off = db.Column(db.Numeric(4, 2), nullable=False, default=ZERO)
    total = money()
    amount_paid = money()           # maintained by payments (Phase 6)

    # Rate changes or discounts above the staff limit need prices.override and a reason.
    override_reason = db.Column(db.String(255))
    override_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    # Confirmed although it took the customer over their credit limit (Phase 6).
    credit_override_reason = db.Column(db.String(255))
    credit_override_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    delivery_method = db.Column(db.String(12))
    transporter = db.Column(db.String(150))
    tracking_no = db.Column(db.String(100))
    vehicle_no = db.Column(db.String(30))
    delivery_address = db.Column(db.Text)
    dispatch_date = db.Column(db.Date)
    expected_delivery_date = db.Column(db.Date)
    delivered_at = db.Column(db.DateTime(timezone=True))

    notes = db.Column(db.Text)
    replaces_invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="RESTRICT"), index=True)
    cancel_reason = db.Column(db.String(255))
    # Edited after confirmation with the same number (decision Q18): 1 = never edited.
    # The draft that edits it carries replaces_invoice_id; earlier versions are in invoice_revisions.
    revision_no = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    revised_at = db.Column(db.DateTime(timezone=True))
    revised_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    confirmed_at = db.Column(db.DateTime(timezone=True))
    confirmed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    dispatched_at = db.Column(db.DateTime(timezone=True))
    dispatched_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at = db.Column(db.DateTime(timezone=True))
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    customer = db.relationship("Customer", lazy="joined")
    lines = db.relationship("InvoiceLine", back_populates="invoice", order_by="InvoiceLine.line_no",
                            cascade="all, delete-orphan", lazy="selectin")
    replaces = db.relationship("Invoice", remote_side="Invoice.id", foreign_keys=[replaces_invoice_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    confirmed_by = db.relationship("User", foreign_keys=[confirmed_by_id])
    dispatched_by = db.relationship("User", foreign_keys=[dispatched_by_id])
    cancelled_by = db.relationship("User", foreign_keys=[cancelled_by_id])
    override_by = db.relationship("User", foreign_keys=[override_by_id])
    credit_override_by = db.relationship("User", foreign_keys=[credit_override_by_id])
    revised_by = db.relationship("User", foreign_keys=[revised_by_id])


class InvoiceLine(BusinessScopedMixin, BaseModel):
    """Some or all pieces of one bundle. Amounts exclude GST; rates are per piece."""

    __tablename__ = "invoice_lines"
    __table_args__ = (
        db.UniqueConstraint("invoice_id", "bundle_id", name="uq_invoice_lines_invoice_id_bundle_id"),
        db.CheckConstraint("pieces > 0", name="pieces_positive"),
        db.CheckConstraint("pieces <= bundle_pieces_total", name="pieces_within_bundle"),
        db.CheckConstraint("discount_percent >= 0 AND discount_percent <= 100", name="discount_percent_range"),
        db.CheckConstraint("rate_per_piece >= 0", name="rate_non_negative"),
        db.CheckConstraint("taxable_amount >= 0", name="taxable_non_negative"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    line_no = db.Column(db.Integer, nullable=False)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    pieces = db.Column(db.Integer, nullable=False)
    bundle_pieces_total = db.Column(db.Integer, nullable=False)
    # Bundle selling price when saved; list_amount = price / pieces_total x pieces.
    list_price_per_bundle = db.Column(db.Numeric(12, 2), nullable=False)
    list_amount = money()
    rate_per_piece = db.Column(db.Numeric(12, 2), nullable=False)
    rate_overridden = db.Column(db.Boolean, nullable=False, default=False)
    amount = money()                # at the line's rate, before discount
    discount_percent = db.Column(db.Numeric(5, 2), nullable=False, default=ZERO)
    discount_amount = money()
    bill_discount_share = money()
    taxable_amount = money()
    hsn_code = db.Column(db.String(8))
    gst_rate = db.Column(db.Numeric(5, 2), nullable=False, default=ZERO)
    cgst_amount = money()
    sgst_amount = money()
    igst_amount = money()
    tax_amount = money()
    line_total = money()
    cost_amount = money()           # purchase cost of these pieces (hidden from billing staff)
    reservation_id = db.Column(db.Integer, db.ForeignKey("stock_reservations.id", ondelete="RESTRICT"))

    invoice = db.relationship("Invoice", back_populates="lines")
    bundle = db.relationship("Bundle", lazy="joined")
    product = db.relationship("Product", lazy="joined")
    reservation = db.relationship("StockReservation")


class InvoiceEvent(BusinessScopedMixin, db.Model):
    """Append-only history of order and delivery status changes."""

    __tablename__ = "invoice_events"
    __table_args__ = (
        db.CheckConstraint("kind IN ('order', 'delivery', 'edit')", name="kind_valid"),
        db.Index("ix_invoice_events_invoice", "invoice_id", "id"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    from_status = db.Column(db.String(20))
    to_status = db.Column(db.String(20), nullable=False)
    note = db.Column(db.String(255))
    details = db.Column(db.JSON)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    created_by = db.relationship("User")


class InvoiceRevision(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE): the bill as it was before an edit.
    revision_no is the version that was replaced (1 = the bill as first confirmed)."""

    __tablename__ = "invoice_revisions"
    __table_args__ = (
        db.UniqueConstraint("invoice_id", "revision_no", name="uq_invoice_revisions_invoice_revision"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False, index=True)
    revision_no = db.Column(db.Integer, nullable=False)
    snapshot = db.Column(db.JSON, nullable=False)     # header, customer, lines and totals of that version
    total_before = db.Column(db.Numeric(14, 2), nullable=False)
    total_after = db.Column(db.Numeric(14, 2), nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    created_by = db.relationship("User")
