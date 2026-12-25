"""Bundles (the physical unit with a QR label) and the immutable stock movement ledger."""
from .base import BaseModel, BusinessScopedMixin, db, utcnow

BUNDLE_STATUSES = ("available", "partially_sold", "quarantined", "damaged", "sold", "split", "returned", "written_off")

# Where a bundle's pieces are. Every piece received is in exactly one bucket, and each bucket
# equals the sum of its stock movements. available + reserved = in the shop and sellable/promised;
# damaged + quarantined = in the shop but not sellable; the rest have left the bundle.
STOCK_BUCKETS = ("available", "reserved", "damaged", "quarantined", "sold", "supplier_returned", "written_off",
                 "split_out")
BUCKET_COLUMNS = {b: f"pieces_{b}" for b in STOCK_BUCKETS}
ON_HAND_BUCKETS = ("available", "reserved", "damaged", "quarantined")
# Bundles that still hold sellable pieces: they can be split, labelled and scanned for sale.
OPEN_BUNDLE_STATUSES = ("available", "partially_sold")
LABEL_LAYOUTS = ("thermal_50x25", "thermal_75x50", "a4_24")


class DesignQr(BusinessScopedMixin, BaseModel):
    """One QR per supplier ("company") + design code (decision Q17, 25 Dec 2026). Every bundle of that
    design from that supplier carries it; billing scans it, picks the colour and takes pieces from the
    oldest bundle first. Bundles keep their own code and QR for stock tracking."""

    __tablename__ = "design_qrs"
    __table_args__ = (
        db.UniqueConstraint("business_id", "supplier_id", "design_key", name="uq_design_qrs_supplier_design"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    design_code = db.Column(db.String(50), nullable=False)   # as first entered, for display
    design_key = db.Column(db.String(50), nullable=False)    # upper-case, spaces removed: the match key
    token = db.Column(db.String(64), nullable=False, unique=True)
    print_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    last_printed_at = db.Column(db.DateTime(timezone=True))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    supplier = db.relationship("Supplier", lazy="joined")


class Bundle(BusinessScopedMixin, BaseModel):
    __tablename__ = "bundles"
    __table_args__ = (
        db.UniqueConstraint("business_id", "code", name="uq_bundles_business_id_code"),
        db.CheckConstraint("pieces_total > 0", name="pieces_total_positive"),
        # No bucket may go negative (spec: never negative available stock).
        db.CheckConstraint(" AND ".join(f"{c} >= 0" for c in BUCKET_COLUMNS.values()) + " AND pieces_found >= 0",
                           name="buckets_non_negative"),
        # Conservation: every piece received (plus any found in a count) is in exactly one bucket.
        db.CheckConstraint(" + ".join(BUCKET_COLUMNS.values()) + " = pieces_total + pieces_found",
                           name="pieces_conserved"),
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
    design_qr_id = db.Column(db.Integer, db.ForeignKey("design_qrs.id", ondelete="RESTRICT"), index=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchases.id", ondelete="RESTRICT"), index=True)
    purchase_line_id = db.Column(db.Integer, db.ForeignKey("purchase_lines.id", ondelete="RESTRICT"))
    pieces_total = db.Column(db.Integer, nullable=False)
    pieces_available = db.Column(db.Integer, nullable=False)
    pieces_reserved = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    pieces_damaged = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    pieces_quarantined = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    pieces_sold = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    pieces_supplier_returned = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    pieces_written_off = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    pieces_split_out = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Extra pieces found in a stock count (added to available); keeps the conservation check exact.
    pieces_found = db.Column(db.Integer, nullable=False, default=0, server_default="0")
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
    design_qr = db.relationship("DesignQr")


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
    """Append-only (a database trigger blocks UPDATE/DELETE): one row per label printed: a bundle's
    label (with its bundle QR or its design QR, qr_kind) or a design label on its own."""

    __tablename__ = "qr_print_logs"
    __table_args__ = (
        db.CheckConstraint("copies BETWEEN 1 AND 20", name="copies_range"),
        db.CheckConstraint("qr_kind IN ('bundle', 'design')", name="qr_kind_valid"),
        db.CheckConstraint("bundle_id IS NOT NULL OR design_qr_id IS NOT NULL", name="bundle_or_design"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), index=True)
    qr_code_id = db.Column(db.BigInteger, db.ForeignKey("bundle_qr_codes.id", ondelete="RESTRICT"))
    design_qr_id = db.Column(db.Integer, db.ForeignKey("design_qrs.id", ondelete="RESTRICT"), index=True)
    qr_kind = db.Column(db.String(10), nullable=False, default="bundle", server_default="bundle")
    layout = db.Column(db.String(20), nullable=False)
    copies = db.Column(db.Integer, nullable=False, default=1)
    is_reprint = db.Column(db.Boolean, nullable=False, default=False)
    printed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    printed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class StockMovement(BusinessScopedMixin, db.Model):
    """Append-only (a database trigger blocks UPDATE/DELETE). quantity is signed, in pieces, and
    applies to one bucket of one bundle; balance_after is that bucket's balance afterwards.
    A transfer between buckets (e.g. available -> damaged) is two rows."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        db.CheckConstraint("quantity <> 0", name="quantity_non_zero"),
        db.CheckConstraint("balance_after >= 0", name="balance_after_non_negative"),
        db.CheckConstraint("bucket IN (" + ", ".join(f"'{b}'" for b in STOCK_BUCKETS) + ")", name="bucket_valid"),
        db.Index("ix_stock_movements_bundle_bucket", "bundle_id", "bucket"),
    )

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    movement_type = db.Column(db.String(30), nullable=False)
    bucket = db.Column(db.String(20), nullable=False, default="available", server_default="available")
    quantity = db.Column(db.Integer, nullable=False)
    balance_after = db.Column(db.Integer, nullable=False)  # pieces left in the bundle afterwards
    reference_type = db.Column(db.String(30))
    reference_id = db.Column(db.Integer)
    note = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


RESERVATION_STATUSES = ("active", "released", "consumed")


class StockReservation(BusinessScopedMixin, BaseModel):
    """Pieces promised to a confirmed invoice (Phase 5): available -> reserved. Released back to
    available on cancellation, or consumed (reserved -> sold) when the goods are dispatched."""

    __tablename__ = "stock_reservations"
    __table_args__ = (
        db.CheckConstraint("pieces > 0", name="pieces_positive"),
        db.CheckConstraint("status IN ('active', 'released', 'consumed')", name="status_valid"),
        db.Index("ix_stock_reservations_reference", "business_id", "reference_type", "reference_id"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    pieces = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="active", index=True)
    reference_type = db.Column(db.String(30), nullable=False)
    reference_id = db.Column(db.Integer, nullable=False)
    note = db.Column(db.String(255))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    closed_at = db.Column(db.DateTime(timezone=True))
    closed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    bundle = db.relationship("Bundle", lazy="joined")


# Allowed adjustment actions: action -> (allowed source buckets, target bucket). "found" has no source.
ADJUSTMENT_ACTIONS = {
    "mark_damaged": (("available", "quarantined"), "damaged"),
    "quarantine": (("available",), "quarantined"),
    "release": (("quarantined",), "available"),
    "restore": (("damaged",), "available"),
    "write_off": (("available", "damaged", "quarantined"), "written_off"),
    "return_to_supplier": (("available", "damaged", "quarantined"), "supplier_returned"),
    "found": ((), "available"),
}
ADJUSTMENT_STATUSES = ("pending", "approved", "rejected", "cancelled")


class StockAdjustment(BusinessScopedMixin, BaseModel):
    """A requested stock correction. It changes stock only when approved (one transaction)."""

    __tablename__ = "stock_adjustments"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_stock_adjustments_business_id_number"),
        db.CheckConstraint("pieces > 0", name="pieces_positive"),
        db.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'cancelled')", name="status_valid"),
        db.CheckConstraint("action IN (" + ", ".join(f"'{a}'" for a in ADJUSTMENT_ACTIONS) + ")", name="action_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    action = db.Column(db.String(30), nullable=False)
    from_bucket = db.Column(db.String(20))
    to_bucket = db.Column(db.String(20), nullable=False)
    pieces = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="pending", index=True)
    stock_count_id = db.Column(db.Integer, db.ForeignKey("stock_counts.id", ondelete="RESTRICT"), index=True)
    # Supplier returns: value debited to the supplier (cost of the pieces + GST at the purchase rate).
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="RESTRICT"))
    debit_amount = db.Column(db.Numeric(14, 2))
    requested_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    decided_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    decided_at = db.Column(db.DateTime(timezone=True))
    decision_note = db.Column(db.String(255))

    bundle = db.relationship("Bundle", lazy="joined")


class StockCount(BusinessScopedMixin, BaseModel):
    """A physical count: scan bundles, enter the pieces found, then finish to raise adjustments
    for the differences."""

    __tablename__ = "stock_counts"
    __table_args__ = (
        db.UniqueConstraint("business_id", "number", name="uq_stock_counts_business_id_number"),
        db.CheckConstraint("status IN ('open', 'finished', 'cancelled')", name="status_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    number = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="open", index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("product_categories.id", ondelete="RESTRICT"))
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"))
    note = db.Column(db.String(255))
    started_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    finished_at = db.Column(db.DateTime(timezone=True))
    finished_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))


class StockCountLine(BusinessScopedMixin, BaseModel):
    __tablename__ = "stock_count_lines"
    __table_args__ = (
        db.UniqueConstraint("stock_count_id", "bundle_id", name="uq_stock_count_lines_count_bundle"),
        db.CheckConstraint("counted_pieces >= 0", name="counted_non_negative"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_count_id = db.Column(db.Integer, db.ForeignKey("stock_counts.id", ondelete="CASCADE"), nullable=False, index=True)
    bundle_id = db.Column(db.Integer, db.ForeignKey("bundles.id", ondelete="RESTRICT"), nullable=False)
    # Sellable pieces the system expected in the bundle (available + reserved) when it was counted.
    expected_pieces = db.Column(db.Integer, nullable=False)
    counted_pieces = db.Column(db.Integer, nullable=False)
    counted_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    bundle = db.relationship("Bundle", lazy="joined")
