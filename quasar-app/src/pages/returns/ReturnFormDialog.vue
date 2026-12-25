<template>
  <FormDialog :model-value="modelValue" :title="goodsReturn ? `Edit ${goodsReturn.number}` : 'Return goods'" icon="assignment_return" width="760px"
              :subtitle="subtitle" :saving="saving" :submit-label="goodsReturn ? 'Save changes' : 'Record return'"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div v-if="loading" class="tw-py-6"><q-linear-progress indeterminate color="primary" /></div>
    <template v-else>
      <div class="tw-grid sm:tw-grid-cols-[1fr_180px] tw-gap-x-4">
        <q-input v-model="form.reason" class="si-field" outlined dense label="Reason *" autofocus
                 hint="e.g. colour mismatch, damaged in transit, customer changed mind"
                 :error="!!errors.reason" :error-message="errors.reason" />
        <q-input v-model="form.return_date" class="si-field" outlined dense type="date" stack-label label="Return date *"
                 :error="!!errors.return_date" :error-message="errors.return_date" />
      </div>

      <div class="tw-flex tw-items-center tw-gap-3 tw-mt-3 tw-mb-2">
        <div class="si-eyebrow">Pieces coming back</div>
        <q-btn flat dense no-caps size="sm" color="primary" label="Return everything" class="tw-ml-auto" @click="all" />
      </div>
      <div v-if="errors.lines" class="tw-text-xs tw-text-red-600 tw-mb-2">{{ errors.lines }}</div>
      <div class="tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100 tw-max-h-[340px] tw-overflow-y-auto">
        <div v-for="l in lines" :key="l.invoice_line_id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2"
             :class="!l.returnable_pieces ? 'tw-opacity-50' : ''">
          <div class="tw-flex-1 tw-min-w-0">
            <div class="tw-text-sm tw-font-medium tw-text-slate-800 tw-truncate">{{ l.product_name }}
              <span v-if="l.design_no" class="si-muted tw-text-xs">· {{ l.design_no }}</span></div>
            <div class="tw-text-xs si-muted">
              <span class="tw-font-mono">{{ l.bundle_code }}</span> · sold {{ l.sold_pieces }} pcs
              <span v-if="l.returned_pieces"> · {{ l.returned_pieces }} already returned</span>
              · {{ formatINR(l.value_per_piece) }}/pc incl. GST
            </div>
          </div>
          <q-input v-model.number="qty[l.invoice_line_id]" class="si-field tw-w-28" outlined dense type="number" min="0"
                   :max="l.returnable_pieces" :disable="!l.returnable_pieces" suffix="pcs" hide-bottom-space
                   :error="!!errors[`lines.${indexOf(l)}.pieces`]" />
          <div class="tw-w-24 tw-text-right tw-text-sm tw-tabular-nums" :class="qty[l.invoice_line_id] ? 'tw-text-slate-800' : 'tw-text-slate-300'">
            {{ qty[l.invoice_line_id] ? formatINR((Number(l.value_per_piece) * qty[l.invoice_line_id]).toFixed(2)) : '—' }}
          </div>
        </div>
      </div>
      <div class="tw-flex tw-justify-between tw-text-sm tw-mt-2">
        <span class="si-muted">{{ totalPieces }} pcs chosen</span>
        <span>About <b>{{ formatINR(estimate.toFixed(2)) }}</b> <span class="si-muted tw-text-xs">(exact value worked out on saving)</span></span>
      </div>
      <q-input v-model="form.notes" class="si-field tw-mt-3" outlined dense label="Notes" :error="!!errors.notes" :error-message="errors.notes" />
      <div class="tw-text-xs si-muted tw-mt-1">
        Stock does not move yet. Inventory staff inspect each item, then the Owner or a Manager approves; that issues the credit note.
      </div>
    </template>
  </FormDialog>
</template>

<script>
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { applyApiError } from '@/utils/forms'
import { formatINR } from '@/utils/format'
import { today } from '@/pages/receivables/receivables'
import FormDialog from '@/components/FormDialog.vue'

export default {
  name: 'ReturnFormDialog',
  components: { FormDialog },
  props: {
    modelValue: { type: Boolean, default: false },
    invoice: { type: Object, default: null }, // { id, number } when creating
    goodsReturn: { type: Object, default: null } // the draft being edited (from the detail page)
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    return { form: {}, errors: {}, saving: false, loading: false, lines: [], qty: {}, idemKey: null, sent: [] }
  },
  computed: {
    subtitle () {
      const number = this.goodsReturn ? this.goodsReturn.invoice.number : this.invoice?.number
      return `From bill ${number || ''}. Choose how many pieces of each item came back.`
    },
    chosen () { return this.lines.filter(l => Number(this.qty[l.invoice_line_id]) > 0) },
    totalPieces () { return this.chosen.reduce((s, l) => s + Number(this.qty[l.invoice_line_id]), 0) },
    estimate () { return this.chosen.reduce((s, l) => s + Number(l.value_per_piece) * Number(this.qty[l.invoice_line_id]), 0) }
  },
  methods: {
    formatINR,
    indexOf (line) { return this.sent.indexOf(line.invoice_line_id) },
    all () { this.lines.forEach(l => { this.qty[l.invoice_line_id] = l.returnable_pieces }) },
    async reset () {
      this.errors = {}
      this.idemKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      this.qty = {}
      this.sent = []
      const gr = this.goodsReturn
      this.form = { reason: gr?.reason || '', return_date: gr?.return_date || today(), notes: gr?.notes || '' }
      if (gr) {
        this.lines = gr.returnable
        gr.lines.forEach(l => { this.qty[l.invoice_line_id] = l.pieces })
        return
      }
      this.loading = true
      this.lines = []
      try {
        this.lines = (await api.get(`/invoices/${this.invoice.id}/returnable`)).data.data.lines
      } catch (err) {
        notifyError(err)
      } finally { this.loading = false }
    },
    async save () {
      this.errors = {}
      if (!this.chosen.length) { this.errors.lines = 'Enter the pieces returned for at least one item.'; return }
      const over = this.chosen.find(l => Number(this.qty[l.invoice_line_id]) > l.returnable_pieces)
      if (over) { this.errors.lines = `Only ${over.returnable_pieces} pcs of ${over.bundle_code} can be returned.`; return }
      this.sent = this.chosen.map(l => l.invoice_line_id)
      const body = { ...this.form, notes: this.form.notes || null,
        lines: this.chosen.map(l => ({ invoice_line_id: l.invoice_line_id, pieces: Number(this.qty[l.invoice_line_id]) })) }
      this.saving = true
      try {
        const { data } = this.goodsReturn
          ? await api.patch(`/goods-returns/${this.goodsReturn.id}`, body, withIdempotency({}, this.idemKey))
          : await api.post('/goods-returns', { ...body, invoice_id: this.invoice.id }, withIdempotency({}, this.idemKey))
        this.$q.notify({ type: 'positive', message: `${data.data.number} saved: ${data.data.pieces} pcs, ${formatINR(data.data.total)}` })
        this.$emit('saved', data.data)
        this.$emit('update:modelValue', false)
      } catch (err) {
        applyApiError(this, err, notifyError)
        if (this.errors && Object.keys(this.errors).some(k => k.startsWith('lines.'))) {
          this.errors.lines = this.errors.lines || 'Some quantities are more than can be returned.'
        }
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
