<template>
  <FormDialog :model-value="modelValue" title="Pay agent commission" icon="payments" width="560px"
              subtitle="Reduces the commission you owe the agent. Mistakes are corrected by reversing, not editing."
              :saving="saving" submit-label="Record payment"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
      <div class="sm:tw-col-span-2 tw-mb-3 tw-flex tw-items-center tw-justify-between tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/15 tw-px-4 tw-py-2.5">
        <span class="tw-text-sm tw-text-amber-800">{{ agent.name }} · {{ Number(balance) < 0 ? 'paid in advance' : 'commission due' }}</span>
        <span class="tw-font-semibold tw-text-amber-900">{{ formatINR(Math.abs(Number(balance || 0))) }}</span>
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
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { applyApiError, blankToNull } from '@/utils/forms'
import { formatINR } from '@/utils/format'
import FormDialog from '@/components/FormDialog.vue'

function today () {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
}

export default {
  name: 'AgentPaymentDialog',
  components: { FormDialog },
  props: {
    modelValue: { type: Boolean, default: false },
    agent: { type: Object, required: true },
    balance: { type: [String, Number], default: null }
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    return { form: {}, errors: {}, saving: false, idemKey: null }
  },
  computed: {
    ...mapStores(useLookupsStore),
    methodOptions () { return this.lookupsStore.activePaymentMethods.map(m => ({ label: m.name, value: m.id })) }
  },
  methods: {
    formatINR,
    async reset () {
      this.errors = {}
      this.idemKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      const due = Number(this.balance || 0)
      this.form = { agent_id: this.agent.id, amount: due > 0 ? due.toFixed(2) : '', payment_date: today(),
                    payment_method_id: null, reference_no: '', notes: '' }
      try {
        await this.lookupsStore.fetchPaymentMethods(true)
        if (this.methodOptions.length) this.form.payment_method_id = this.methodOptions[0].value
      } catch (err) { notifyError(err) }
    },
    async save () {
      this.errors = {}
      this.saving = true
      try {
        const { data } = await api.post('/agent-payments', blankToNull(this.form), withIdempotency({}, this.idemKey))
        this.$q.notify({ type: 'positive', message: `Payment ${data.data.number} recorded: ${formatINR(data.data.amount)}` })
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
