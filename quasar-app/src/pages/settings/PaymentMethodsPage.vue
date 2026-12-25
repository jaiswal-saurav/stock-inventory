<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[900px] tw-mx-auto">
    <PageHeader subtitle="How money is paid and received. Used when recording supplier and customer payments.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="add" label="Add method"
               class="si-btn si-btn-primary" @click="open(null)" />
      </template>
    </PageHeader>

    <ServerTable ref="table" endpoint="/payment-methods" :columns="columns" default-sort="sort_order" :sync-url="false"
                 search-placeholder="Search methods" empty-icon="account_balance_wallet" empty-title="No payment methods">
      <template #body-cell-name="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-3">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center">
              <q-icon :name="kindIcon(props.row.kind)" size="20px" />
            </div>
            <span class="tw-font-medium tw-text-slate-900">{{ props.row.name }}</span>
          </div>
        </q-td>
      </template>
      <template #body-cell-is_active="props">
        <q-td :props="props">
          <q-toggle v-if="canManage" :model-value="props.row.is_active" dense @update:model-value="toggle(props.row)" />
          <StatusBadge v-else :label="props.row.is_active ? 'Active' : 'Inactive'" :tone="props.row.is_active ? 'success' : 'neutral'" />
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn v-if="canManage" flat round dense icon="edit" class="tw-text-slate-500" @click="open(props.row)" />
        </q-td>
      </template>
    </ServerTable>

    <FormDialog v-model="dialog" :title="editing ? 'Edit payment method' : 'Add payment method'" icon="account_balance_wallet"
                :saving="saving" @open="reset" @submit="save">
      <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-1">
        <q-input v-model="form.name" class="si-field" outlined dense label="Name *" autofocus :error="!!errors.name" :error-message="errors.name" />
        <q-select v-model="form.kind" class="si-field" outlined dense label="Type *" :options="kinds" emit-value map-options
                  :error="!!errors.kind" :error-message="errors.kind" />
        <q-input v-model.number="form.sort_order" class="si-field" outlined dense type="number" label="Display order"
                 :error="!!errors.sort_order" :error-message="errors.sort_order" />
      </div>
    </FormDialog>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError } from '@/boot/axios'
import { applyApiError } from '@/utils/forms'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import FormDialog from '@/components/FormDialog.vue'

const KINDS = { cash: ['Cash', 'payments'], upi: ['UPI', 'qr_code_scanner'], bank: ['Bank transfer', 'account_balance'],
                cheque: ['Cheque', 'request_quote'], card: ['Card', 'credit_card'], other: ['Other', 'more_horiz'] }

export default {
  name: 'PaymentMethodsPage',
  components: { PageHeader, ServerTable, StatusBadge, FormDialog },
  data () {
    return {
      dialog: false, editing: null, saving: false, form: {}, errors: {},
      kinds: Object.entries(KINDS).map(([value, [label]]) => ({ label, value })),
      columns: [
        { name: 'name', label: 'Method', field: 'name', align: 'left', sortable: true },
        { name: 'kind', label: 'Type', field: 'kind', align: 'left', format: v => (KINDS[v] || [v])[0] },
        { name: 'is_active', label: 'Active', field: 'is_active', align: 'left' },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore, useLookupsStore),
    canManage () { return this.authStore.can('business.settings.manage') }
  },
  methods: {
    kindIcon (k) { return (KINDS[k] || [k, 'payments'])[1] },
    open (row) { this.editing = row; this.dialog = true },
    reset () {
      this.errors = {}
      this.form = this.editing
        ? { name: this.editing.name, kind: this.editing.kind, sort_order: this.editing.sort_order }
        : { name: '', kind: 'other', sort_order: 10 }
    },
    async save () {
      this.saving = true
      this.errors = {}
      try {
        if (this.editing) await api.patch(`/payment-methods/${this.editing.id}`, this.form)
        else await api.post('/payment-methods', this.form)
        this.$q.notify({ type: 'positive', message: 'Saved' })
        this.dialog = false
        this.afterChange()
      } catch (err) { applyApiError(this, err, notifyError) } finally { this.saving = false }
    },
    async toggle (row) {
      try {
        await api.patch(`/payment-methods/${row.id}`, { is_active: !row.is_active })
        this.afterChange()
      } catch (err) { notifyError(err) }
    },
    afterChange () {
      this.$refs.table.refresh()
      this.lookupsStore.fetchPaymentMethods(true).catch(() => {})
    }
  }
}
</script>
