"""Bundles (the physical unit with a QR label) and the immutable stock movement ledger."""
from .base import BaseModel, BusinessScopedMixin, db, utcnow

BUNDLE_STATUSES = ("available", "partially_sold", "sold", "split", "damaged", "written_off")


class Bundle(BusinessScopedMixin, BaseModel):
    __tablename__ = "bundles"
    __table_args__ = (
        db.UniqueConstraint("business_id", "code", name="uq_bundles_business_id_code"),
        db.CheckConstraint("pieces_total > 0", name="pieces_total_positive"),
        db.CheckConstraint("pieces_available >= 0 AND pieces_available <= pieces_total", name="pieces_available_range"),
        db.CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in BUNDLE_STATUSES) + ")", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    code = db.Column(db.String(30), nullable=False)
    # Opaque random token printed in the QR code (Phase 3); reveals nothing about the bundle.
    qr_token = db.Column(db.String(64), nullable=False, unique=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchases.id", ondelete="RESTRICT"), index=True)
    purchase_line_id = db.Column(db.Integer, db.ForeignKey("purchase_lines.id", ondelete="RESTRICT"))
    pieces_total = db.Column(db.Integer, nullable=False)
    pieces_available = db.Column(db.Integer, nullable=False)
    purchase_price_per_bundle = db.Column(db.Numeric(12, 2), nullable=False)
    selling_price_per_bundle = db.Column(db.Numeric(12, 2), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="available", index=True)
    received_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    product = db.relationship("Product", lazy="joined")
    supplier = db.relationship("Supplier")
    purchase = db.relationship("Purchase")


class StockMovement(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE). quantity is signed, in pieces."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        db.CheckConstraint("quantity <> 0", name="quantity_non_zero"),
        db.CheckConstraint("balance_after >= 0", name="balance_after_non_negative"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    movement_type = db.Column(db.String(30), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    balance_after = db.Column(db.Integer, nullable=False)  # pieces left in the bundle afterwards
    reference_type = db.Column(db.String(30))
    reference_id = db.Column(db.Integer)
    note = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
