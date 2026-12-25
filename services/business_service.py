"""Business (tenant) creation and settings."""
from datetime import date
from decimal import Decimal

from models import (
    DEFAULT_EXPENSE_CATEGORIES, DEFAULT_PAYMENT_METHODS, Business, BusinessSettings, DayClose, ExpenseCategory,
    PaymentMethod, Role, User, db,
)
from utils.http import Conflict, ValidationError

from . import audit
from .passwords import hash_password
from .permissions import DEFAULT_ROLES, permissions_by_code, sync_permissions

BUSINESS_FIELDS = ("name", "legal_name", "phone", "email", "gstin", "address_line1", "address_line2",
                   "city", "state", "state_code", "pincode")
SETTINGS_FIELDS = ("currency", "timezone", "invoice_prefix", "receipt_prefix", "purchase_prefix",
                   "return_prefix", "default_invoice_due_days", "label_layout", "max_staff_discount_percent",
                   "opening_cash", "cash_start_date", "bill_print_format")


def create_business(*, name, owner_email, owner_password, owner_first_name, owner_last_name=None, **business_fields):
    """Create a business with its settings, default roles, payment methods and an Owner user. Caller commits."""
    if db.session.execute(db.select(User.id).where(User.email == owner_email)).first():
        raise Conflict("A user with this email already exists.", {"owner_email": "already_exists"})

    sync_permissions()
    business = Business(name=name, **{k: v for k, v in business_fields.items() if k in BUSINESS_FIELDS})
    business.settings = BusinessSettings()
    db.session.add(business)
    db.session.flush()

    roles = {}
    for spec in DEFAULT_ROLES:
        role = Role(business_id=business.id, name=spec["name"], description=spec["description"],
                    system_key=spec["system_key"])
        role.permissions = permissions_by_code(spec["permissions"])
        db.session.add(role)
        roles[spec["system_key"]] = role

    for order, (method_name, kind) in enumerate(DEFAULT_PAYMENT_METHODS):
        db.session.add(PaymentMethod(business_id=business.id, name=method_name, kind=kind, sort_order=order))
    for category_name, kind in DEFAULT_EXPENSE_CATEGORIES:
        db.session.add(ExpenseCategory(business_id=business.id, name=category_name, kind=kind))

    owner = User(business_id=business.id, email=owner_email, first_name=owner_first_name,
                 last_name=owner_last_name, password_hash=hash_password(owner_password), is_active=True)
    owner.roles = [roles["owner"]]
    db.session.add(owner)
    db.session.flush()
    audit.record("business.created", entity_type="business", entity_id=business.id,
                 business_id=business.id, user_id=owner.id, details={"name": name})
    return business, owner


def serialize_settings(business):
    s = business.settings
    data = {field: getattr(business, field) for field in BUSINESS_FIELDS}
    data.update({field: getattr(s, field) for field in SETTINGS_FIELDS})
    data["id"] = business.id
    return data


def update_settings(business, changes):
    before = serialize_settings(business)
    cash_fields = {f for f in ("opening_cash", "cash_start_date") if f in changes
                   and changes[f] != getattr(business.settings, f)}
    if cash_fields and db.session.execute(DayClose.for_business(business.id).where(DayClose.status == "closed")).first():
        raise ValidationError("Days are already closed in the cash book, so the opening cash and start date are fixed.",
                              {f: "Fixed after the first day close" for f in cash_fields})
    for field, value in changes.items():
        if field in BUSINESS_FIELDS:
            setattr(business, field, value)
        elif field in SETTINGS_FIELDS:
            if isinstance(value, Decimal):
                value = value.quantize(Decimal("0.01"))
            setattr(business.settings, field, value)
    after = serialize_settings(business)
    plain = lambda v: str(v) if isinstance(v, (Decimal, date)) else v  # noqa: E731
    diff = {k: {"from": plain(before[k]), "to": plain(after[k])} for k in after if before[k] != after[k]}
    if diff:
        audit.record("business.settings_updated", entity_type="business", entity_id=business.id, details=diff)
    db.session.commit()
    return after
