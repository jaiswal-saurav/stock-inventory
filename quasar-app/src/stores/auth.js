import { defineStore, acceptHMRUpdate } from 'pinia'
import { api } from '@/boot/axios'

/**
 * Signed-in user, their business and permissions.
 * The server is authoritative: permissions here only decide what the UI shows;
 * every API endpoint checks them again.
 */
export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    loaded: false
  }),

  getters: {
    isAuthenticated: state => !!state.user,
    permissions: state => new Set(state.user?.permissions || []),
    business: state => state.user?.business || null,
    displayName: state => state.user?.full_name || state.user?.email || '',
    initials: state => {
      const name = state.user?.full_name || state.user?.email || ''
      return name.split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join('')
    }
  },

  actions: {
    /** True if the user has ANY of the given permission codes. */
    can (...codes) {
      const perms = this.permissions
      return codes.flat().some(code => perms.has(code))
    },

    async fetchMe () {
      try {
        const { data } = await api.get('/auth/me')
        this.user = data.data
      } catch (err) {
        if (err.status !== 401) throw err
        this.user = null
      } finally {
        this.loaded = true
      }
      return this.user
    },

    async login ({ email, password, rememberMe }) {
      const { data } = await api.post('/auth/login', { email, password, remember_me: rememberMe })
      this.user = data.data
      this.loaded = true
      return this.user
    },

    async logout () {
      try {
        await api.post('/auth/logout')
      } finally {
        this.clear()
      }
    },

    clear () {
      this.user = null
      this.loaded = true
    }
  }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useAuthStore, import.meta.hot))
}
