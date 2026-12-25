<template>
  <FormDialog :model-value="modelValue" :title="`Split ${bundle?.code || 'bundle'}`" icon="call_split" width="560px"
              subtitle="Move some pieces into a new bundle with its own QR label." submit-label="Split bundle"
              :saving="saving" @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="submit">
    <div v-if="bundle" class="tw-grid tw-gap-4">
      <div class="tw-flex tw-items-center tw-gap-4">
        <q-input v-model.number="pieces" class="si-field tw-w-40" outlined dense type="number" label="Pieces to move *"
                 :min="1" :max="available" autofocus :error="!!errors.pieces" :error-message="errors.pieces" />
        <q-slider v-model="pieces" class="tw-flex-1" :min="1" :max="available" :step="1" label color="primary" />
      </div>

      <div class="tw-grid tw-grid-cols-2 tw-gap-3">
        <div class="tw-rounded-xl tw-border tw-border-slate-200 tw-p-4">
          <div class="tw-text-xs tw-font-semibold tw-uppercase tw-tracking-wide si-muted">{{ bundle.code }} keeps</div>
          <div class="tw-text-2xl tw-font-semibold tw-tabular-nums tw-mt-1">{{ remaining }} <span class="tw-text-sm si-muted">pcs</span></div>
          <div v-if="closes" class="tw-text-xs tw-text-amber-700 tw-mt-1">Becomes <b>Split</b> (closed): no pieces left</div>
          <div v-else class="tw-text-xs si-muted tw-mt-1">Same label, same prices</div>
        </div>
        <div class="tw-rounded-xl tw-border-2 tw-border-brand-200 tw-bg-brand-50/40 tw-p-4">
          <div class="tw-text-xs tw-font-semibold tw-uppercase tw-tracking-wide tw-text-brand-700">New bundle gets</div>
          <div class="tw-text-2xl tw-font-semibold tw-tabular-nums tw-mt-1">{{ validPieces ? pieces : 0 }} <span class="tw-text-sm si-muted">pcs</span></div>
          <div class="tw-text-xs si-muted tw-mt-1">Sell {{ formatINR(childSell) }}<span v-if="hasCost"> · Cost {{ formatINR(childCost) }}</span></div>
        </div>
      </div>
      <div class="tw-text-xs si-muted -tw-mt-1">
        Prices follow the same per-piece rate: {{ formatINR(rate(bundle.selling_price_per_bundle)) }} a piece to sell<span v-if="hasCost">,
        {{ formatINR(rate(bundle.purchase_price_per_bundle)) }} a piece cost</span>. Total stock doesn't change.
      </div>

      <q-input v-model="note" class="si-field" outlined dense label="Note (optional)" maxlength="200"
               hint="e.g. Customer wants 4 pieces, damaged packet" />
      <q-checkbox v-if="canPrint" v-model="printAfter" dense label="Print the new bundle's QR label now" />
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import FormDialog from '@/components/FormDialog.vue'
import { formatINR } from '@/utils/format'
import { fromPaise, roundHalfUp, toPaise } from '@/utils/money'

export default {
  name: 'SplitBundleDialog',
  components: { FormDialog },
  props: {
    modelValue: { type: Boolean, default: false },
    bundle: { type: Object, default: null }
  },
  emits: ['update:modelValue', 'done'],

  data () {
    return { pieces: 1, note: '', printAfter: true, saving: false, errors: {} }
  },

  computed: {
    ...mapStores(useAuthStore),
    canPrint () { return this.authStore.can('qr.print') },
    available () { return this.bundle?.pieces_available || 1 },
    validPieces () { return Number.isInteger(this.pieces) && this.pieces >= 1 && this.pieces <= this.available },
    remaining () { return this.validPieces ? this.available - this.pieces : this.available },
    closes () { return this.validPieces && this.remaining === 0 },
    hasCost () { return this.bundle?.purchase_price_per_bundle !== undefined },
    childSell () { return this.share(this.bundle?.selling_price_per_bundle) },
    childCost () { return this.share(this.bundle?.purchase_price_per_bundle) }
  },

  methods: {
    formatINR,
    // Same rounding as the server: price x pieces / original pieces, half-up to the paisa.
    share (price) {
      if (!this.bundle || price === undefined || !this.validPieces) return '0.00'
      return fromPaise(roundHalfUp(toPaise(price) * this.pieces / this.bundle.pieces_total))
    },
    rate (price) { return fromPaise(roundHalfUp(toPaise(price) / this.bundle.pieces_total)) },
    reset () {
      this.pieces = Math.max(1, Math.floor(this.available / 2))
      this.note = ''
      this.errors = {}
      this.printAfter = true
    },
    async submit () {
      this.errors = {}
      if (!this.validPieces) {
        this.errors.pieces = `Enter 1 to ${this.available}`
        return
      }
      // The key is tied to the bundle's current stock: a double click or a retry is replayed, never split twice.
      const key = `split-${this.bundle.id}-${this.pieces}-${this.bundle.pieces_available}`
      this.saving = true
      try {
        const { data } = await api.post(`/bundles/${this.bundle.id}/split`, { pieces: this.pieces, note: this.note || null },
          withIdempotency({}, key))
        this.$q.notify({ type: 'positive', message: `${data.data.child.code} created with ${data.data.child.pieces_total} pieces` })
        this.$emit('update:modelValue', false)
        this.$emit('done', { ...data.data, print: this.canPrint && this.printAfter })
      } catch (err) {
        if (err.status === 400 && err.details?.pieces) this.errors.pieces = err.details.pieces
        else notifyError(err)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
