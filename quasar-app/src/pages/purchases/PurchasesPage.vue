<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Supplier bills. Posting a purchase creates its bundles and adds the amount to the supplier's balance.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="add" label="New purchase"
               class="si-btn si-btn-primary" :to="{ name: 'purchase-new' }" />
      </template>
    </PageHeader>

    <ServerTable ref="table" endpoint="/purchases" :columns="columns" :filters="filters" default-sort="purchase_date"
                 default-descending search-placeholder="Search number, bill no., supplier" empty-icon="local_shipping"
                 empty-title="No purchases yet" empty-text="Enter a supplier bill to receive stock.">
      <template #body-cell-number="props">
        <q-td :props="props">
          <router-link :to="{ name: 'purchase-detail', params: { id: props.row.id } }" class="tw-no-underline">
            <div class="tw-font-mono tw-font-medium" :class="props.row.number ? 'tw-text-brand-700' : 'tw-text-slate-500'">
              {{ props.row.number || `Draft #${props.row.id}` }}
            </div>
          </router-link>
          <div class="tw-text-xs si-muted">{{ props.row.supplier_invoice_no ? `Bill ${props.row.supplier_invoice_no}` : 'No bill no.' }}</div>
        </q-td>
      </template>
      <template #body-cell-supplier="props">
        <q-td :props="props">
          <div class="tw-font-medium tw-text-slate-900">{{ props.row.supplier.name }}</div>
          <div class="tw-text-xs si-muted">{{ props.row.is_interstate ? 'IGST' : 'CGST + SGST' }}</div>
        </q-td>
      </template>
      <template #body-cell-bundles="props">
        <q-td :props="props">
          <div class="tw-font-medium">{{ props.row.bundle_count }} bundles</div>
          <div class="tw-text-xs si-muted">{{ props.row.total_pieces.toLocaleString('en-IN') }} pieces</div>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props"><StatusBadge :label="statusLabel(props.row.status)" :tone="statusTone(props.row.status)" /></q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn flat round dense :icon="props.row.status === 'draft' && canManage ? 'edit' : 'visibility'" class="tw-text-slate-500"
                 :to="{ name: 'purchase-detail', params: { id: props.row.id } }" />
        </q-td>
      </template>
    </ServerTable>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'

const PURCHASE_STATUS = { draft: ['Draft', 'warning'], posted: ['Posted', 'success'], cancelled: ['Cancelled', 'neutral'] }

export default {
  name: 'PurchasesPage',
  components: { PageHeader, ServerTable, StatusBadge },
  data () {
    return {
      columns: [
        { name: 'number', label: 'Purchase', field: 'number', align: 'left', sortable: true },
        { name: 'purchase_date', label: 'Date', field: 'purchase_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'supplier', label: 'Supplier', field: r => r.supplier.name, align: 'left', sortable: true },
        { name: 'bundles', label: 'Quantity', field: 'bundle_count', align: 'left' },
        { name: 'total', label: 'Total', field: 'total', align: 'right', sortable: true, format: formatINR, classes: 'tw-font-semibold' },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ],
      filters: [
        { name: 'status', label: 'Status', options: [{ label: 'Draft', value: 'draft' }, { label: 'Posted', value: 'posted' }] },
        { name: 'supplier_id', label: 'Supplier', type: 'remote', endpoint: '/suppliers' },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('purchases.manage') }
  },
  methods: {
    statusLabel (s) { return (PURCHASE_STATUS[s] || [s])[0] },
    statusTone (s) { return (PURCHASE_STATUS[s] || [s, 'neutral'])[1] }
  }
}
</script>
