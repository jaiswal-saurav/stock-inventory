import { defineRouter } from '#q-app'
import { createRouter, createMemoryHistory, createWebHistory, createWebHashHistory } from 'vue-router'
import routes from './routes'
import { useAuthStore } from '@/stores/auth'

export default defineRouter(function ({ store }) {
  const createHistory = import.meta.env.QUASAR_SERVER
    ? createMemoryHistory
    : (import.meta.env.QUASAR_VUE_ROUTER_MODE === 'history' ? createWebHistory : createWebHashHistory)

  const Router = createRouter({
    scrollBehavior: () => ({ left: 0, top: 0 }),
    routes,
    // Leave this as is and make changes in quasar.config.js instead!
    history: createHistory(import.meta.env.QUASAR_VUE_ROUTER_BASE)
  })

  Router.beforeEach(async to => {
    const auth = useAuthStore(store)
    if (!auth.loaded) {
      try {
        await auth.fetchMe()
      } catch {
        // Server unreachable: treat as signed out; the login page shows the error on submit.
        auth.clear()
      }
    }

    if (to.meta.public) {
      return to.name === 'login' && auth.isAuthenticated ? { name: 'dashboard' } : true
    }
    if (!auth.isAuthenticated) {
      return { name: 'login', query: to.fullPath !== '/' ? { redirect: to.fullPath } : {} }
    }
    if (to.meta.permission && !auth.can(to.meta.permission)) {
      return { name: 'forbidden' }
    }
    return true
  })

  Router.afterEach(to => {
    document.title = to.meta.title ? `${to.meta.title} · Stock Inventory` : 'Stock Inventory'
  })

  return Router
})
