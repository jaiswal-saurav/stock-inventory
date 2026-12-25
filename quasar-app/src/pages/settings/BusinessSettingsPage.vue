<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1100px] tw-mx-auto">
    <PageHeader subtitle="Shown on invoices, receipts and reports.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="save" label="Save changes"
               class="si-btn si-btn-primary" :loading="saving" :disable="!dirty || loading" @click="save" />
      </template>
    </PageHeader>

    <div v-if="loading" class="tw-grid tw-gap-5">
      <q-skeleton v-for="n in 3" :key="n" height="180px" class="tw-rounded-card" />
    </div>

    <q-form v-else ref="form" class="tw-grid tw-gap-5" @submit="save">
      <section v-for="section in sections" :key="section.title" class="si-card tw-p-6">
        <div class="tw-flex tw-items-start tw-gap-3 tw-mb-5">
          <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center">
            <q-icon :name="section.icon" size="20px" />
          </div>
          <div>
            <div class="si-section-title">{{ section.title }}</div>
            <div class="tw-text-sm si-muted">{{ section.hint }}</div>
          </div>
        </div>
        <div class="tw-grid sm:tw-grid-cols-2 lg:tw-grid-cols-3 tw-gap-x-4 tw-gap-y-3">
          <template v-for="f in section.fields" :key="f.key">
            <q-select
              v-if="f.options"
              v-model="form[f.key]"
              class="si-field"
              outlined
              dense
              :label="f.label"
              :hint="f.hint"
              :emit-value="f.mapped || f.options === 'states'"
              :map-options="f.mapped || f.options === 'states'"
              :clearable="f.options === 'states' && canManage"
              :options="f.options === 'states' ? lookupsStore.stateOptions : f.options"
              :readonly="!canManage"
              :class="f.wide ? 'sm:tw-col-span-2' : ''"
              :error="!!errors[f.key]"
              :error-message="errors[f.key]"
            />
            <q-input
              v-else
              v-model="form[f.key]"
              class="si-field"
              outlined
              dense
              :type="f.type || 'text'"
              :stack-label="f.type === 'date'"
              :label="f.label"
              :hint="f.hint"
              :readonly="!canManage"
              :class="f.wide ? 'sm:tw-col-span-2' : ''"
              :error="!!errors[f.key]"
              :error-message="errors[f.key]"
            />
          </template>
        </div>
        <div v-if="section.preview" class="tw-mt-4 tw-flex tw-flex-wrap tw-gap-2">
          <span class="tw-text-xs si-muted tw-mr-1 tw-self-center">Next numbers:</span>
          <span v-for="p in prefixPreview" :key="p" class="tw-text-xs tw-font-mono tw-px-2 tw-py-1 tw-rounded-md tw-bg-slate-100 tw-text-slate-700">{{ p }}</span>
        </div>
      </section>
    </q-form>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useBusinessStore } from '@/stores/business'
import { useLookupsStore } from '@/stores/lookups'
import { notifyError } from '@/boot/axios'
import PageHeader from '@/components/PageHeader.vue'

import { LABEL_LAYOUT_OPTIONS } from '@/config/labels'

const TIMEZONES = ['Asia/Kolkata', 'Asia/Dubai', 'Asia/Singapore', 'Europe/London', 'UTC']

export default {
  name: 'BusinessSettingsPage',
  components: { PageHeader },

  data () {
    return {
      form: {},
      original: '',
      errors: {},
      loading: true,
      saving: false,
      sections: [
        {
          title: 'Business profile', icon: 'storefront', hint: 'Your trading and legal identity.',
          fields: [
            { key: 'name', label: 'Business name *' },
            { key: 'legal_name', label: 'Legal name' },
            { key: 'gstin', label: 'GSTIN', hint: '15 characters, e.g. 24AAACB1234C1Z5' },
            { key: 'phone', label: 'Phone' },
            { key: 'email', label: 'Email', type: 'email' }
          ]
        },
        {
          title: 'Address', icon: 'location_on', hint: 'Printed on invoices and receipts.',
          fields: [
            { key: 'address_line1', label: 'Address line 1', wide: true },
            { key: 'address_line2', label: 'Address line 2' },
            { key: 'city', label: 'City' },
            { key: 'state_code', label: 'State (GST)', options: 'states', hint: 'Decides CGST+SGST vs IGST on purchases and invoices' },
            { key: 'pincode', label: 'PIN code' }
          ]
        },
        {
          title: 'Regional', icon: 'public', hint: 'Currency and the timezone used for dates and reports.',
          fields: [
            { key: 'currency', label: 'Currency', options: ['INR'] },
            { key: 'timezone', label: 'Timezone', options: TIMEZONES },
            { key: 'default_invoice_due_days', label: 'Default invoice due (days)', type: 'number' }
          ]
        },
        {
          title: 'Billing', icon: 'point_of_sale', hint: 'Limits for billing staff. A bigger discount or a changed rate needs the price-override permission and a reason.',
          fields: [
            { key: 'max_staff_discount_percent', label: 'Max discount without override (%)', type: 'number', hint: 'Per line and for the whole bill' },
            { key: 'bill_print_format', label: 'Bill print size', mapped: true,
              options: [{ label: 'A4', value: 'a4' }, { label: '80 mm thermal receipt', value: 'thermal' }, { label: 'Ask each time (A4 or 80 mm)', value: 'both' }],
              hint: 'Default when printing bills and receipts' }
          ]
        },
        {
          title: 'Cash book', icon: 'point_of_sale', hint: 'Cash in the drawer when you started using the cash book. Locked once the first day is closed.',
          fields: [
            { key: 'cash_start_date', label: 'Cash book starts on', type: 'date', hint: 'Leave empty to count from the beginning' },
            { key: 'opening_cash', label: 'Opening cash (₹)', type: 'number', hint: 'Cash in hand at the start of that day' }
          ]
        },
        {
          title: 'Document numbering', icon: 'tag', hint: 'Prefixes for automatically numbered documents.', preview: true,
          fields: [
            { key: 'invoice_prefix', label: 'Invoice prefix' },
            { key: 'receipt_prefix', label: 'Receipt prefix' },
            { key: 'purchase_prefix', label: 'Purchase prefix' },
            { key: 'return_prefix', label: 'Goods return prefix' }
          ]
        },
        {
          title: 'QR labels', icon: 'qr_code_2', hint: 'Default label size when printing bundle QR labels (can be changed at print time).',
          fields: [
            { key: 'label_layout', label: 'Label size', mapped: true, wide: true, options: LABEL_LAYOUT_OPTIONS,
              hint: 'Match the label stock loaded in your printer' }
          ]
        }
      ]
    }
  },

  computed: {
    ...mapStores(useAuthStore, useBusinessStore, useLookupsStore),
    canManage () { return this.authStore.can('business.settings.manage') },
    dirty () { return JSON.stringify(this.form) !== this.original },
    prefixPreview () {
      return ['invoice_prefix', 'receipt_prefix', 'purchase_prefix', 'return_prefix']
        .map(k => `${this.form[k] || ''}00001`)
    }
  },

  async created () {
    this.lookupsStore.fetchStates().catch(notifyError)
    try {
      this.setForm(await this.businessStore.fetchSettings())
    } catch (err) {
      notifyError(err)
    } finally {
      this.loading = false
    }
  },

  methods: {
    setForm (settings) {
      const { id: _id, state: _state, ...rest } = settings
      Object.keys(rest).forEach(k => { if (rest[k] === null) rest[k] = '' })
      this.form = rest
      this.original = JSON.stringify(rest)
    },

    async save () {
      this.saving = true
      this.errors = {}
      const payload = { ...this.form, default_invoice_due_days: Number(this.form.default_invoice_due_days) || 0,
        opening_cash: this.form.opening_cash === '' ? '0' : String(this.form.opening_cash),
        cash_start_date: this.form.cash_start_date || null }
      try {
        const saved = await this.businessStore.saveSettings(payload)
        this.setForm(saved)
        if (this.authStore.user) {
          this.authStore.user.business.name = saved.name
          this.authStore.user.business.state_code = saved.state_code
        }
        this.$q.notify({ type: 'positive', message: 'Settings saved' })
      } catch (err) {
        if (err.status === 400) this.errors = err.details
        notifyError(err)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
