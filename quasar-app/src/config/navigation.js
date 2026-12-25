/**
 * Sidebar navigation. Items are shown only when the user has the permission.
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
    label: 'Administration',
    items: [
      { label: 'Users', icon: 'group', to: { name: 'users' }, permission: 'users.view' },
      { label: 'Roles & permissions', icon: 'admin_panel_settings', to: { name: 'roles' }, permission: 'roles.view' },
      { label: 'Business settings', icon: 'storefront', to: { name: 'business-settings' }, permission: 'business.settings.view' }
    ]
  }
]

/** Modules coming in later phases (shown on the dashboard roadmap). */
export const UPCOMING_MODULES = [
  { phase: 2, label: 'Products, suppliers & purchases', icon: 'local_shipping' },
  { phase: 3, label: 'Bundles & QR labels', icon: 'qr_code_2' },
  { phase: 4, label: 'Inventory & stock movements', icon: 'inventory_2' },
  { phase: 5, label: 'Billing (POS) & orders', icon: 'point_of_sale' },
  { phase: 6, label: 'Payments, ledger & returns', icon: 'account_balance_wallet' },
  { phase: 7, label: 'Reports & backups', icon: 'insights' }
]
