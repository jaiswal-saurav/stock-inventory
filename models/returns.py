"""Goods returns (GR) against a dispatched bill, their inspection and the credit note they create.

draft (lines and pieces chosen, each line Pending inspection)
  -> each line inspected: good (back to sellable stock), damaged, or supplier_return (set aside)
  -> approved: stock moved out of "sold", credit note number given, customer ledger credited
or cancelled (drafts only).
Values come from the original bill line in proportion to the pieces returned, so a full
return of a line gives back exactly what was charged for it (discounts and GST included).
"""
from .base import BaseModel, BusinessScopedMixin, db
from .sales import _in, money

RETURN_STATUSES = ("draft", "approved", "cancelled")
RETURN_CONDITIONS = ("pending", "good", "damaged", "supplier_return")
# Where each condition puts the pieces when the return is approved.
CONDITION_BUCKETS = {"good": "available", "damaged": "damaged", "supplier_return": "quarantined"}


class GoodsReturn(BusinessScopedMixin, BaseModel):
    __tablename__ = "goods_returns"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_goods_returns_business_id_number"),
        db.UniqueConstraint("business_id", "credit_note_no", name="uq_goods_returns_business_id_credit_note_no"),
        db.CheckConstraint(_in("status", RETURN_STATUSES), name="status_valid"),
        db.CheckConstraint("status <> 'approved' OR credit_note_no IS NOT NULL", name="credit_note_when_approved"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    return_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(12), nullable=False, default="draft", index=True)
    reason = db.Column(db.String(255), nullable=False)
    notes = db.Column(db.String(255))
    credit_note_no = db.Column(db.String(30))
    credit_note_date = db.Column(db.Date)

    taxable_amount = money()
    cgst_amount = money()
    sgst_amount = money()
    igst_amount = money()
    tax_amount = money()
    round_off = money()
    total = money()

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    approved_at = db.Column(db.DateTime(timezone=True))
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at = db.Column(db.DateTime(timezone=True))
    cancelled_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    cancel_reason = db.Column(db.String(255))

    invoice = db.relationship("Invoice", lazy="joined")
    customer = db.relationship("Customer", lazy="joined")
    lines = db.relationship("GoodsReturnLine", back_populates="goods_return", cascade="all, delete-orphan",
                            order_by="GoodsReturnLine.id")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])
    cancelled_by = db.relationship("User", foreign_keys=[cancelled_by_id])


class GoodsReturnLine(BusinessScopedMixin, BaseModel):
    __tablename__ = "goods_return_lines"
    __table_args__ = (
        db.UniqueConstraint("goods_return_id", "invoice_line_id", name="uq_goods_return_lines_return_line"),
        db.CheckConstraint("pieces > 0", name="pieces_positive"),
        db.CheckConstraint(_in("condition", RETURN_CONDITIONS), name="condition_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    goods_return_id = db.Column(db.Integer, db.ForeignKey("goods_returns.id", ondelete="CASCADE"), nullable=False,
                                index=True)
    invoice_line_id = db.Column(db.Integer, db.ForeignKey("invoice_lines.id", ondelete="RESTRICT"), nullable=False,
                                index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    pieces = db.Column(db.Integer, nullable=False)
    condition = db.Column(db.String(20), nullable=False, default="pending")
    inspection_note = db.Column(db.String(255))
    inspected_at = db.Column(db.DateTime(timezone=True))
    inspected_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    taxable_amount = money()
    cgst_amount = money()
    sgst_amount = money()
    igst_amount = money()
    tax_amount = money()
    line_total = money()
    cost_amount = money()

    goods_return = db.relationship("GoodsReturn", back_populates="lines")
    invoice_line = db.relationship("InvoiceLine", lazy="joined")
    bundle = db.relationship("Bundle", lazy="joined")
    product = db.relationship("Product", lazy="joined")
    inspected_by = db.relationship("User", foreign_keys=[inspected_by_id])
