<template>
  <FormDialog :model-value="modelValue" title="Adjust stock" icon="tune" width="640px"
              :subtitle="bundle ? `${bundle.code} · ${bundle.product.name}` : 'Mark damaged, quarantine, write off or return pieces'"
              :submit-label="submitLabel" :saving="saving" @update:model-value="$emit('update:modelValue', $event)"
              @open="reset" @submit="submit">
    <div class="tw-grid tw-gap-4">
      <!-- 1. Bundle -->
      <div v-if="!bundle">
        <q-input ref="lookup" v-model="lookup" class="si-field" outlined dense autofocus :loading="finding"
                 label="Scan the QR label or type the bundle code *" :error="!!errors.bundle" :error-message="errors.bundle"
                 @keydown.enter.prevent="findBundle">
          <template #prepend><q-icon name="qr_code_scanner" class="tw-text-slate-400" /></template>
          <template #append><q-btn flat dense no-caps color="primary" label="Find" @click="findBundle" /></template>
        </q-input>
      </div>
      <div v-else class="tw-rounded-xl tw-border tw-border-slate-200 tw-p-4">
        <div class="tw-flex tw-items-center tw-gap-3">
          <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-slate-900 tw-text-white tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
            <q-icon name="qr_code_2" size="20px" />
          </div>
          <div class="tw-flex-1 tw-min-w-0">
            <div class="tw-font-mono tw-font-semibold tw-text-slate-900">{{ bundle.code }}</div>
            <div class="tw-text-xs si-muted tw-truncate">{{ bundle.product.name }} · {{ bundle.product.sku }}</div>
          </div>
          <q-btn v-if="!fixedBundle" flat dense no-caps class="si-btn" icon="swap_horiz" label="Change" @click="clearBundle" />
        </div>
        <div class="tw-flex tw-flex-wrap tw-gap-2 tw-mt-3">
          <span v-for="b in shownBuckets" :key="b" class="si-chip">
            {{ bucketLabel(b) }} <b class="tw-tabular-nums">{{ bundle[`pieces_${b}`] }}</b>
          </span>
        </div>
      </div>

      <template v-if="bundle">
        <!-- 2. Action -->
        <div>
          <div class="si-eyebrow tw-mb-2">What happened?</div>
          <div class="tw-grid sm:tw-grid-cols-2 tw-gap-2">
            <button v-for="(a, key) in ADJUSTMENT_ACTIONS" :key="key" type="button" :disabled="!possible(key)"
                    :class="['si-choice', action === key && 'si-choice-on']" @click="pick(key)">
              <q-icon :name="a.icon" size="20px" />
              <span class="tw-text-sm tw-font-medium">{{ a.label }}</span>
            </button>
          </div>
          <div v-if="errors.action" class="tw-text-xs tw-text-red-600 tw-mt-1">{{ errors.action }}</div>
          <div v-if="action" class="tw-text-xs si-muted tw-mt-2">{{ ADJUSTMENT_ACTIONS[action].help }}</div>
        </div>

        <template v-if="action">
          <!-- 3. From / pieces -->
          <div class="tw-grid sm:tw-grid-cols-2 tw-gap-3">
            <q-select v-if="sources.length > 1" v-model="fromBucket" class="si-field" outlined dense emit-value map-options
                      label="Take pieces from" :options="sourceOptions" :error="!!errors.from_bucket" :error-message="errors.from_bucket" />
            <q-input v-model.number="pieces" class="si-field" outlined dense type="number" :min="1" :max="maxPieces || undefined"
                     label="Pieces *" :hint="maxPieces ? `Up to ${maxPieces}` : 'Pieces found'"
                     :error="!!errors.pieces" :error-message="errors.pieces" />
          </div>

          <div class="tw-flex tw-items-center tw-gap-3 tw-rounded-xl tw-bg-slate-50 tw-p-3 tw-text-sm">
            <StatusBadge v-bind="fromBadge" />
            <q-icon name="arrow_forward" class="tw-text-slate-400" />
            <StatusBadge v-bind="toBadge" />
            <span class="tw-ml-auto tw-font-semibold tw-tabular-nums">{{ validPieces ? pieces : 0 }} pcs</span>
          </div>

          <div v-if="action === 'return_to_supplier' && debit" class="tw-rounded-xl tw-border-2 tw-border-brand-200 tw-bg-brand-50/40 tw-p-4">
            <div class="tw-text-xs tw-font-semibold tw-uppercase tw-tracking-wide tw-text-brand-700">Debit note to the supplier</div>
            <div class="tw-text-2xl tw-font-semibold tw-tabular-nums tw-mt-1">{{ formatINR(debit.total) }}</div>
            <div class="tw-text-xs si-muted tw-mt-1">
              Cost {{ formatINR(debit.taxable) }} + GST {{ bundle.purchase_gst_rate }}% {{ formatINR(debit.tax) }}.
              Recorded in the supplier ledger when the return is applied, reducing what you owe.
            </div>
          </div>

          <q-input v-model="reason" class="si-field" outlined dense autogrow label="Reason *" maxlength="255"
                   :error="!!errors.reason" :error-message="errors.reason"
                   hint="e.g. Stain on pallu, packet missing after count, colour mismatch" />

          <div class="tw-flex tw-items-start tw-gap-2 tw-text-xs si-muted">
            <q-icon name="verified_user" size="16px" class="tw-text-slate-400" />
            <span>Stock changes only after an approver accepts this request. The owner's own adjustments apply at once.</span>
          </div>
        </template>
      </template>
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import FormDialog from '@/components/FormDialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { formatINR } from '@/utils/format'
import { fromPaise, roundHalfUp, toPaise } from '@/utils/money'
import { ADJUSTMENT_ACTIONS, BUCKETS, badge } from './bundleStatus'

const SET_ASIDE = ['available', 'reserved', 'damaged', 'quarantined']

export default {
  name: 'AdjustStockDialog',
  components: { FormDialog, StatusBadge },
  props: {
    modelValue: { type: Boolean, default: false },
    // A bundle detail (from GET /bundles/{id}); without it the user scans or types a code.
    initialBundle: { type: Object, default: null },
    initialAction: { type: String, default: null }
  },
  emits: ['update:modelValue', 'done'],

  data () {
    return {
      ADJUSTMENT_ACTIONS,
      bundle: null,
      lookup: '',
      finding: false,
      action: null,
      fromBucket: null,
      pieces: 1,
      reason: '',
      errors: {},
      saving: false,
      key: null
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    fixedBundle () { return !!this.initialBundle },
    shownBuckets () { return SET_ASIDE.filter(b => b !== 'reserved' || this.bundle.pieces_reserved) },
    sources () { return this.action ? ADJUSTMENT_ACTIONS[this.action].from : [] },
    sourceOptions () {
      return this.sources.map(b => ({ value: b, label: `${this.bucketLabel(b)} (${this.bundle[`pieces_${b}`]})`, disable: !this.bundle[`pieces_${b}`] }))
    },
    maxPieces () { return this.fromBucket ? this.bundle[`pieces_${this.fromBucket}`] : null },
    validPieces () {
      return Number.isInteger(this.pieces) && this.pieces >= 1 && (this.maxPieces === null || this.pieces <= this.maxPieces)
    },
    fromBadge () { return this.fromBucket ? badge(BUCKETS, this.fromBucket) : { label: 'Found', tone: 'brand' } },
    toBadge () { return badge(BUCKETS, ADJUSTMENT_ACTIONS[this.action].to) },
    // Same rounding as the server: cost share half-up to the paisa, then GST at the purchase line's rate.
    debit () {
      const b = this.bundle
      if (!b || b.purchase_price_per_bundle === undefined || b.purchase_gst_rate === undefined || !this.validPieces) return null
      const taxable = roundHalfUp(toPaise(b.purchase_price_per_bundle) * this.pieces / b.pieces_total)
      const tax = roundHalfUp(taxable * Math.round(Number(b.purchase_gst_rate || 0) * 100) / 10000)
      return { taxable: fromPaise(taxable), tax: fromPaise(tax), total: fromPaise(taxable + tax) }
    },
    submitLabel () { return this.authStore.can('inventory.approve') ? 'Submit adjustment' : 'Send for approval' }
  },

  methods: {
    formatINR,
    bucketLabel (b) { return BUCKETS[b][0] },
    possible (key) {
      const from = ADJUSTMENT_ACTIONS[key].from
      if (key === 'return_to_supplier' && !this.bundle.supplier_id) return false
      return !from.length || from.some(b => this.bundle[`pieces_${b}`] > 0)
    },
    reset () {
      this.key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      this.bundle = this.initialBundle
      this.lookup = ''
      this.reason = ''
      this.errors = {}
      this.action = null
      this.fromBucket = null
      this.pieces = 1
      if (this.bundle && this.initialAction && this.possible(this.initialAction)) this.pick(this.initialAction)
    },
    clearBundle () {
      this.bundle = null
      this.action = null
      this.$nextTick(() => this.$refs.lookup?.focus())
    },
    pick (key) {
      this.action = key
      const from = ADJUSTMENT_ACTIONS[key].from
      this.fromBucket = from.find(b => this.bundle[`pieces_${b}`] > 0) || null
      this.errors = {}
      if (this.maxPieces !== null && this.pieces > this.maxPieces) this.pieces = this.maxPieces
    },
    async findBundle () {
      const text = (this.lookup || '').trim()
      this.errors = {}
      if (!text) { this.errors.bundle = 'Scan a label or type a code'; return }
      this.finding = true
      try {
        let id = null
        if (text.length >= 32) {
          id = (await api.get(`/scan/${encodeURIComponent(text)}`)).data.data.id
        } else {
          const { data } = await api.get('/bundles', { params: { q: text, page_size: 5 } })
          const match = data.items.find(b => b.code.toLowerCase() === text.toLowerCase()) || (data.items.length === 1 && data.items[0])
          id = match && match.id
        }
        if (!id) { this.errors.bundle = `No bundle "${text}"`; return }
        this.bundle = (await api.get(`/bundles/${id}`)).data.data
      } catch (err) {
        if (err.status === 404 || err.status === 410) this.errors.bundle = err.message
        else notifyError(err)
      } finally {
        this.finding = false
      }
    },
    async submit () {
      this.errors = {}
      if (!this.bundle) { this.errors.bundle = 'Choose a bundle first'; return }
      if (!this.action) { this.errors.action = 'Choose what happened'; return }
      if (!this.validPieces) { this.errors.pieces = this.maxPieces ? `Enter 1 to ${this.maxPieces}` : 'Enter at least 1'; return }
      if (!this.reason.trim()) { this.errors.reason = 'Say why'; return }
      this.saving = true
      try {
        const body = { bundle_id: this.bundle.id, action: this.action, pieces: this.pieces, reason: this.reason.trim() }
        if (this.fromBucket) body.from_bucket = this.fromBucket
        const { data } = await api.post('/inventory/adjustments', body, withIdempotency({}, this.key))
        const adj = data.data
        this.$q.notify(adj.status === 'approved'
          ? { type: 'positive', message: `${adj.number} applied: ${adj.pieces} pcs ${adj.action_label.toLowerCase()}` }
          : { type: 'info', icon: 'hourglass_top', message: `${adj.number} sent for approval. Stock changes once it is approved.` })
        this.$emit('update:modelValue', false)
        this.$emit('done', adj)
      } catch (err) {
        if (err.status === 400 && err.details && Object.keys(err.details).length) this.errors = { ...err.details }
        else notifyError(err)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>

<style scoped>
.si-chip { display: inline-flex; gap: 6px; align-items: center; padding: 3px 10px; border-radius: 999px;
  background: #f1f5f9; color: #475569; font-size: 12px; }
.si-choice { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; text-align: left;
  background: #fff; border: 1px solid #e2e8f0; color: #334155; cursor: pointer; transition: all .15s ease;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .04); }
.si-choice:hover:not(:disabled) { border-color: #a5b8ff; transform: translateY(-1px); box-shadow: 0 6px 14px -6px rgba(37, 71, 234, .25); }
.si-choice:disabled { opacity: .45; cursor: not-allowed; }
.si-choice-on { border-color: #3b65f5; background: #eef4ff; color: #1d35d7; box-shadow: 0 6px 16px -6px rgba(37, 71, 234, .35); }
</style>
