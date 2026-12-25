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
