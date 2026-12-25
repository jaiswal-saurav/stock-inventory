<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Every change to every bundle, in order. Rows are never edited or deleted: corrections are new rows." />

    <ServerTable endpoint="/inventory/movements" :columns="columns" :filters="filters" default-sort="created_at" default-descending
                 search-placeholder="Search bundle code, product, note" empty-icon="swap_vert"
                 empty-title="No stock movements" empty-text="Receiving, splitting, selling and adjusting stock all appear here.">
      <template #body-cell-bundle="props">
        <q-td :props="props">
          <router-link :to="{ name: 'bundle-detail', params: { id: props.row.bundle_id } }"
                       class="tw-font-mono tw-font-semibold tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.bundle_code }}</router-link>
          <div class="tw-text-xs si-muted tw-truncate tw-max-w-[220px]">{{ props.row.product_name }}</div>
        </q-td>
      </template>
      <template #body-cell-movement_type="props">
        <q-td :props="props"><StatusBadge :label="movementLabel(props.value)" :tone="props.row.quantity > 0 ? 'success' : 'warning'" /></q-td>
      </template>
      <template #body-cell-bucket="props">
        <q-td :props="props"><StatusBadge v-bind="bucketBadge(props.value)" /></q-td>
      </template>
      <template #body-cell-quantity="props">
        <q-td :props="props">
          <span :class="['tw-font-semibold tw-tabular-nums', props.value > 0 ? 'tw-text-emerald-600' : 'tw-text-red-600']">
            {{ props.value > 0 ? '+' : '' }}{{ props.value }}
          </span>
        </q-td>
      </template>
      <template #body-cell-note="props">
        <q-td :props="props" class="tw-max-w-[280px] tw-truncate">{{ props.value || '—' }}</q-td>
      </template>
    </ServerTable>
  </q-page>
</template>

<script>
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { BUCKETS, MOVEMENT_TYPES, badge } from './bundleStatus'
import { formatDateTime } from '@/utils/format'

export default {
  name: 'StockMovementsPage',
  components: { PageHeader, ServerTable, StatusBadge },
  data () {
    return {
      columns: [
        { name: 'created_at', label: 'When', field: 'created_at', align: 'left', sortable: true, format: v => formatDateTime(v) },
        { name: 'bundle', label: 'Bundle', field: 'bundle_code', align: 'left', sortable: true },
        { name: 'movement_type', label: 'What', field: 'movement_type', align: 'left', exportValue: r => MOVEMENT_TYPES[r.movement_type] || r.movement_type },
        { name: 'bucket', label: 'Stock', field: 'bucket', align: 'left', exportValue: r => (BUCKETS[r.bucket] || [r.bucket])[0] },
        { name: 'product', label: 'Product', field: 'product_name', align: 'left', classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'quantity', label: 'Pieces', field: 'quantity', align: 'right', sortable: true },
        { name: 'balance_after', label: 'Balance', field: 'balance_after', align: 'right' },
        { name: 'user', label: 'By', field: r => r.user || 'System', align: 'left' },
        { name: 'note', label: 'Note', field: 'note', align: 'left' }
      ],
      filters: [
        { name: 'movement_type', label: 'What', options: Object.entries(MOVEMENT_TYPES).map(([value, label]) => ({ label, value })) },
        { name: 'bucket', label: 'Stock', options: Object.entries(BUCKETS).map(([value, [label]]) => ({ label, value })) },
        { name: 'product_id', label: 'Product', type: 'remote', endpoint: '/products', optionLabel: p => `${p.name} (${p.sku})` },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
    }
  },
  methods: {
    movementLabel (t) { return MOVEMENT_TYPES[t] || t },
    bucketBadge (b) { return badge(BUCKETS, b) }
  }
}
</script>
