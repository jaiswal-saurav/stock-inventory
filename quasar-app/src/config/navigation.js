/**
 * Sidebar navigation. Items are shown only when the user has the permission (any of).
 * New modules add their entries here as each phase lands.
 */
export const NAV_GROUPS = [
  {
    label: 'Overview',
    items: [
      { label: 'Dashboard', icon: 'space_dashboard', to: { name: 'dashboard' }, permission: 'dashboard.view' }
    ]
  },
  {
    label: 'Purchasing',
    items: [
      { label: 'Purchases', icon: 'local_shipping', to: { name: 'purchases' }, permission: 'purchases.view' },
      { label: 'Suppliers', icon: 'factory', to: { name: 'suppliers' }, permission: ['suppliers.view', 'supplier_ledger.view'] },
      { label: 'Agents', icon: 'handshake', to: { name: 'agents' }, permission: ['suppliers.view', 'supplier_ledger.view'] },
      { label: 'Supplier bills', icon: 'request_quote', to: { name: 'supplier-bills' }, permission: 'supplier_ledger.view' },
      { label: 'Supplier payments', icon: 'payments', to: { name: 'supplier-payments' }, permission: 'supplier_ledger.view' }
    ]
  },
  {
    label: 'Stock',
    items: [
      { label: 'Products', icon: 'checkroom', to: { name: 'products' }, permission: 'products.view' },
      { label: 'Categories', icon: 'category', to: { name: 'categories' }, permission: 'products.view' },
      { label: 'Scan QR', icon: 'qr_code_scanner', to: { name: 'scan' }, permission: 'bundles.view' },
      { label: 'Design QRs', icon: 'qr_code_2', to: { name: 'designs' }, permission: 'bundles.view' },
      { label: 'Bundles', icon: 'inventory_2', to: { name: 'bundles' }, permission: 'bundles.view' }
    ]
  },
  {
    label: 'Inventory',
    items: [
      { label: 'Stock summary', icon: 'stacked_bar_chart', to: { name: 'stock' }, permission: 'inventory.view' },
      { label: 'Adjustments', icon: 'tune', to: { name: 'stock-adjustments' }, permission: 'inventory.view' },
      { label: 'Stock counts', icon: 'fact_check', to: { name: 'stock-counts' }, permission: 'inventory.view' },
      { label: 'Movements', icon: 'swap_vert', to: { name: 'stock-movements' }, permission: 'inventory.view' },
      { label: 'Reservations', icon: 'bookmark_added', to: { name: 'stock-reservations' }, permission: 'inventory.view' }
    ]
  },
  {
    label: 'Sales',
    items: [
      { label: 'New bill', icon: 'point_of_sale', to: { name: 'bill-new' }, permission: 'invoices.create' },
      { label: 'Bills', icon: 'receipt_long', to: { name: 'invoices' }, permission: 'invoices.view' },
      { label: 'Orders & delivery', icon: 'route', to: { name: 'orders' }, permission: 'orders.view' },
      { label: 'Goods returns', icon: 'assignment_return', to: { name: 'goods-returns' }, permission: 'returns.view' },
      { label: 'Customers', icon: 'storefront', to: { name: 'customers' }, permission: 'customers.view' }
    ]
  },
  {
    label: 'Money',
    items: [
      { label: 'Outstanding', icon: 'account_balance_wallet', to: { name: 'receivables' }, permission: 'ledger.view' },
      { label: 'Receipts & refunds', icon: 'payments', to: { name: 'receipts' }, permission: 'payments.view' },
      { label: 'Expenses & income', icon: 'receipt', to: { name: 'expenses' }, permission: 'expenses.view' },
      { label: 'Cash book', icon: 'point_of_sale', to: { name: 'cash-book' }, permission: 'cashbook.view' }
    ]
  },
  {
    label: 'Administration',
    items: [
      { label: 'Users', icon: 'group', to: { name: 'users' }, permission: 'users.view' },
      { label: 'Roles & permissions', icon: 'admin_panel_settings', to: { name: 'roles' }, permission: 'roles.view' },
      { label: 'Business settings', icon: 'tune', to: { name: 'business-settings' }, permission: 'business.settings.view' },
      { label: 'Payment methods', icon: 'account_balance_wallet', to: { name: 'payment-methods' }, permission: 'business.settings.view' }
    ]
  }
]

/** Modules coming in later phases (shown on the dashboard roadmap). */
export const UPCOMING_MODULES = [
  { phase: 7, label: 'Reports & backups', icon: 'insights' }
]
