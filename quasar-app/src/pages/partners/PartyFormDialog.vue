<template>
  <FormDialog :model-value="modelValue" :title="title" :subtitle="party ? party.code : subtitle"
              :icon="{ supplier: 'factory', customer: 'storefront', agent: 'handshake' }[kind]" width="760px" :saving="saving"
              :submit-label="party ? 'Save changes' : `Add ${kind}`"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="si-eyebrow tw-mb-2">Business</div>
    <div class="tw-grid sm:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-1">
      <q-input v-model="form.name" class="si-field sm:tw-col-span-2" outlined dense label="Name *" autofocus
               :error="!!errors.name" :error-message="errors.name" />
      <q-input v-model="form.code" class="si-field" outlined dense label="Code" hint="Leave empty to auto-number"
               :error="!!errors.code" :error-message="errors.code" />
      <q-input v-model="form.gstin" class="si-field" outlined dense label="GSTIN" hint="Sets the state automatically"
               :error="!!errors.gstin" :error-message="errors.gstin" @update:model-value="onGstin" />
      <q-select v-model="form.state_code" class="si-field" outlined dense label="State (for GST)" clearable
                :options="lookupsStore.stateOptions" emit-value map-options :readonly="gstinLocksState"
                :hint="gstinLocksState ? 'From GSTIN' : 'Same state: CGST+SGST, other: IGST'"
                :error="!!errors.state_code" :error-message="errors.state_code" />
      <q-input v-model="form.contact_person" class="si-field" outlined dense label="Contact person"
               :error="!!errors.contact_person" :error-message="errors.contact_person" />
    </div>

    <div class="si-eyebrow tw-mt-3 tw-mb-2">Contact &amp; address</div>
    <div class="tw-grid sm:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-1">
      <q-input v-model="form.phone" class="si-field" outlined dense label="Phone" :error="!!errors.phone" :error-message="errors.phone" />
      <q-input v-model="form.alt_phone" class="si-field" outlined dense label="Alternate phone" :error="!!errors.alt_phone" :error-message="errors.alt_phone" />
      <q-input v-model="form.email" class="si-field" outlined dense label="Email" type="email" :error="!!errors.email" :error-message="errors.email" />
      <q-input v-model="form.address_line1" class="si-field sm:tw-col-span-2" outlined dense label="Address" :error="!!errors.address_line1" :error-message="errors.address_line1" />
      <q-input v-model="form.address_line2" class="si-field" outlined dense label="Area / landmark" :error="!!errors.address_line2" :error-message="errors.address_line2" />
      <q-input v-model="form.city" class="si-field" outlined dense label="City" :error="!!errors.city" :error-message="errors.city" />
      <q-input v-model="form.pincode" class="si-field" outlined dense label="PIN code" :error="!!errors.pincode" :error-message="errors.pincode" />
    </div>

    <div class="si-eyebrow tw-mt-3 tw-mb-2">Accounts</div>
    <div class="tw-grid sm:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-1">
      <q-input v-model="form.opening_balance" class="si-field" outlined dense inputmode="decimal" prefix="₹"
               :label="kind === 'customer' ? 'Opening balance (they owe)' : kind === 'agent' ? 'Opening commission due' : 'Opening balance (we owe)'"
               :readonly="!!party" :hint="party ? 'Set once when created' : 'Balance carried from before this system'"
               :error="!!errors.opening_balance" :error-message="errors.opening_balance" />
      <q-input v-if="kind === 'agent'" v-model="form.commission_percent" class="si-field" outlined dense inputmode="decimal"
               suffix="%" label="Commission *" hint="Default on each purchase, before GST"
               :error="!!errors.commission_percent" :error-message="errors.commission_percent" />
      <q-input v-if="kind !== 'customer' && !party" v-model="form.opening_date" class="si-field" outlined dense type="date"
               stack-label label="Opening balance as of" :error="!!errors.opening_date" :error-message="errors.opening_date" />
      <q-input v-if="kind === 'customer'" v-model="form.credit_limit" class="si-field" outlined dense inputmode="decimal" prefix="₹"
               label="Credit limit" hint="Empty = not set" :error="!!errors.credit_limit" :error-message="errors.credit_limit" />
      <q-input v-model="form.notes" class="si-field sm:tw-col-span-3" outlined dense autogrow label="Notes"
               :error="!!errors.notes" :error-message="errors.notes" />
      <q-toggle v-model="form.is_active" label="Active" class="sm:tw-col-span-3" />
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError } from '@/boot/axios'
import { applyApiError, blankToNull, pick } from '@/utils/forms'
import FormDialog from '@/components/FormDialog.vue'

const EMPTY = {
  name: '', code: '', gstin: '', state_code: null, contact_person: '', phone: '', alt_phone: '', email: '',
  address_line1: '', address_line2: '', city: '', pincode: '', opening_balance: '', notes: '', is_active: true
}

export default {
  name: 'PartyFormDialog',
  components: { FormDialog },
  props: {
    modelValue: { type: Boolean, default: false },
    kind: { type: String, required: true, validator: v => ['supplier', 'customer', 'agent'].includes(v) },
    party: { type: Object, default: null }
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    return { form: { ...EMPTY }, errors: {}, saving: false }
  },
  computed: {
    ...mapStores(useLookupsStore),
    title () { return `${this.party ? 'Edit' : 'Add'} ${this.kind}` },
    subtitle () {
      return { supplier: 'Mills and wholesalers you buy from.', customer: 'Retailers and shops you sell to.',
               agent: 'A broker you buy through. Commission is owed on each purchase made through them.' }[this.kind]
    },
    gstinLocksState () { return /^\d{2}/.test(this.form.gstin || '') && (this.form.gstin || '').length === 15 }
  },
  created () {
    this.lookupsStore.fetchStates().catch(notifyError)
  },
  methods: {
    reset () {
      this.errors = {}
      const template = { ...EMPTY }
      if (this.kind === 'customer') template.credit_limit = ''
      if (this.kind !== 'customer' && !this.party) template.opening_date = ''
      if (this.kind === 'agent') template.commission_percent = ''
      this.form = pick(template, this.party)
    },
    onGstin (val) {
      const v = (val || '').toUpperCase()
      if (v.length === 15 && /^\d{2}/.test(v)) this.form.state_code = v.slice(0, 2)
    },
    async save () {
      this.saving = true
      this.errors = {}
      const body = blankToNull(this.form)
      if (this.party) delete body.opening_balance
      if (!body.opening_balance) delete body.opening_balance
      const base = `/${this.kind}s`
      try {
        const { data } = this.party ? await api.patch(`${base}/${this.party.id}`, body) : await api.post(base, body)
        this.$q.notify({ type: 'positive', message: this.party ? 'Saved' : `${data.data.name} added (${data.data.code})` })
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
