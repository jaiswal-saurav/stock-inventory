"""Bundles (the physical unit with a QR label) and the immutable stock movement ledger."""
from .base import BaseModel, BusinessScopedMixin, db, utcnow

BUNDLE_STATUSES = ("available", "partially_sold", "sold", "split", "damaged", "written_off")
# Bundles that still hold sellable pieces: they can be split, labelled and scanned for sale.
OPEN_BUNDLE_STATUSES = ("available", "partially_sold")
LABEL_LAYOUTS = ("thermal_50x25", "thermal_75x50", "a4_24")


class Bundle(BusinessScopedMixin, BaseModel):
    __tablename__ = "bundles"
    __table_args__ = (
        db.UniqueConstraint("business_id", "code", name="uq_bundles_business_id_code"),
        db.CheckConstraint("pieces_total > 0", name="pieces_total_positive"),
        db.CheckConstraint("pieces_available >= 0 AND pieces_available <= pieces_total", name="pieces_available_range"),
        db.CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in BUNDLE_STATUSES) + ")", name="status_valid"),
        db.CheckConstraint("parent_bundle_id IS NULL OR parent_bundle_id <> id", name="not_own_parent"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    code = db.Column(db.String(30), nullable=False)
    # The active QR token (random, reveals nothing). History, incl. revoked tokens, is in bundle_qr_codes.
    qr_token = db.Column(db.String(64), nullable=False, unique=True)
    # Set when this bundle was split off another one; the child keeps the parent's cost basis.
    parent_bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), index=True)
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
    print_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    last_printed_at = db.Column(db.DateTime(timezone=True))

    product = db.relationship("Product", lazy="joined")
    supplier = db.relationship("Supplier")
    purchase = db.relationship("Purchase")
    parent = db.relationship("Bundle", remote_side="Bundle.id")


class BundleQrCode(BusinessScopedMixin, db.Model):
    """Every QR token a bundle has had. One active at a time; revoked tokens stay so a scan of an
    old label can say it was replaced."""

    __tablename__ = "bundle_qr_codes"
    __table_args__ = (
        db.CheckConstraint("status IN ('active', 'revoked')", name="status_valid"),
        db.Index("uq_bundle_qr_codes_one_active", "bundle_id", unique=True,
                 postgresql_where=db.text("status = 'active'")),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    token = db.Column(db.String(64), nullable=False, unique=True)
    status = db.Column(db.String(10), nullable=False, default="active")
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    revoked_at = db.Column(db.DateTime(timezone=True))
    revoked_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    revoke_reason = db.Column(db.String(255))


class QrPrintLog(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE): one row per bundle per print."""

    __tablename__ = "qr_print_logs"
    __table_args__ = (
        db.CheckConstraint("copies BETWEEN 1 AND 20", name="copies_range"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    qr_code_id = db.Column(db.BigInteger, db.ForeignKey("bundle_qr_codes.id", ondelete="RESTRICT"), nullable=False)
    layout = db.Column(db.String(20), nullable=False)
    copies = db.Column(db.Integer, nullable=False, default=1)
    is_reprint = db.Column(db.Boolean, nullable=False, default=False)
    printed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    printed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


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
