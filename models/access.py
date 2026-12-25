"""Businesses (tenants), users, roles and permissions."""
from .base import BaseModel, BusinessScopedMixin, db

user_roles = db.Table(
    "user_roles",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)

role_permissions = db.Table(
    "role_permissions",
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("permission_id", db.Integer, db.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Business(BaseModel):
    __tablename__ = "businesses"

    name = db.Column(db.String(200), nullable=False)
    legal_name = db.Column(db.String(200))
    phone = db.Column(db.String(30))
    email = db.Column(db.String(200))
    gstin = db.Column(db.String(15))
    address_line1 = db.Column(db.String(200))
    address_line2 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    # GST state code (01-38). Decides CGST+SGST (same state) vs IGST (different state).
    state_code = db.Column(db.String(2))
    pincode = db.Column(db.String(10))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    settings = db.relationship("BusinessSettings", uselist=False, back_populates="business", cascade="all, delete-orphan")


class BusinessSettings(BaseModel):
    __tablename__ = "business_settings"
    __table_args__ = (
        db.CheckConstraint("label_layout IN ('thermal_50x25', 'thermal_75x50', 'a4_24')", name="label_layout_valid"),
        db.CheckConstraint("max_staff_discount_percent >= 0 AND max_staff_discount_percent <= 100",
                           name="max_staff_discount_range"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, unique=True)
    currency = db.Column(db.String(3), nullable=False, default="INR")
    timezone = db.Column(db.String(64), nullable=False, default="Asia/Kolkata")
    invoice_prefix = db.Column(db.String(20), nullable=False, default="INV-")
    receipt_prefix = db.Column(db.String(20), nullable=False, default="RCT-")
    purchase_prefix = db.Column(db.String(20), nullable=False, default="PUR-")
    return_prefix = db.Column(db.String(20), nullable=False, default="GR-")
    default_invoice_due_days = db.Column(db.Integer, nullable=False, default=0)
    label_layout = db.Column(db.String(20), nullable=False, default="thermal_50x25", server_default="thermal_50x25")
    # Billing staff may discount up to this % of a bill; more needs prices.override.
    max_staff_discount_percent = db.Column(db.Numeric(5, 2), nullable=False, default=5, server_default="5")
    # Cash book: cash in hand at the start of cash_start_date (entries before that date are ignored).
    opening_cash = db.Column(db.Numeric(14, 2), nullable=False, default=0, server_default="0")
    cash_start_date = db.Column(db.Date)
    # Bill print size (client: A4). 'both' offers A4 and the 80 mm receipt.
    bill_print_format = db.Column(db.String(10), nullable=False, default="a4", server_default="a4")

    business = db.relationship("Business", back_populates="settings")


class Permission(BaseModel):
    """Global permission catalogue, synced from services.permissions.PERMISSIONS."""

    __tablename__ = "permissions"

    code = db.Column(db.String(100), nullable=False, unique=True)
    module = db.Column(db.String(50), nullable=False)
    description = db.Column(db.String(255), nullable=False)


class Role(BusinessScopedMixin, BaseModel):
    __tablename__ = "roles"
    __table_args__ = (
        db.UniqueConstraint("business_id", "name", name="uq_roles_business_id_name"),
        db.UniqueConstraint("business_id", "system_key", name="uq_roles_business_id_system_key"),
    )

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255))
    # Set for the built-in roles (owner, manager, billing, inventory, accounts); NULL for custom roles.
    system_key = db.Column(db.String(50))

    permissions = db.relationship("Permission", secondary=role_permissions, lazy="selectin", order_by="Permission.code")

    @property
    def is_owner(self):
        return self.system_key == "owner"


class User(BusinessScopedMixin, BaseModel):
    __tablename__ = "users"

    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    # Email is the login name, unique across the installation.
    email = db.Column(db.String(200), nullable=False, unique=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100))
    phone = db.Column(db.String(30))
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(db.DateTime(timezone=True))
    # Bumped on password reset / deactivation so existing sessions stop working.
    session_version = db.Column(db.Integer, nullable=False, default=1)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    business = db.relationship("Business")
    roles = db.relationship("Role", secondary=user_roles, lazy="selectin", order_by="Role.name")

    @property
    def full_name(self):
        return " ".join(part for part in (self.first_name, self.last_name) if part)

    @property
    def permission_codes(self):
        return sorted({perm.code for role in self.roles for perm in role.permissions})

    @property
    def is_owner(self):
        return any(role.is_owner for role in self.roles)
