<template>
  <FormDialog :model-value="modelValue" title="Refund to customer" icon="currency_exchange" width="560px"
              subtitle="Pays back money the customer has with you: an advance or the value of returned goods."
              :saving="saving" submit-label="Record refund"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
      <RemoteSelect v-model="form.customer_id" class="sm:tw-col-span-2" endpoint="/customers" label="Customer *"
                    :initial="customer" :readonly="!!customer || !!goodsReturn"
                    :error="!!errors.customer_id" :error-message="errors.customer_id" />
      <div v-if="goodsReturn" class="sm:tw-col-span-2 tw-mb-3 tw-rounded-xl tw-bg-brand-50/60 tw-ring-1 tw-ring-brand-200 tw-px-4 tw-py-2.5 tw-text-sm">
        Against credit note <b class="tw-font-mono">{{ goodsReturn.credit_note_no }}</b>
        <span v-if="goodsReturn.credit_left !== undefined"> · {{ formatINR(goodsReturn.credit_left) }} left to refund</span>
      </div>
      <div v-if="advance !== null" class="sm:tw-col-span-2 tw-mb-3 tw-flex tw-items-center tw-justify-between tw-rounded-xl tw-px-4 tw-py-2.5"
           :class="Number(advance) > 0 ? 'tw-bg-emerald-50 tw-ring-1 tw-ring-emerald-600/15' : 'tw-bg-slate-50 tw-ring-1 tw-ring-slate-200'">
        <span class="tw-text-sm tw-text-slate-700">Credit available to refund</span>
        <span class="tw-font-semibold">{{ formatINR(advance) }}</span>
      </div>
      <q-input v-model="form.amount" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Amount *" autofocus
               :error="!!errors.amount" :error-message="errors.amount" />
      <q-input v-model="form.refund_date" class="si-field" outlined dense type="date" stack-label label="Date *"
               :error="!!errors.refund_date" :error-message="errors.refund_date" />
      <q-select v-model="form.payment_method_id" class="si-field" outlined dense label="Paid by *" emit-value map-options
                :options="methodOptions" :error="!!errors.payment_method_id" :error-message="errors.payment_method_id" />
      <q-input v-model="form.reference_no" class="si-field" outlined dense label="Reference (UPI / cheque no.)"
               :error="!!errors.reference_no" :error-message="errors.reference_no" />
      <q-input v-model="form.notes" class="si-field sm:tw-col-span-2" outlined dense label="Notes"
               :error="!!errors.notes" :error-message="errors.notes" />
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { applyApiError, blankToNull } from '@/utils/forms'
import { formatINR } from '@/utils/format'
import { today } from './receivables'
import FormDialog from '@/components/FormDialog.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'

export default {
  name: 'RefundDialog',
  components: { FormDialog, RemoteSelect },
  props: {
    modelValue: { type: Boolean, default: false },
    customer: { type: Object, default: null },
    goodsReturn: { type: Object, default: null } // { id, credit_note_no, credit_left }
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    return { form: {}, errors: {}, saving: false, idemKey: null, advance: null }
  },
  computed: {
    ...mapStores(useLookupsStore),
    methodOptions () { return this.lookupsStore.activePaymentMethods.map(m => ({ label: m.name, value: m.id })) }
  },
  watch: {
    'form.customer_id' (id) { this.loadAdvance(id) }
  },
  methods: {
    formatINR,
    async loadAdvance (id) {
      this.advance = null
      if (!id) return
      try {
        const { data } = await api.get(`/customers/${id}/summary`)
        this.advance = data.data.advance
        if (!this.form.amount) {
          const left = this.goodsReturn?.credit_left
          const suggest = left !== undefined ? Math.min(Number(left), Number(this.advance)) : Number(this.advance)
          if (suggest > 0) this.form.amount = suggest.toFixed(2)
        }
      } catch (err) {
        if (err.status !== 403) notifyError(err)
      }
    },
    async reset () {
      this.errors = {}
      this.idemKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      const customerId = this.customer?.id || this.goodsReturn?.customer_id || null
      this.form = { customer_id: customerId, amount: '', refund_date: today(), payment_method_id: null,
                    goods_return_id: this.goodsReturn?.id || null, reference_no: '', notes: '' }
      this.loadAdvance(customerId)
      try {
        await this.lookupsStore.fetchPaymentMethods(true)
        if (this.methodOptions.length) this.form.payment_method_id = this.methodOptions[0].value
      } catch (err) { notifyError(err) }
    },
    async save () {
      this.errors = {}
      this.saving = true
      try {
        const { data } = await api.post('/refunds', blankToNull(this.form), withIdempotency({}, this.idemKey))
        this.$q.notify({ type: 'positive', message: `Refund ${data.data.number}: ${formatINR(data.data.amount)} to ${data.data.customer.name}` })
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
