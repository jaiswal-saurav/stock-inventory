"""Permission catalogue and the default roles from spec §4.

Codes for later phases are defined now so roles are set up once; the matching
endpoints check them as each phase lands. The owner can change any role except
Owner, which always has every permission.
"""
from models import Permission, db

# (code, module, description)
PERMISSIONS = [
    ("dashboard.view", "Dashboard", "View the dashboard"),
    ("business.settings.view", "Business", "View business settings"),
    ("business.settings.manage", "Business", "Change business settings"),
    ("users.view", "Users & roles", "View users"),
    ("users.manage", "Users & roles", "Create, edit, deactivate users and reset passwords"),
    ("roles.view", "Users & roles", "View roles and permissions"),
    ("roles.manage", "Users & roles", "Create and edit roles"),
    ("products.view", "Masters", "View products and categories"),
    ("products.manage", "Masters", "Create and edit products and categories"),
    ("suppliers.view", "Masters", "View suppliers"),
    ("suppliers.manage", "Masters", "Create and edit suppliers"),
    ("customers.view", "Masters", "View customers"),
    ("customers.manage", "Masters", "Create and edit customers"),
    ("purchases.view", "Purchases", "View purchases"),
    ("purchases.manage", "Purchases", "Create and edit purchase drafts"),
    ("purchases.receive", "Purchases", "Receive and post purchased stock"),
    ("supplier_ledger.view", "Supplier accounts", "View supplier balances, ledger and payments"),
    ("supplier_payments.create", "Supplier accounts", "Record payments to suppliers"),
    ("supplier_payments.reverse", "Supplier accounts", "Reverse supplier payments"),
    ("bundles.view", "Bundles & QR", "View bundles"),
    ("bundles.manage", "Bundles & QR", "Create and edit bundles"),
    ("bundles.split", "Bundles & QR", "Split bundles"),
    ("qr.print", "Bundles & QR", "Print, reprint and replace QR labels"),
    ("inventory.view", "Inventory", "View stock and movements"),
    ("inventory.adjust", "Inventory", "Request stock adjustments"),
    ("inventory.approve", "Inventory", "Approve stock adjustments"),
    ("invoices.view", "Billing", "View invoices"),
    ("invoices.create", "Billing", "Create invoice drafts"),
    ("invoices.confirm", "Billing", "Confirm invoices"),
    ("invoices.dispatch", "Billing", "Dispatch invoices"),
    ("invoices.cancel", "Billing", "Cancel invoices"),
    ("invoices.edit", "Billing", "Edit confirmed bills (same number, history kept)"),
    ("prices.override", "Billing", "Override selling prices"),
    ("orders.view", "Orders", "View orders and deliveries"),
    ("orders.manage", "Orders", "Update orders and delivery status"),
    ("payments.view", "Payments", "View payments and receipts"),
    ("payments.create", "Payments", "Record and allocate payments"),
    ("payments.reverse", "Payments", "Reverse payments"),
    ("ledger.view", "Payments", "View customer ledgers and outstanding"),
    ("returns.view", "Returns", "View goods returns"),
    ("returns.create", "Returns", "Create goods returns"),
    ("returns.inspect", "Returns", "Inspect returned items"),
    ("returns.approve", "Returns", "Approve goods returns"),
    ("returns.settle", "Returns", "Refund customer credit or return value"),
    ("credit.override", "Payments", "Confirm bills over a customer's credit limit"),
    ("expenses.view", "Cash & expenses", "View expenses and other income"),
    ("expenses.manage", "Cash & expenses", "Record and reverse expenses and other income"),
    ("cashbook.view", "Cash & expenses", "View the cash book"),
    ("cashbook.manage", "Cash & expenses", "Record bank deposits / withdrawals and close the day"),
    ("cashbook.reopen", "Cash & expenses", "Reopen a closed day"),
    ("reports.view", "Reports", "View operational reports"),
    ("reports.financial", "Reports", "View financial reports and margins"),
    ("system.view", "System", "View version, backup and update status"),
    ("system.audit_log", "System", "View the audit log"),
]

ALL_CODES = [code for code, _, _ in PERMISSIONS]

DEFAULT_ROLES = [
    {
        "system_key": "owner",
        "name": "Owner",
        "description": "All modules, settings, price overrides, approvals, users and system controls.",
        "permissions": ALL_CODES,
    },
    {
        "system_key": "manager",
        "name": "Manager",
        "description": "Purchases, bundles, inventory, billing, dispatch, orders, collections, returns, cash book and operational reports.",
        "permissions": [
            "dashboard.view", "business.settings.view", "users.view",
            "products.view", "products.manage", "suppliers.view", "suppliers.manage",
            "customers.view", "customers.manage",
            "purchases.view", "purchases.manage", "purchases.receive", "supplier_ledger.view",
            "bundles.view", "bundles.manage", "bundles.split", "qr.print",
            "inventory.view", "inventory.adjust",
            "invoices.view", "invoices.create", "invoices.confirm", "invoices.dispatch", "invoices.cancel",
            "invoices.edit", "orders.view", "orders.manage",
            "payments.view", "payments.create", "ledger.view", "credit.override",
            "returns.view", "returns.create", "returns.inspect", "returns.approve",
            "expenses.view", "expenses.manage", "cashbook.view", "cashbook.manage",
            "reports.view",
        ],
    },
    {
        "system_key": "billing",
        "name": "Billing Staff",
        "description": "Customer lookup, scanning bundles, invoices, collecting payments and receipts.",
        "permissions": [
            "dashboard.view", "customers.view", "customers.manage", "bundles.view",
            "invoices.view", "invoices.create", "invoices.confirm",
            "payments.view", "payments.create", "ledger.view", "orders.view",
            "returns.view", "returns.create",
        ],
    },
    {
        "system_key": "inventory",
        "name": "Inventory Staff",
        "description": "Purchase receipt, bundles, QR printing, stock movements, return inspection.",
        "permissions": [
            "dashboard.view", "products.view", "suppliers.view",
            "purchases.view", "purchases.receive",
            "bundles.view", "bundles.manage", "bundles.split", "qr.print",
            "inventory.view", "inventory.adjust",
            "returns.view", "returns.inspect",
        ],
    },
    {
        "system_key": "accounts",
        "name": "Accounts Staff",
        "description": "Payments, allocations, ledgers, expenses, cash book and financial reports.",
        "permissions": [
            "dashboard.view", "customers.view", "suppliers.view", "invoices.view", "purchases.view",
            "supplier_ledger.view", "supplier_payments.create", "supplier_payments.reverse",
            "payments.view", "payments.create", "payments.reverse", "ledger.view",
            "returns.view", "expenses.view", "expenses.manage", "cashbook.view", "cashbook.manage",
            "reports.view", "reports.financial",
        ],
    },
]


def sync_permissions():
    """Insert/update the catalogue in the permissions table. Safe to run repeatedly."""
    existing = {p.code: p for p in db.session.execute(db.select(Permission)).scalars()}
    for code, module, description in PERMISSIONS:
        perm = existing.get(code)
        if perm is None:
            db.session.add(Permission(code=code, module=module, description=description))
        else:
            perm.module, perm.description = module, description
    db.session.flush()
    return {p.code: p for p in db.session.execute(db.select(Permission)).scalars()}


def permissions_by_code(codes):
    if not codes:
        return []
    return list(db.session.execute(db.select(Permission).where(Permission.code.in_(codes))).scalars())
