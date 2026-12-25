import { defineStore, acceptHMRUpdate } from 'pinia'
import { api } from '@/boot/axios'

/** Active business profile and configuration. */
export const useBusinessStore = defineStore('business', {
  state: () => ({
    settings: null,
    loading: false
  }),

  getters: {
    timezone: state => state.settings?.timezone || 'Asia/Kolkata',
    currency: state => state.settings?.currency || 'INR'
  },

  actions: {
    async fetchSettings () {
      this.loading = true
      try {
        const { data } = await api.get('/business/settings')
        this.settings = data.data
        return this.settings
      } finally {
        this.loading = false
      }
    },

    async saveSettings (payload) {
      const { data } = await api.put('/business/settings', payload)
      this.settings = data.data
      return this.settings
    }
  }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useBusinessStore, import.meta.hot))
}
