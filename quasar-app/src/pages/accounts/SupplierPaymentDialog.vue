<template>
  <FormDialog :model-value="modelValue" title="Record supplier payment" icon="payments" width="680px"
              subtitle="Reduces what you owe the supplier. Mistakes are corrected by reversing, not editing."
              :saving="saving" submit-label="Record payment"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
      <RemoteSelect v-model="form.supplier_id" class="sm:tw-col-span-2" endpoint="/suppliers" label="Supplier *"
                    :option-caption="s => `${s.code} · owes ${formatINR(s.balance)}`" :initial="supplier"
                    :readonly="!!supplier" :error="!!errors.supplier_id" :error-message="errors.supplier_id"
                    @selected="picked = $event" />
      <div v-if="balance !== null" class="sm:tw-col-span-2 tw-mb-3 tw-flex tw-items-center tw-justify-between tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/15 tw-px-4 tw-py-2.5">
        <span class="tw-text-sm tw-text-amber-800">{{ Number(balance) < 0 ? 'Already paid in advance' : 'Currently owed' }}</span>
        <span class="tw-font-semibold tw-text-amber-900">{{ formatINR(Math.abs(Number(balance))) }}</span>
      </div>
      <q-input v-model="form.amount" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Amount *" autofocus
               :error="!!errors.amount" :error-message="errors.amount" />
      <q-input v-model="form.payment_date" class="si-field" outlined dense type="date" stack-label label="Payment date *"
               :error="!!errors.payment_date" :error-message="errors.payment_date" />
      <q-select v-model="form.payment_method_id" class="si-field" outlined dense label="Paid by *" emit-value map-options
                :options="methodOptions" :error="!!errors.payment_method_id" :error-message="errors.payment_method_id" />
      <q-input v-model="form.reference_no" class="si-field" outlined dense label="Reference (cheque / UTR no.)"
               :error="!!errors.reference_no" :error-message="errors.reference_no" />
      <q-input v-model="form.notes" class="si-field sm:tw-col-span-2" outlined dense label="Notes"
               :error="!!errors.notes" :error-message="errors.notes" />

      <!-- Which bills this payment settles -->
      <div v-if="form.supplier_id" class="sm:tw-col-span-2 tw-mt-1">
        <div class="tw-flex tw-flex-wrap tw-items-center tw-gap-3 tw-mb-2">
          <div class="si-eyebrow">Settles bills</div>
          <q-btn-toggle v-model="mode" dense no-caps unelevated rounded toggle-color="primary" color="grey-2" text-color="grey-8"
                        class="tw-ml-auto" :options="[{ label: 'Oldest first', value: 'auto' }, { label: 'Choose bills', value: 'choose' }]" />
        </div>
        <div v-if="billsLoading" class="tw-py-3"><q-linear-progress indeterminate color="primary" /></div>
        <div v-else-if="!bills.length" class="tw-text-sm si-muted tw-rounded-xl tw-bg-slate-50 tw-p-3">
          No open bills. The whole amount is kept as an advance and used by this supplier's next bill.
        </div>
        <div v-else class="tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100 tw-max-h-[260px] tw-overflow-y-auto">
          <div v-for="b in bills" :key="b.id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2">
            <q-checkbox v-if="mode === 'choose'" :model-value="!!chosen[b.id]" dense @update:model-value="v => toggleBill(b, v)" />
            <div class="tw-flex-1 tw-min-w-0">
              <div class="tw-text-sm tw-font-medium tw-text-slate-800">
                <span class="tw-font-mono">{{ b.number }}</span>
                <span class="si-muted tw-text-xs"> · {{ formatDate(b.entry_date) }}<span v-if="b.supplier_invoice_no"> · bill {{ b.supplier_invoice_no }}</span></span>
              </div>
              <div class="tw-text-xs si-muted">Owed {{ formatINR(b.outstanding) }} of {{ formatINR(b.amount) }} · {{ b.age_days === 0 ? 'today' : `${b.age_days} day${b.age_days === 1 ? '' : 's'} old` }}</div>
            </div>
            <q-input v-if="mode === 'choose'" v-model="amounts[b.id]" class="si-field tw-w-32" outlined dense inputmode="decimal"
                     prefix="₹" :disable="!chosen[b.id]" :error="!!errors[`bill_${b.id}`]" hide-bottom-space />
            <div v-else class="tw-text-right tw-w-32">
              <div class="tw-font-semibold tw-tabular-nums" :class="preview[b.id] ? 'tw-text-emerald-700' : 'tw-text-slate-300'">
                {{ preview[b.id] ? formatINR(fromPaise(preview[b.id])) : '—' }}
              </div>
              <div v-if="preview[b.id]" class="tw-text-[11px] si-muted">{{ preview[b.id] === toPaise(b.outstanding) ? 'clears it' : 'part' }}</div>
            </div>
          </div>
        </div>
        <div v-if="bills.length" class="tw-flex tw-justify-between tw-text-xs tw-mt-2" :class="overAllocated ? 'tw-text-red-600' : 'si-muted'">
          <span v-if="mode === 'choose'">Chosen {{ formatINR(fromPaise(chosenTotal)) }} of {{ formatINR(form.amount || 0) }}</span>
          <span v-else>Applied to the oldest bills first</span>
          <span v-if="overAllocated">More than the payment</span>
          <span v-else-if="leftover > 0">{{ formatINR(fromPaise(leftover)) }} {{ mode === 'choose' && openAfterChoice ? 'goes to the oldest other bills' : 'kept as an advance' }}</span>
        </div>
      </div>
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { applyApiError, blankToNull } from '@/utils/forms'
import { formatDate, formatINR } from '@/utils/format'
import { fromPaise, toPaise } from '@/utils/money'
import FormDialog from '@/components/FormDialog.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'

function today () {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
}

export default {
  name: 'SupplierPaymentDialog',
  components: { FormDialog, RemoteSelect },
  props: {
    modelValue: { type: Boolean, default: false },
    supplier: { type: Object, default: null } // preset supplier (from the supplier page)
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    // One key per dialog opening: a double click or a retry after a timeout records the payment once.
    return { form: {}, errors: {}, saving: false, picked: null, idemKey: null,
      bills: [], billsLoading: false, mode: 'auto', chosen: {}, amounts: {} }
  },
  computed: {
    ...mapStores(useLookupsStore),
    methodOptions () { return this.lookupsStore.activePaymentMethods.map(m => ({ label: m.name, value: m.id })) },
    amountPaise () { const p = toPaise(this.form.amount); return Number.isFinite(p) && p > 0 ? p : 0 },
    // Same rule as the server: oldest bill first until the money runs out.
    preview () {
      let left = this.amountPaise
      const out = {}
      for (const b of this.bills) {
        const take = Math.min(left, toPaise(b.outstanding))
        if (take > 0) out[b.id] = take
        left -= take
      }
      return out
    },
    chosenTotal () {
      return this.bills.reduce((sum, b) => sum + (this.chosen[b.id] ? (toPaise(this.amounts[b.id]) || 0) : 0), 0)
    },
    overAllocated () { return this.mode === 'choose' && this.chosenTotal > this.amountPaise },
    openAfterChoice () { return this.bills.some(b => !this.chosen[b.id]) },
    leftover () {
      if (this.mode === 'choose') return this.amountPaise - this.chosenTotal
      const owed = this.bills.reduce((sum, b) => sum + toPaise(b.outstanding), 0)
      return Math.max(0, this.amountPaise - owed)
    },
    balance () {
      const s = this.picked || this.supplier
      return s && s.balance !== undefined ? s.balance : null
    }
  },
  watch: {
    'form.supplier_id' (id) { this.loadBills(id) }
  },
  methods: {
    formatINR,
    formatDate,
    fromPaise,
    toPaise,
    async loadBills (id) {
      this.bills = []
      this.chosen = {}
      this.amounts = {}
      if (!id) return
      this.billsLoading = true
      try {
        const { data } = await api.get(`/suppliers/${id}/bills`, { params: { status: 'open', sort: 'entry_date', order: 'asc', page_size: 100 } })
        this.bills = data.items
      } catch (err) {
        if (err.status !== 403) notifyError(err)
      } finally {
        this.billsLoading = false
      }
    },
    toggleBill (bill, on) {
      this.chosen[bill.id] = on
      if (!on) { this.amounts[bill.id] = ''; return }
      // Fill with what's owed, or what's left of the payment if that is less.
      const room = Math.max(0, this.amountPaise - this.chosenTotal)
      const fill = Math.min(toPaise(bill.outstanding), room || toPaise(bill.outstanding))
      this.amounts[bill.id] = fromPaise(fill)
    },
    async reset () {
      this.errors = {}
      this.picked = null
      this.idemKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      this.mode = 'auto'
      this.form = { supplier_id: this.supplier ? this.supplier.id : null, amount: '', payment_date: today(),
                    payment_method_id: null, reference_no: '', notes: '' }
      this.loadBills(this.form.supplier_id)
      try {
        await this.lookupsStore.fetchPaymentMethods(true)
        if (this.methodOptions.length) this.form.payment_method_id = this.methodOptions[0].value
      } catch (err) { notifyError(err) }
    },
    async save () {
      this.errors = {}
      const body = blankToNull(this.form)
      if (this.mode === 'choose') {
        if (this.overAllocated) { this.errors.amount = 'The chosen bills add up to more than this amount'; return }
        body.allocations = this.bills.filter(b => this.chosen[b.id] && toPaise(this.amounts[b.id]) > 0)
          .map(b => ({ bill_id: b.id, amount: this.amounts[b.id] }))
      }
      this.saving = true
      try {
        const { data } = await api.post('/supplier-payments', body, withIdempotency({}, this.idemKey))
        const settled = data.data.allocations.map(a => a.reference_no).join(', ')
        this.$q.notify({ type: 'positive', message: `Payment ${data.data.number} recorded: ${formatINR(data.data.amount)}` +
          (settled ? ` · settles ${settled}` : '') + (Number(data.data.unallocated) ? ` · ${formatINR(data.data.unallocated)} advance` : '') })
        this.$emit('saved', data.data)
        this.$emit('update:modelValue', false)
      } catch (err) {
        applyApiError(this, err, notifyError)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
