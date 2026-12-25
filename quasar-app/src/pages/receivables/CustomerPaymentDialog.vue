<template>
  <FormDialog :model-value="modelValue" title="Receive payment" icon="payments" width="700px"
              subtitle="Money from a customer. It settles the oldest bills first unless you choose; any extra is kept as an advance."
              :saving="saving" submit-label="Save receipt"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
      <RemoteSelect v-model="form.customer_id" class="sm:tw-col-span-2" endpoint="/customers" label="Customer *"
                    :option-caption="c => [c.code, c.city, c.balance !== undefined ? `owes ${formatINR(c.balance)}` : null].filter(Boolean).join(' · ')"
                    :initial="customer" :readonly="!!customer" :error="!!errors.customer_id" :error-message="errors.customer_id"
                    @selected="picked = $event" />
      <div v-if="balance !== null" class="sm:tw-col-span-2 tw-mb-3 tw-flex tw-items-center tw-justify-between tw-rounded-xl tw-px-4 tw-py-2.5"
           :class="Number(balance) > 0 ? 'tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/15' : 'tw-bg-emerald-50 tw-ring-1 tw-ring-emerald-600/15'">
        <span class="tw-text-sm" :class="Number(balance) > 0 ? 'tw-text-amber-800' : 'tw-text-emerald-800'">
          {{ Number(balance) > 0 ? 'Customer owes' : (Number(balance) < 0 ? 'Advance with us' : 'Nothing owed') }}
        </span>
        <span class="tw-font-semibold" :class="Number(balance) > 0 ? 'tw-text-amber-900' : 'tw-text-emerald-900'">{{ formatINR(Math.abs(Number(balance))) }}</span>
      </div>
      <q-input v-model="form.amount" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Amount received *" autofocus
               :error="!!errors.amount" :error-message="errors.amount">
        <template v-if="owedTotal > 0" #append>
          <q-btn flat dense no-caps size="sm" color="primary" label="Full" @click="form.amount = fromPaise(owedTotal)" />
        </template>
      </q-input>
      <q-input v-model="form.payment_date" class="si-field" outlined dense type="date" stack-label label="Date *"
               :error="!!errors.payment_date" :error-message="errors.payment_date" />
      <q-select v-model="form.payment_method_id" class="si-field" outlined dense label="Received by *" emit-value map-options
                :options="methodOptions" :error="!!errors.payment_method_id" :error-message="errors.payment_method_id" />
      <q-input v-model="form.reference_no" class="si-field" outlined dense label="Reference (UPI / cheque / UTR no.)"
               :error="!!errors.reference_no" :error-message="errors.reference_no" />
      <q-input v-model="form.notes" class="si-field sm:tw-col-span-2" outlined dense label="Notes"
               :error="!!errors.notes" :error-message="errors.notes" />

      <div v-if="form.customer_id" class="sm:tw-col-span-2 tw-mt-1">
        <div class="tw-flex tw-flex-wrap tw-items-center tw-gap-3 tw-mb-2">
          <div class="si-eyebrow">Settles bills</div>
          <q-btn-toggle v-model="mode" dense no-caps unelevated rounded toggle-color="primary" color="grey-2" text-color="grey-8"
                        class="tw-ml-auto" :options="[{ label: invoiceId ? 'This bill first' : 'Oldest first', value: 'auto' }, { label: 'Choose bills', value: 'choose' }]" />
        </div>
        <div v-if="billsLoading" class="tw-py-3"><q-linear-progress indeterminate color="primary" /></div>
        <div v-else-if="!bills.length" class="tw-text-sm si-muted tw-rounded-xl tw-bg-slate-50 tw-p-3">
          No unpaid bills. The whole amount is kept as an advance and used by this customer's next bill.
        </div>
        <div v-else class="tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100 tw-max-h-[260px] tw-overflow-y-auto">
          <div v-for="b in orderedBills" :key="b.id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2"
               :class="b.invoice_id && b.invoice_id === invoiceId ? 'tw-bg-brand-50/50' : ''">
            <q-checkbox v-if="mode === 'choose'" :model-value="!!chosen[b.id]" dense @update:model-value="v => toggleBill(b, v)" />
            <div class="tw-flex-1 tw-min-w-0">
              <div class="tw-text-sm tw-font-medium tw-text-slate-800">
                <span class="tw-font-mono">{{ b.number }}</span>
                <span class="si-muted tw-text-xs"> · {{ formatDate(b.entry_date) }}</span>
              </div>
              <div class="tw-text-xs" :class="b.overdue_days ? 'tw-text-red-600' : 'si-muted'">
                Due {{ formatINR(b.outstanding) }} of {{ formatINR(b.amount) }} ·
                {{ b.overdue_days ? `${b.overdue_days} day${b.overdue_days === 1 ? '' : 's'} overdue` : `due ${formatDate(b.due_date)}` }}
              </div>
            </div>
            <q-input v-if="mode === 'choose'" v-model="amounts[b.id]" class="si-field tw-w-32" outlined dense inputmode="decimal"
                     prefix="₹" :disable="!chosen[b.id]" hide-bottom-space />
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
          <span v-else>{{ invoiceId ? 'This bill first, then the oldest bills' : 'Applied to the oldest bills first' }}</span>
          <span v-if="overAllocated">More than the amount received</span>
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
import { today } from './receivables'
import FormDialog from '@/components/FormDialog.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'

export default {
  name: 'CustomerPaymentDialog',
  components: { FormDialog, RemoteSelect },
  props: {
    modelValue: { type: Boolean, default: false },
    customer: { type: Object, default: null }, // preset customer (customer page, bill page)
    invoiceId: { type: Number, default: null }, // pay this bill first (bill page)
    amount: { type: [String, Number], default: null } // suggested amount
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    // One idempotency key per opening: a double click or a retry records the receipt once.
    return { form: {}, errors: {}, saving: false, picked: null, idemKey: null,
      bills: [], billsLoading: false, mode: 'auto', chosen: {}, amounts: {} }
  },
  computed: {
    ...mapStores(useLookupsStore),
    methodOptions () { return this.lookupsStore.activePaymentMethods.map(m => ({ label: m.name, value: m.id })) },
    amountPaise () { const p = toPaise(this.form.amount); return Number.isFinite(p) && p > 0 ? p : 0 },
    orderedBills () {
      if (!this.invoiceId) return this.bills
      const first = this.bills.filter(b => b.invoice_id === this.invoiceId)
      return first.concat(this.bills.filter(b => b.invoice_id !== this.invoiceId))
    },
    owedTotal () { return this.bills.reduce((sum, b) => sum + toPaise(b.outstanding), 0) },
    // Same rule as the server: the named bill, then oldest due first, until the money runs out.
    preview () {
      let left = this.amountPaise
      const out = {}
      for (const b of this.orderedBills) {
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
      return Math.max(0, this.amountPaise - this.owedTotal)
    },
    balance () {
      const c = this.picked || this.customer
      return c && c.balance !== undefined && c.balance !== null ? c.balance : null
    }
  },
  watch: {
    'form.customer_id' (id) { this.loadBills(id) }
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
        const { data } = await api.get(`/customers/${id}/bills`, { params: { status: 'open', sort: 'due_date', order: 'asc', page_size: 100 } })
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
      const room = Math.max(0, this.amountPaise - this.chosenTotal)
      const fill = Math.min(toPaise(bill.outstanding), room || toPaise(bill.outstanding))
      this.amounts[bill.id] = fromPaise(fill)
    },
    async reset () {
      this.errors = {}
      this.picked = null
      this.idemKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      this.mode = 'auto'
      this.form = { customer_id: this.customer ? this.customer.id : null, amount: this.amount ? String(this.amount) : '',
                    payment_date: today(), payment_method_id: null, reference_no: '', notes: '' }
      this.loadBills(this.form.customer_id)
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
      } else if (this.invoiceId) {
        body.invoice_id = this.invoiceId
      }
      this.saving = true
      try {
        const { data } = await api.post('/payments', body, withIdempotency({}, this.idemKey))
        const settled = data.data.allocations.filter(a => !a.voided).map(a => a.reference_no).join(', ')
        this.$q.notify({ type: 'positive', message: `Receipt ${data.data.number}: ${formatINR(data.data.amount)}` +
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
