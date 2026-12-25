import { defineStore, acceptHMRUpdate } from 'pinia'

const MINI_KEY = 'si.ui.drawerMini'

/** UI-only state: drawer and safe display preferences. No business data. */
export const useUiStore = defineStore('ui', {
  state: () => ({
    // Closed on phones/tablets (Quasar shows it as an overlay below 1024 px); open on desktop.
    drawerOpen: typeof window === 'undefined' || window.innerWidth >= 1024,
    drawerMini: localStorage.getItem(MINI_KEY) === '1'
  }),

  actions: {
    toggleDrawer () {
      this.drawerOpen = !this.drawerOpen
    },
    toggleMini () {
      this.drawerMini = !this.drawerMini
      localStorage.setItem(MINI_KEY, this.drawerMini ? '1' : '0')
    }
  }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useUiStore, import.meta.hot))
}
