from sqlalchemy import func, select
from sqlalchemy.orm import column_property

from .base import BaseModel, BusinessScopedMixin, db, utcnow  # noqa: F401
from .access import Business, BusinessSettings, Permission, Role, User, role_permissions, user_roles  # noqa: F401
from .operations import AuditLog, DocumentSequence, IdempotencyKey  # noqa: F401
from .catalog import Product, ProductCategory  # noqa: F401
from .partners import Customer, Supplier  # noqa: F401
from .payments import DEFAULT_PAYMENT_METHODS, PAYMENT_KINDS, PaymentMethod  # noqa: F401
from .purchasing import Purchase, PurchaseLine, SupplierAllocation, SupplierLedgerEntry, SupplierPayment  # noqa: F401
from .sales import (  # noqa: F401
    DELIVERY_METHODS, DELIVERY_STATUSES, DOC_TYPES, ORDER_STATUSES, PAYMENT_STATUSES, Invoice, InvoiceEvent, InvoiceLine,
    InvoiceRevision,
)
from .agents import AGENT_ENTRY_TYPES, Agent, AgentLedgerEntry, AgentPayment  # noqa: F401
from .receivables import (  # noqa: F401
    CUSTOMER_ENTRY_TYPES, CustomerAllocation, CustomerLedgerEntry, CustomerPayment, CustomerRefund,
)
from .returns import CONDITION_BUCKETS, RETURN_CONDITIONS, RETURN_STATUSES, GoodsReturn, GoodsReturnLine  # noqa: F401
from .cash import (  # noqa: F401
    DEFAULT_EXPENSE_CATEGORIES, EXPENSE_KINDS, TRANSFER_KINDS, CashTransfer, DayClose, Expense, ExpenseCategory,
)
from .inventory import (  # noqa: F401
    ADJUSTMENT_ACTIONS, ADJUSTMENT_STATUSES, BUCKET_COLUMNS, BUNDLE_STATUSES, LABEL_LAYOUTS, ON_HAND_BUCKETS,
    OPEN_BUNDLE_STATUSES, RESERVATION_STATUSES, STOCK_BUCKETS, Bundle, BundleQrCode, DesignQr, QrPrintLog, StockAdjustment,
    StockCount, StockCountLine, StockMovement, StockReservation,
)

# Derived, read-only values (computed by the database, sortable in list endpoints).
Supplier.balance = column_property(
    select(func.coalesce(func.sum(SupplierLedgerEntry.credit - SupplierLedgerEntry.debit), 0))
    .where(SupplierLedgerEntry.supplier_id == Supplier.id)
    .correlate_except(SupplierLedgerEntry)
    .scalar_subquery(),
    deferred=True,
)

Agent.balance = column_property(
    select(func.coalesce(func.sum(AgentLedgerEntry.credit - AgentLedgerEntry.debit), 0))
    .where(AgentLedgerEntry.agent_id == Agent.id)
    .correlate_except(AgentLedgerEntry)
    .scalar_subquery(),
    deferred=True,
)

Customer.balance = column_property(
    select(func.coalesce(func.sum(CustomerLedgerEntry.debit - CustomerLedgerEntry.credit), 0))
    .where(CustomerLedgerEntry.customer_id == Customer.id)
    .correlate_except(CustomerLedgerEntry)
    .scalar_subquery(),
    deferred=True,
)

Product.available_pieces = column_property(
    select(func.coalesce(func.sum(Bundle.pieces_available), 0))
    .where(Bundle.product_id == Product.id)
    .correlate_except(Bundle)
    .scalar_subquery(),
    deferred=True,
)

Product.available_bundles = column_property(
    select(func.count(Bundle.id))
    .where(Bundle.product_id == Product.id, Bundle.pieces_available > 0)
    .correlate_except(Bundle)
    .scalar_subquery(),
    deferred=True,
)
