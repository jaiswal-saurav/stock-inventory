<template>
  <FormDialog :model-value="modelValue" :title="form.kind === 'income' ? 'Record other income' : 'Record expense'"
              :icon="form.kind === 'income' ? 'savings' : 'receipt'" width="620px"
              subtitle="Shop running costs and money received that is not a sale. Mistakes are reversed, not edited."
              :saving="saving" submit-label="Save"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
      <q-btn-toggle v-model="form.kind" class="sm:tw-col-span-2 tw-mb-3 tw-self-start" no-caps unelevated rounded toggle-color="primary"
                    color="grey-2" text-color="grey-8" :options="[{ label: 'Expense (money out)', value: 'expense' }, { label: 'Other income (money in)', value: 'income' }]"
                    @update:model-value="onKind" />
      <q-select v-model="form.category_id" class="si-field" outlined dense label="Category *" emit-value map-options
                :options="categoryOptions" :loading="categoriesLoading" :error="!!errors.category_id" :error-message="errors.category_id" />
      <q-input v-model="form.amount" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Amount *" autofocus
               :error="!!errors.amount" :error-message="errors.amount" />
      <q-input v-model="form.entry_date" class="si-field" outlined dense type="date" stack-label label="Date *"
               :error="!!errors.entry_date" :error-message="errors.entry_date" />
      <q-select v-model="form.payment_method_id" class="si-field" outlined dense :label="form.kind === 'income' ? 'Received by *' : 'Paid by *'"
                emit-value map-options :options="methodOptions" :error="!!errors.payment_method_id" :error-message="errors.payment_method_id" />
      <q-input v-model="form.party_name" class="si-field" outlined dense :label="form.kind === 'income' ? 'Received from' : 'Paid to'"
               :error="!!errors.party_name" :error-message="errors.party_name" />
      <q-input v-model="form.reference_no" class="si-field" outlined dense label="Bill / reference no."
               :error="!!errors.reference_no" :error-message="errors.reference_no" />
      <q-input v-model="form.notes" class="si-field sm:tw-col-span-2" outlined dense label="Notes"
               :error="!!errors.notes" :error-message="errors.notes" />
      <q-file v-model="file" class="si-field sm:tw-col-span-2" outlined dense clearable label="Bill photo or PDF (optional)"
              accept=".jpg,.jpeg,.png,.webp,.pdf,image/*,application/pdf" :max-file-size="5 * 1024 * 1024"
              hint="JPG, PNG, WEBP or PDF up to 5 MB" @rejected="onRejected">
        <template #prepend><q-icon name="attach_file" /></template>
      </q-file>
    </div>
  </FormDialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { applyApiError, blankToNull } from '@/utils/forms'
import { formatINR } from '@/utils/format'
import { today } from '@/pages/receivables/receivables'
import FormDialog from '@/components/FormDialog.vue'
import { uploadAttachment } from './cash'

export default {
  name: 'ExpenseDialog',
  components: { FormDialog },
  props: {
    modelValue: { type: Boolean, default: false },
    kind: { type: String, default: 'expense' }
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    return { form: {}, errors: {}, saving: false, idemKey: null, file: null, categories: [], categoriesLoading: false }
  },
  computed: {
    ...mapStores(useLookupsStore),
    methodOptions () { return this.lookupsStore.activePaymentMethods.map(m => ({ label: m.name, value: m.id })) },
    categoryOptions () { return this.categories.filter(c => c.kind === this.form.kind).map(c => ({ label: c.name, value: c.id })) }
  },
  methods: {
    async loadCategories () {
      this.categoriesLoading = true
      try {
        this.categories = (await api.get('/expense-categories', { params: { is_active: 'true' } })).data.data
      } catch (err) { notifyError(err) } finally { this.categoriesLoading = false }
    },
    onKind () { this.form.category_id = null },
    onRejected () { this.$q.notify({ type: 'negative', message: 'Choose a JPG, PNG, WEBP or PDF file up to 5 MB.' }) },
    async reset () {
      this.errors = {}
      this.file = null
      this.idemKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random())
      this.form = { kind: this.kind, category_id: null, amount: '', entry_date: today(), payment_method_id: null,
                    party_name: '', reference_no: '', notes: '' }
      this.loadCategories()
      try {
        await this.lookupsStore.fetchPaymentMethods(true)
        const cash = this.lookupsStore.activePaymentMethods.find(m => m.kind === 'cash')
        this.form.payment_method_id = cash ? cash.id : (this.methodOptions[0]?.value ?? null)
      } catch (err) { notifyError(err) }
    },
    async save () {
      this.errors = {}
      this.saving = true
      let saved
      try {
        saved = (await api.post('/expenses', blankToNull(this.form), withIdempotency({}, this.idemKey))).data.data
      } catch (err) {
        applyApiError(this, err, notifyError)
        this.saving = false
        return
      }
      if (this.file) {
        try {
          saved = await uploadAttachment(saved.id, this.file)
        } catch (err) {
          notifyError(err, 'Saved, but the photo could not be uploaded. Attach it again from the list.')
        }
      }
      this.saving = false
      this.$q.notify({ type: 'positive', message: `${saved.number} saved: ${saved.category.name} ${formatINR(saved.amount)}` })
      this.$emit('saved', saved)
      this.$emit('update:modelValue', false)
    }
  }
}
</script>
