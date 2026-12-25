<template>
  <FormDialog :model-value="modelValue" :title="dispatching ? 'Dispatch goods' : 'Update delivery'"
              :subtitle="invoice ? `${invoice.number} · ${invoice.customer.name}` : ''"
              :icon="dispatching ? 'local_shipping' : 'route'" width="600px"
              :submit-label="dispatching ? (form.delivery_method === 'pickup' ? 'Hand over to customer' : 'Dispatch') : 'Save update'"
              :saving="saving" @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="submit">
    <div v-if="dispatching" class="tw-mb-3 tw-rounded-xl tw-bg-slate-50 tw-ring-1 tw-ring-slate-200 tw-p-3 tw-text-sm tw-text-slate-700">
      The {{ invoice.total_pieces }} reserved pieces are marked <b>sold</b>. After this the bill can't be cancelled or
      amended; goods that come back go through a return.
    </div>

    <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
      <q-select v-if="dispatching" v-model="form.delivery_method" class="si-field sm:tw-col-span-2" outlined dense emit-value map-options
                label="How is it going? *" :options="methodOptions" :error="!!errors.delivery_method" :error-message="errors.delivery_method" />
      <q-select v-else v-model="form.status" class="si-field sm:tw-col-span-2" outlined dense emit-value map-options
                label="New status" :options="statusOptions" hint="Leave as is to just add a note or tracking details"
                :error="!!errors.status" :error-message="errors.status" />

      <template v-if="form.delivery_method !== 'pickup' || !dispatching">
        <q-input v-model="form.transporter" class="si-field" outlined dense label="Transporter / courier"
                 :error="!!errors.transporter" :error-message="errors.transporter" />
        <q-input v-model="form.tracking_no" class="si-field" outlined dense label="LR / tracking no."
                 :error="!!errors.tracking_no" :error-message="errors.tracking_no" />
        <q-input v-model="form.vehicle_no" class="si-field" outlined dense label="Vehicle no."
                 :error="!!errors.vehicle_no" :error-message="errors.vehicle_no" />
        <q-input v-model="form.expected_delivery_date" class="si-field" outlined dense type="date" stack-label label="Expected delivery"
                 :error="!!errors.expected_delivery_date" :error-message="errors.expected_delivery_date" />
        <q-input v-if="dispatching" v-model="form.dispatch_date" class="si-field" outlined dense type="date" stack-label label="Dispatch date"
                 :error="!!errors.dispatch_date" :error-message="errors.dispatch_date" />
        <q-input v-model="form.delivery_address" class="si-field sm:tw-col-span-2" outlined dense autogrow label="Delivery address"
                 :error="!!errors.delivery_address" :error-message="errors.delivery_address" />
      </template>
      <q-input v-model="form.note" class="si-field sm:tw-col-span-2" outlined dense label="Note"
               :error="!!errors.note" :error-message="errors.note" />
    </div>
  </FormDialog>
</template>

<script>
import { api, notifyError, withIdempotency } from '@/boot/axios'
import FormDialog from '@/components/FormDialog.vue'
import { AFTER_DISPATCH, DELIVERY_METHODS, DELIVERY_STATUS } from './sales'

const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())

export default {
  name: 'DeliveryDialog',
  components: { FormDialog },
  props: {
    modelValue: { type: Boolean, default: false },
    invoice: { type: Object, default: null },
    mode: { type: String, default: 'dispatch' } // dispatch | update
  },
  emits: ['update:modelValue', 'done'],
  data () {
    return { form: {}, errors: {}, saving: false, key: null }
  },
  computed: {
    dispatching () { return this.mode === 'dispatch' },
    methodOptions () { return Object.entries(DELIVERY_METHODS).map(([value, label]) => ({ value, label })) },
    statusOptions () {
      const cur = this.invoice?.delivery_status
      let next = []
      if (cur === 'in_shop') next = ['ready_for_dispatch']
      else if (cur === 'ready_for_dispatch') next = ['in_shop']
      else if (AFTER_DISPATCH.includes(cur)) next = AFTER_DISPATCH.slice(AFTER_DISPATCH.indexOf(cur) + 1).filter(s => s !== 'dispatched')
      return [cur, ...next].map(s => ({ value: s, label: s === cur ? `${DELIVERY_STATUS[s][0]} (no change)` : DELIVERY_STATUS[s][0] }))
    }
  },
  methods: {
    reset () {
      const d = this.invoice?.delivery || {}
      this.errors = {}
      this.key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.form = {
        delivery_method: d.method || 'transport', status: this.invoice?.delivery_status,
        transporter: d.transporter || '', tracking_no: d.tracking_no || '', vehicle_no: d.vehicle_no || '',
        expected_delivery_date: d.expected_delivery_date || '', dispatch_date: today(),
        delivery_address: d.address || this.invoice?.customer?.address || '', note: ''
      }
    },
    payload () {
      const out = {}
      Object.entries(this.form).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) out[k] = v })
      if (this.dispatching) delete out.status
      else delete out.delivery_method
      if (this.dispatching && out.delivery_method === 'pickup') {
        ['transporter', 'tracking_no', 'vehicle_no', 'expected_delivery_date', 'delivery_address'].forEach(k => delete out[k])
      }
      if (!this.dispatching) delete out.dispatch_date
      return out
    },
    async submit () {
      this.saving = true
      this.errors = {}
      try {
        const url = this.dispatching ? `/invoices/${this.invoice.id}/dispatch` : `/orders/${this.invoice.id}/delivery-events`
        const { data } = await api.post(url, this.payload(), withIdempotency({}, this.key))
        this.$emit('done', data.data)
        this.$emit('update:modelValue', false)
      } catch (err) {
        if (Object.keys(err.details || {}).length) this.errors = err.details
        notifyError(err)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
