"""Product categories and products (one product = one saree design sold by the bundle)."""
from decimal import Decimal

from .base import BaseModel, BusinessScopedMixin, db


class ProductCategory(BusinessScopedMixin, BaseModel):
    __tablename__ = "product_categories"
    __table_args__ = (db.UniqueConstraint("business_id", "name", name="uq_product_categories_business_id_name"),)

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Product(BusinessScopedMixin, BaseModel):
    __tablename__ = "products"
    __table_args__ = (
        db.UniqueConstraint("business_id", "sku", name="uq_products_business_id_sku"),
        db.CheckConstraint("gst_rate >= 0 AND gst_rate <= 40", name="gst_rate_range"),
        db.CheckConstraint("default_pieces_per_bundle IS NULL OR default_pieces_per_bundle > 0",
                           name="default_pieces_positive"),
        db.CheckConstraint("purchase_price_per_bundle IS NULL OR purchase_price_per_bundle >= 0",
                           name="purchase_price_non_negative"),
        db.CheckConstraint("selling_price_per_bundle IS NULL OR selling_price_per_bundle >= 0",
                           name="selling_price_non_negative"),
        db.CheckConstraint("reorder_level IS NULL OR reorder_level >= 0", name="reorder_level_non_negative"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("product_categories.id", ondelete="RESTRICT"), index=True)
    sku = db.Column(db.String(50), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    design_no = db.Column(db.String(50))
    fabric = db.Column(db.String(100))
    color = db.Column(db.String(100))
    hsn_code = db.Column(db.String(8))
    gst_rate = db.Column(db.Numeric(5, 2), nullable=False, default=Decimal("5.00"))
    # Defaults suggested on purchase lines; each purchase line records its own actual values.
    default_pieces_per_bundle = db.Column(db.Integer)
    purchase_price_per_bundle = db.Column(db.Numeric(12, 2))
    selling_price_per_bundle = db.Column(db.Numeric(12, 2))
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Low-stock alert when available pieces fall to this level or below (NULL/0 = no alert).
    reorder_level = db.Column(db.Integer)

    category = db.relationship("ProductCategory", lazy="joined")
