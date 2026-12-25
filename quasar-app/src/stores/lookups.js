import { defineStore, acceptHMRUpdate } from 'pinia'
import { api } from '@/boot/axios'

/** Small reference lists used by forms, fetched once per session. */
export const useLookupsStore = defineStore('lookups', {
  state: () => ({
    states: [],
    paymentMethods: [],
    loaded: { states: false, paymentMethods: false }
  }),

  getters: {
    stateOptions: state => state.states.map(s => ({ label: `${s.name} (${s.code})`, value: s.code })),
    activePaymentMethods: state => state.paymentMethods.filter(m => m.is_active)
  },

  actions: {
    async fetchStates () {
      if (this.loaded.states) return this.states
      const { data } = await api.get('/meta/states')
      this.states = data.data
      this.loaded.states = true
      return this.states
    },

    async fetchPaymentMethods (force = false) {
      if (this.loaded.paymentMethods && !force) return this.paymentMethods
      const { data } = await api.get('/payment-methods', { params: { page_size: 100 } })
      this.paymentMethods = data.items
      this.loaded.paymentMethods = true
      return this.paymentMethods
    }
  }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useLookupsStore, import.meta.hot))
}
