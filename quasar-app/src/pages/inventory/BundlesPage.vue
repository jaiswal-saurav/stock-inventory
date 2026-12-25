<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Every physical bundle in the shop. Bundles are created when a purchase is posted; QR labels arrive in Phase 3." />

    <ServerTable ref="table" endpoint="/bundles" :columns="columns" :filters="filters" default-sort="received_at"
                 default-descending search-placeholder="Search bundle code, product, SKU, design" empty-icon="inventory_2"
                 empty-title="No bundles yet" empty-text="Post a purchase to receive bundles into stock.">
      <template #body-cell-code="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-3">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-slate-900 tw-text-white tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
              <q-icon name="qr_code_2" size="20px" />
            </div>
            <div>
              <div class="tw-font-mono tw-font-semibold tw-text-slate-900">{{ props.row.code }}</div>
              <router-link v-if="props.row.purchase_id" :to="{ name: 'purchase-detail', params: { id: props.row.purchase_id } }"
                           class="tw-text-xs tw-text-brand-600 tw-no-underline tw-font-mono">{{ props.row.purchase_number }}</router-link>
            </div>
          </div>
        </q-td>
      </template>
      <template #body-cell-product="props">
        <q-td :props="props">
          <div class="tw-font-medium tw-text-slate-900">{{ props.row.product.name }}</div>
          <div class="tw-text-xs si-muted tw-font-mono">{{ props.row.product.sku }}<span v-if="props.row.product.design_no"> · {{ props.row.product.design_no }}</span></div>
        </q-td>
      </template>
      <template #body-cell-pieces_available="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-2 tw-justify-end">
            <div class="tw-w-16 tw-h-1.5 tw-rounded-full tw-bg-slate-100 tw-overflow-hidden">
              <div class="tw-h-full tw-rounded-full tw-bg-brand-500" :style="{ width: `${(props.row.pieces_available / props.row.pieces_total) * 100}%` }" />
            </div>
            <span class="tw-font-medium tw-tabular-nums">{{ props.row.pieces_available }} / {{ props.row.pieces_total }}</span>
          </div>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props"><StatusBadge :label="statusLabel(props.row.status)" :tone="statusTone(props.row.status)" /></q-td>
      </template>
    </ServerTable>
  </q-page>
</template>

<script>
import { formatDateTime, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'

const STATUS = {
  available: ['Available', 'success'], partially_sold: ['Partly sold', 'info'], sold: ['Sold', 'neutral'],
  split: ['Split', 'brand'], damaged: ['Damaged', 'danger'], written_off: ['Written off', 'danger']
}

export default {
  name: 'BundlesPage',
  components: { PageHeader, ServerTable, StatusBadge },
  data () {
    return {
      columns: [
        { name: 'code', label: 'Bundle', field: 'code', align: 'left', sortable: true },
        { name: 'product', label: 'Product', field: r => r.product.name, align: 'left', sortable: true },
        { name: 'pieces_available', label: 'Pieces left', field: 'pieces_available', align: 'right', sortable: true },
        { name: 'purchase_price_per_bundle', label: 'Cost', field: 'purchase_price_per_bundle', align: 'right', format: formatINR },
        { name: 'selling_price_per_bundle', label: 'Selling price', field: 'selling_price_per_bundle', align: 'right', sortable: true, format: formatINR },
        { name: 'received_at', label: 'Received', field: 'received_at', align: 'left', sortable: true, format: v => formatDateTime(v) },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true }
      ],
      filters: [
        { name: 'status', label: 'Status', options: Object.entries(STATUS).map(([value, [label]]) => ({ label, value })) },
        { name: 'product_id', label: 'Product', type: 'remote', endpoint: '/products', optionLabel: p => `${p.name} (${p.sku})` },
        { name: 'supplier_id', label: 'Supplier', type: 'remote', endpoint: '/suppliers' },
        { name: 'purchase_id', label: 'Purchase', type: 'remote', endpoint: '/purchases', optionLabel: p => p.number || `Draft #${p.id}`, params: { status: 'posted' } }
      ]
    }
  },
  methods: {
    statusLabel (s) { return (STATUS[s] || [s])[0] },
    statusTone (s) { return (STATUS[s] || [s, 'neutral'])[1] }
  }
}
</script>
