import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'

/**
 * Approve / reject / cancel a stock adjustment. Used by the adjustments list, bundle detail and stock count.
 * The page defines onAdjustmentDecided(adjustment) to reload what it shows.
 * The buttons are only hints: the server re-checks every rule (approver, not own request, still pending, stock).
 */
export default {
  computed: {
    ...mapStores(useAuthStore)
  },
  methods: {
    canApprove (a) {
      const me = this.authStore.user
      return a.status === 'pending' && this.authStore.can('inventory.approve') && (a.requested_by_id !== me?.id || me?.is_owner)
    },
    isOwnRequest (a) { return a.requested_by_id === this.authStore.user?.id },
    // Approvers can still cancel others' requests through the API, but Reject does that job on screen
    // and records why, so the button is only offered on your own requests.
    canCancel (a) {
      return a.status === 'pending' && this.isOwnRequest(a) && !this.canApprove(a)
    },
    async decide (a, verb, body = {}) {
      try {
        const { data } = await api.post(`/inventory/adjustments/${a.id}/${verb}`, body, withIdempotency())
        const done = data.data
        const msg = { approve: `${done.number} approved: stock updated`, reject: `${done.number} rejected`, cancel: `${done.number} cancelled` }[verb]
        this.$q.notify({ type: verb === 'approve' ? 'positive' : 'info', message: msg })
        if (this.onAdjustmentDecided) this.onAdjustmentDecided(done)
      } catch (err) {
        notifyError(err)
        if ([409, 422].includes(err.status) && this.onAdjustmentDecided) this.onAdjustmentDecided(a)
      }
    },
    approveAdjustment (a) {
      const value = a.debit_amount_preview ? ` A debit note of ₹${a.debit_amount_preview} will be recorded against the supplier.` : ''
      this.$q.dialog({
        title: `Approve ${a.number}?`,
        message: `${a.action_label}: ${a.pieces} pcs of ${a.bundle.code}.${value}`,
        prompt: { model: '', type: 'text', outlined: true, dense: true, label: 'Note (optional)' },
        cancel: { flat: true, noCaps: true, label: 'Back', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Approve', color: 'positive' }
      }).onOk(note => this.decide(a, 'approve', note && note.trim() ? { note: note.trim() } : {}))
    },
    rejectAdjustment (a) {
      this.$q.dialog({
        title: `Reject ${a.number}?`,
        message: 'Stock stays as it is. Tell the requester why.',
        prompt: { model: '', type: 'text', outlined: true, dense: true, label: 'Reason *', isValid: v => !!v.trim() },
        cancel: { flat: true, noCaps: true, label: 'Back', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Reject', color: 'negative' }
      }).onOk(note => this.decide(a, 'reject', { note: note.trim() }))
    },
    cancelAdjustment (a) {
      this.$q.dialog({
        title: `Cancel ${a.number}?`,
        message: 'The request is withdrawn. Stock stays as it is.',
        cancel: { flat: true, noCaps: true, label: 'Back', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Cancel request', color: 'primary' }
      }).onOk(() => this.decide(a, 'cancel'))
    }
  }
}
