<template>
  <FormDialog :model-value="modelValue" :title="product ? 'Edit product' : 'Add product'"
              :subtitle="product ? product.sku : 'One product = one design, bought and sold by the bundle.'"
              icon="checkroom" width="720px" :saving="saving" :submit-label="product ? 'Save changes' : 'Add product'"
              @update:model-value="$emit('update:modelValue', $event)" @open="reset" @submit="save">
    <div class="si-eyebrow tw-mb-2">Identity</div>
    <div class="tw-grid sm:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-1">
      <q-input v-model="form.name" class="si-field sm:tw-col-span-2" outlined dense label="Product name *" autofocus
               :error="!!errors.name" :error-message="errors.name" />
      <q-input v-model="form.sku" class="si-field" outlined dense label="SKU" hint="Leave empty to auto-number"
               :error="!!errors.sku" :error-message="errors.sku" />
      <RemoteSelect v-model="form.category_id" endpoint="/product-categories" :params="{ is_active: true }"
                    label="Category" clearable :initial="product && product.category"
                    :error="!!errors.category_id" :error-message="errors.category_id" />
      <q-input v-model="form.design_no" class="si-field" outlined dense label="Design no."
               :error="!!errors.design_no" :error-message="errors.design_no" />
      <q-input v-model="form.fabric" class="si-field" outlined dense label="Fabric"
               :error="!!errors.fabric" :error-message="errors.fabric" />
      <q-input v-model="form.color" class="si-field" outlined dense label="Colour"
               :error="!!errors.color" :error-message="errors.color" />
    </div>

    <div class="si-eyebrow tw-mt-3 tw-mb-2">Tax &amp; stock alert</div>
    <div class="tw-grid sm:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-1">
      <q-input v-model="form.hsn_code" class="si-field" outlined dense label="HSN code" hint="4, 6 or 8 digits"
               :error="!!errors.hsn_code" :error-message="errors.hsn_code" />
      <q-select v-model="form.gst_rate" class="si-field" outlined dense label="GST rate *" :options="gstRates"
                emit-value map-options :error="!!errors.gst_rate" :error-message="errors.gst_rate" />
      <q-input v-model.number="form.reorder_level" class="si-field" outlined dense type="number" min="0"
               label="Low-stock alert at (pcs)" hint="Warn when available pieces fall to this. Blank = no alert"
               :error="!!errors.reorder_level" :error-message="errors.reorder_level">
        <template #prepend><q-icon name="notifications_active" size="18px" class="tw-text-amber-500" /></template>
      </q-input>
    </div>

    <div class="si-eyebrow tw-mt-3 tw-mb-2">Bundle defaults <span class="tw-normal-case tw-font-normal si-muted">(suggested on new purchases)</span></div>
    <div class="tw-grid sm:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-1">
      <q-input v-model.number="form.default_pieces_per_bundle" class="si-field" outlined dense type="number" min="1"
               label="Pieces per bundle" :error="!!errors.default_pieces_per_bundle" :error-message="errors.default_pieces_per_bundle" />
      <q-input v-model="form.purchase_price_per_bundle" class="si-field" outlined dense inputmode="decimal" prefix="₹"
               label="Purchase price / bundle" :error="!!errors.purchase_price_per_bundle" :error-message="errors.purchase_price_per_bundle" />
      <q-input v-model="form.selling_price_per_bundle" class="si-field" outlined dense inputmode="decimal" prefix="₹"
               label="Selling price / bundle" :error="!!errors.selling_price_per_bundle" :error-message="errors.selling_price_per_bundle" />
      <q-input v-model="form.description" class="si-field sm:tw-col-span-3" outlined dense autogrow label="Notes"
               :error="!!errors.description" :error-message="errors.description" />
      <q-toggle v-model="form.is_active" label="Active (can be purchased and sold)" class="sm:tw-col-span-3" />
    </div>
  </FormDialog>
</template>

<script>
import { api, notifyError } from '@/boot/axios'
import { applyApiError, blankToNull, pick } from '@/utils/forms'
import FormDialog from '@/components/FormDialog.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'

const EMPTY = {
  name: '', sku: '', category_id: null, design_no: '', fabric: '', color: '', hsn_code: '', gst_rate: '5.00',
  default_pieces_per_bundle: '', purchase_price_per_bundle: '', selling_price_per_bundle: '', description: '', is_active: true,
  reorder_level: ''
}

export default {
  name: 'ProductFormDialog',
  components: { FormDialog, RemoteSelect },
  props: {
    modelValue: { type: Boolean, default: false },
    product: { type: Object, default: null }
  },
  emits: ['update:modelValue', 'saved'],
  data () {
    return {
      form: { ...EMPTY },
      errors: {},
      saving: false,
      gstRates: ['0.00', '5.00', '12.00', '18.00', '28.00', '40.00'].map(v => ({ label: `${Number(v)}%`, value: v }))
    }
  },
  methods: {
    reset () {
      this.errors = {}
      this.form = pick(EMPTY, this.product)
    },
    async save () {
      this.saving = true
      this.errors = {}
      const body = blankToNull(this.form)
      try {
        const { data } = this.product
          ? await api.patch(`/products/${this.product.id}`, body)
          : await api.post('/products', body)
        this.$q.notify({ type: 'positive', message: this.product ? 'Product updated' : `Product ${data.data.sku} added` })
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
