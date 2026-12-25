"""Audit log and document numbering."""
from sqlalchemy.dialects.postgresql import JSONB

from .base import BusinessScopedMixin, db, utcnow


class AuditLog(BusinessScopedMixin, db.Model):
    """Append-only record of sensitive actions. Never updated or deleted by the app."""

    __tablename__ = "audit_logs"

    id = db.Column(db.BigInteger, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(50))
    entity_id = db.Column(db.String(50))
    details = db.Column(JSONB, nullable=False, default=dict)
    ip_address = db.Column(db.String(45))
    request_id = db.Column(db.String(64))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class DocumentSequence(BusinessScopedMixin, db.Model):
    """Per-business running numbers for invoices, receipts, purchases and returns."""

    __tablename__ = "document_sequences"
    __table_args__ = (
        db.UniqueConstraint("business_id", "doc_type", name="uq_document_sequences_business_id_doc_type"),
        db.CheckConstraint("next_value > 0", name="next_value_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    doc_type = db.Column(db.String(30), nullable=False)
    next_value = db.Column(db.Integer, nullable=False, default=1)
    padding = db.Column(db.Integer, nullable=False, default=5)
