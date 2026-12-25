/**
 * meta.public      reachable without signing in
 * meta.permission  permission code(s) required (any of); checked again by the API
 * meta.title       page title / breadcrumb
 * meta.section     breadcrumb group
 */
const routes = [
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    children: [
      {
        path: '',
        name: 'dashboard',
        component: () => import('@/pages/DashboardPage.vue'),
        meta: { title: 'Dashboard', permission: 'dashboard.view' }
      },
      // --- Purchasing ---------------------------------------------------------------
      {
        path: 'purchases',
        name: 'purchases',
        component: () => import('@/pages/purchases/PurchasesPage.vue'),
        meta: { title: 'Purchases', section: 'Purchasing', permission: 'purchases.view' }
      },
      {
        path: 'purchases/new',
        name: 'purchase-new',
        component: () => import('@/pages/purchases/PurchaseEditorPage.vue'),
        meta: { title: 'New purchase', section: 'Purchasing', permission: 'purchases.manage' }
      },
      {
        path: 'purchases/:id(\\d+)',
        name: 'purchase-detail',
        component: () => import('@/pages/purchases/PurchaseEditorPage.vue'),
        meta: { title: 'Purchase', section: 'Purchasing', permission: 'purchases.view' }
      },
      {
        path: 'suppliers',
        name: 'suppliers',
        component: () => import('@/pages/partners/SuppliersPage.vue'),
        meta: { title: 'Suppliers', section: 'Purchasing', permission: ['suppliers.view', 'supplier_ledger.view'] }
      },
      {
        path: 'suppliers/:id(\\d+)',
        name: 'supplier-detail',
        component: () => import('@/pages/partners/SupplierDetailPage.vue'),
        meta: { title: 'Supplier', section: 'Purchasing', permission: ['suppliers.view', 'supplier_ledger.view'] }
      },
      {
        path: 'agents',
        name: 'agents',
        component: () => import('@/pages/partners/AgentsPage.vue'),
        meta: { title: 'Agents', section: 'Purchasing', permission: ['suppliers.view', 'supplier_ledger.view'] }
      },
      {
        path: 'agents/:id(\\d+)',
        name: 'agent-detail',
        component: () => import('@/pages/partners/AgentDetailPage.vue'),
        meta: { title: 'Agent', section: 'Purchasing', permission: ['suppliers.view', 'supplier_ledger.view'] }
      },
      {
        path: 'supplier-bills',
        name: 'supplier-bills',
        component: () => import('@/pages/accounts/SupplierBillsPage.vue'),
        meta: { title: 'Supplier bills', section: 'Purchasing', permission: 'supplier_ledger.view' }
      },
      {
        path: 'supplier-payments',
        name: 'supplier-payments',
        component: () => import('@/pages/accounts/SupplierPaymentsPage.vue'),
        meta: { title: 'Supplier payments', section: 'Purchasing', permission: 'supplier_ledger.view' }
      },
      // --- Stock --------------------------------------------------------------------
      {
        path: 'products',
        name: 'products',
        component: () => import('@/pages/catalog/ProductsPage.vue'),
        meta: { title: 'Products', section: 'Stock', permission: 'products.view' }
      },
      {
        path: 'categories',
        name: 'categories',
        component: () => import('@/pages/catalog/CategoriesPage.vue'),
        meta: { title: 'Categories', section: 'Stock', permission: 'products.view' }
      },
      {
        path: 'bundles',
        name: 'bundles',
        component: () => import('@/pages/inventory/BundlesPage.vue'),
        meta: { title: 'Bundles', section: 'Stock', permission: 'bundles.view' }
      },
      {
        path: 'bundles/:id(\\d+)',
        name: 'bundle-detail',
        component: () => import('@/pages/inventory/BundleDetailPage.vue'),
        meta: { title: 'Bundle', section: 'Stock', permission: 'bundles.view' }
      },
      {
        path: 'designs',
        name: 'designs',
        component: () => import('@/pages/inventory/DesignsPage.vue'),
        meta: { title: 'Design QRs', section: 'Stock', permission: 'bundles.view' }
      },
      {
        path: 'scan',
        name: 'scan',
        component: () => import('@/pages/inventory/ScanPage.vue'),
        meta: { title: 'Scan bundle', section: 'Stock', permission: 'bundles.view' }
      },
      // --- Inventory ----------------------------------------------------------------
      {
        path: 'stock',
        name: 'stock',
        component: () => import('@/pages/inventory/StockSummaryPage.vue'),
        meta: { title: 'Stock summary', section: 'Inventory', permission: 'inventory.view' }
      },
      {
        path: 'stock/adjustments',
        name: 'stock-adjustments',
        component: () => import('@/pages/inventory/AdjustmentsPage.vue'),
        meta: { title: 'Stock adjustments', section: 'Inventory', permission: 'inventory.view' }
      },
      {
        path: 'stock/counts',
        name: 'stock-counts',
        component: () => import('@/pages/inventory/StockCountsPage.vue'),
        meta: { title: 'Stock counts', section: 'Inventory', permission: 'inventory.view' }
      },
      {
        path: 'stock/counts/:id(\\d+)',
        name: 'stock-count-detail',
        component: () => import('@/pages/inventory/StockCountDetailPage.vue'),
        meta: { title: 'Stock count', section: 'Inventory', permission: 'inventory.view' }
      },
      {
        path: 'stock/movements',
        name: 'stock-movements',
        component: () => import('@/pages/inventory/StockMovementsPage.vue'),
        meta: { title: 'Stock movements', section: 'Inventory', permission: 'inventory.view' }
      },
      {
        path: 'stock/reservations',
        name: 'stock-reservations',
        component: () => import('@/pages/inventory/ReservationsPage.vue'),
        meta: { title: 'Reservations', section: 'Inventory', permission: 'inventory.view' }
      },
      // --- Sales --------------------------------------------------------------------
      {
        path: 'customers',
        name: 'customers',
        component: () => import('@/pages/partners/CustomersPage.vue'),
        meta: { title: 'Customers', section: 'Sales', permission: 'customers.view' }
      },
      {
        path: 'customers/:id(\\d+)',
        name: 'customer-detail',
        component: () => import('@/pages/partners/CustomerDetailPage.vue'),
        meta: { title: 'Customer', section: 'Sales', permission: 'customers.view' }
      },
      {
        path: 'bills/new',
        name: 'bill-new',
        component: () => import('@/pages/sales/BillEditorPage.vue'),
        meta: { title: 'New bill', section: 'Sales', permission: 'invoices.create' }
      },
      {
        path: 'bills/:id(\\d+)/edit',
        name: 'bill-edit',
        component: () => import('@/pages/sales/BillEditorPage.vue'),
        meta: { title: 'Draft bill', section: 'Sales', permission: 'invoices.create' }
      },
      {
        path: 'bills',
        name: 'invoices',
        component: () => import('@/pages/sales/InvoicesPage.vue'),
        meta: { title: 'Bills', section: 'Sales', permission: 'invoices.view' }
      },
      {
        path: 'bills/:id(\\d+)',
        name: 'invoice-detail',
        component: () => import('@/pages/sales/InvoiceDetailPage.vue'),
        meta: { title: 'Bill', section: 'Sales', permission: ['invoices.view', 'orders.view'] }
      },
      {
        path: 'orders',
        name: 'orders',
        component: () => import('@/pages/sales/OrdersPage.vue'),
        meta: { title: 'Orders & delivery', section: 'Sales', permission: 'orders.view' }
      },
      // --- Money ----------------------------------------------------------------------
      {
        path: 'receivables',
        name: 'receivables',
        component: () => import('@/pages/receivables/OutstandingPage.vue'),
        meta: { title: 'Outstanding', section: 'Money', permission: 'ledger.view' }
      },
      {
        path: 'receipts',
        name: 'receipts',
        component: () => import('@/pages/receivables/ReceiptsPage.vue'),
        meta: { title: 'Receipts & refunds', section: 'Money', permission: 'payments.view' }
      },
      {
        path: 'returns',
        name: 'goods-returns',
        component: () => import('@/pages/returns/ReturnsPage.vue'),
        meta: { title: 'Goods returns', section: 'Sales', permission: 'returns.view' }
      },
      {
        path: 'returns/:id(\\d+)',
        name: 'goods-return-detail',
        component: () => import('@/pages/returns/ReturnDetailPage.vue'),
        meta: { title: 'Goods return', section: 'Sales', permission: 'returns.view' }
      },
      {
        path: 'expenses',
        name: 'expenses',
        component: () => import('@/pages/cash/ExpensesPage.vue'),
        meta: { title: 'Expenses & income', section: 'Money', permission: 'expenses.view' }
      },
      {
        path: 'cash-book',
        name: 'cash-book',
        component: () => import('@/pages/cash/CashBookPage.vue'),
        meta: { title: 'Cash book', section: 'Money', permission: 'cashbook.view' }
      },
      // --- Administration -----------------------------------------------------------
      {
        path: 'settings/payment-methods',
        name: 'payment-methods',
        component: () => import('@/pages/settings/PaymentMethodsPage.vue'),
        meta: { title: 'Payment methods', section: 'Administration', permission: 'business.settings.view' }
      },
      {
        path: 'users',
        name: 'users',
        component: () => import('@/pages/users/UsersPage.vue'),
        meta: { title: 'Users', section: 'Administration', permission: 'users.view' }
      },
      {
        path: 'roles',
        name: 'roles',
        component: () => import('@/pages/roles/RolesPage.vue'),
        meta: { title: 'Roles & permissions', section: 'Administration', permission: 'roles.view' }
      },
      {
        path: 'settings/business',
        name: 'business-settings',
        component: () => import('@/pages/settings/BusinessSettingsPage.vue'),
        meta: { title: 'Business settings', section: 'Administration', permission: 'business.settings.view' }
      },
      {
        path: 'forbidden',
        name: 'forbidden',
        component: () => import('@/pages/ForbiddenPage.vue'),
        meta: { title: 'No access' }
      }
    ]
  },
  // Full-screen pages without the app shell (printing)
  {
    path: '/print/labels',
    name: 'print-labels',
    component: () => import('@/pages/inventory/LabelPrintPage.vue'),
    meta: { title: 'Print QR labels', permission: 'qr.print' }
  },
  {
    path: '/print/supplier-statement/:id(\\d+)',
    name: 'print-supplier-statement',
    component: () => import('@/pages/accounts/SupplierStatementPage.vue'),
    meta: { title: 'Supplier statement', permission: 'supplier_ledger.view' }
  },
  {
    path: '/print/agent-statement/:id(\\d+)',
    name: 'print-agent-statement',
    component: () => import('@/pages/accounts/SupplierStatementPage.vue'),
    meta: { title: 'Agent statement', permission: 'supplier_ledger.view', party: 'agent' }
  },
  {
    path: '/print/bill/:id(\\d+)',
    name: 'print-invoice',
    component: () => import('@/pages/sales/InvoicePrintPage.vue'),
    meta: { title: 'Print bill', permission: ['invoices.view', 'orders.view'] }
  },
  {
    path: '/print/customer-statement/:id(\\d+)',
    name: 'print-customer-statement',
    component: () => import('@/pages/receivables/CustomerStatementPage.vue'),
    meta: { title: 'Customer statement', permission: 'ledger.view' }
  },
  {
    path: '/print/receipt/:id(\\d+)',
    name: 'print-receipt',
    component: () => import('@/pages/receivables/ReceiptPrintPage.vue'),
    meta: { title: 'Receipt', permission: 'payments.view' }
  },
  {
    path: '/print/credit-note/:id(\\d+)',
    name: 'print-credit-note',
    component: () => import('@/pages/returns/CreditNotePrintPage.vue'),
    meta: { title: 'Credit note', permission: 'returns.view' }
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/Login.vue'),
    meta: { public: true, title: 'Sign in' }
  },
  {
    path: '/:catchAll(.*)*',
    component: () => import('@/pages/ErrorNotFound.vue'),
    meta: { public: true, title: 'Not found' }
  }
]

export default routes
