"""Suppliers and customers."""
from decimal import Decimal

from .base import BaseModel, BusinessScopedMixin, db


class PartyMixin(BusinessScopedMixin):
    """Fields shared by suppliers and customers."""

    code = db.Column(db.String(30), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    contact_person = db.Column(db.String(150))
    phone = db.Column(db.String(30))
    alt_phone = db.Column(db.String(30))
    email = db.Column(db.String(200))
    gstin = db.Column(db.String(15))
    address_line1 = db.Column(db.String(200))
    address_line2 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    state_code = db.Column(db.String(2))
    pincode = db.Column(db.String(10))
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Balance carried over from before this system. Set once at creation.
    opening_balance = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))


class Supplier(PartyMixin, BaseModel):
    """opening_balance = amount the shop owed the supplier when it started using the system."""

    __tablename__ = "suppliers"
    __table_args__ = (db.UniqueConstraint("business_id", "code", name="uq_suppliers_business_id_code"),)

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)


class Customer(PartyMixin, BaseModel):
    """opening_balance = amount the customer owed the shop. Posted to the customer ledger in Phase 6."""

    __tablename__ = "customers"
    __table_args__ = (
        db.UniqueConstraint("business_id", "code", name="uq_customers_business_id_code"),
        db.CheckConstraint("credit_limit IS NULL OR credit_limit >= 0", name="credit_limit_non_negative"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    # NULL = no limit set (credit rules are decided in Phase 6).
    credit_limit = db.Column(db.Numeric(14, 2))
