"""Payment methods (cash, UPI, bank transfer, ...), used by supplier and customer payments."""
from .base import BaseModel, BusinessScopedMixin, db

PAYMENT_KINDS = ("cash", "upi", "bank", "cheque", "card", "other")

DEFAULT_PAYMENT_METHODS = [
    ("Cash", "cash"), ("UPI", "upi"), ("Bank transfer", "bank"), ("Cheque", "cheque"),
]


class PaymentMethod(BusinessScopedMixin, BaseModel):
    __tablename__ = "payment_methods"
    __table_args__ = (
        db.UniqueConstraint("business_id", "name", name="uq_payment_methods_business_id_name"),
        db.CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in PAYMENT_KINDS) + ")", name="kind_valid"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(50), nullable=False)
    kind = db.Column(db.String(20), nullable=False, default="other")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
