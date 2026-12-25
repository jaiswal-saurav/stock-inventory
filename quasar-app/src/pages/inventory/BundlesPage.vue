<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Every physical bundle in the shop, each with its own QR label. Select bundles to print labels.">
      <template #actions>
        <q-btn outline no-caps color="primary" class="si-btn" icon="qr_code_scanner" label="Scan" :to="{ name: 'scan' }" />
        <q-btn v-if="canPrint" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print"
               :label="selected.length ? `Print ${selected.length} label${selected.length === 1 ? '' : 's'}` : 'Print labels'"
               :disable="!printable.length" @click="printSelected">
          <q-tooltip v-if="!selected.length">Tick the bundles to print first</q-tooltip>
        </q-btn>
      </template>
    </PageHeader>

    <ServerTable ref="table" v-model:selected="selected" endpoint="/bundles" :columns="columns" :filters="filters"
                 :selection="canPrint ? 'multiple' : 'none'" default-sort="received_at" default-descending
                 search-placeholder="Search bundle code, product, SKU, design" empty-icon="inventory_2"
                 empty-title="No bundles yet" empty-text="Post a purchase to receive bundles into stock.">
      <template #toolbar-actions>
        <q-btn v-if="selected.length" flat dense no-caps class="si-btn tw-text-slate-600" icon="close"
               :label="`${selected.length} selected`" @click="selected = []" />
      </template>
      <template #body-cell-code="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-3">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-slate-900 tw-text-white tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
              <q-icon name="qr_code_2" size="20px" />
            </div>
            <div>
              <router-link :to="{ name: 'bundle-detail', params: { id: props.row.id } }"
                           class="tw-font-mono tw-font-semibold tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.code }}</router-link>
              <div class="tw-text-xs si-muted tw-font-mono">
                <span v-if="props.row.parent_code">from {{ props.row.parent_code }}</span>
                <span v-else>{{ props.row.purchase_number }}</span>
              </div>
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
      <template #body-cell-print_count="props">
        <q-td :props="props">
          <StatusBadge v-if="props.row.print_count" :label="`Printed${props.row.print_count > 1 ? ' ×' + props.row.print_count : ''}`" tone="neutral" />
          <StatusBadge v-else-if="isOpen(props.row)" label="Not printed" tone="warning" />
          <span v-else class="si-muted">—</span>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props"><StatusBadge :label="statusLabel(props.row.status)" :tone="statusTone(props.row.status)" /></q-td>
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
import { BUNDLE_STATUS } from './bundleStatus'

export default {
  name: 'BundlesPage',
  components: { PageHeader, ServerTable, StatusBadge },
  data () {
    return { selected: [] }
  },
  computed: {
    ...mapStores(useAuthStore),
    canPrint () { return this.authStore.can('qr.print') },
    printable () { return this.selected.filter(this.isOpen) },
    columns () {
      const cols = [
        { name: 'code', label: 'Bundle', field: 'code', align: 'left', sortable: true },
        { name: 'product', label: 'Product', field: r => r.product.name, align: 'left', sortable: true },
        { name: 'pieces_available', label: 'Pieces left', field: 'pieces_available', align: 'right', sortable: true }
      ]
      // Cost is only sent to roles that can see purchases.
      if (this.authStore.can('purchases.view')) {
        cols.push({ name: 'purchase_price_per_bundle', label: 'Cost', field: 'purchase_price_per_bundle', align: 'right', format: formatINR })
      }
      cols.push(
        { name: 'selling_price_per_bundle', label: 'Selling price', field: 'selling_price_per_bundle', align: 'right', sortable: true, format: formatINR },
        { name: 'print_count', label: 'Labels printed', field: 'print_count', align: 'left', sortable: true },
        { name: 'received_at', label: 'Received', field: 'received_at', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => this.statusLabel(r.status) }
      )
      return cols
    },
    filters () {
      const f = [
        { name: 'status', label: 'Status', options: Object.entries(BUNDLE_STATUS).map(([value, [label]]) => ({ label, value })) },
        { name: 'printed', label: 'Label', options: [{ label: 'Not printed', value: 'false' }, { label: 'Printed', value: 'true' }] },
        { name: 'product_id', label: 'Product', type: 'remote', endpoint: '/products', optionLabel: p => `${p.name} (${p.sku})` },
        { name: 'design_qr_id', label: 'Design', type: 'remote', endpoint: '/designs', optionLabel: d => `${d.design_code} · ${d.supplier.name}` }
      ]
      if (this.authStore.can(['suppliers.view', 'purchases.view'])) {
        f.push({ name: 'supplier_id', label: 'Supplier', type: 'remote', endpoint: '/suppliers' })
      }
      if (this.authStore.can('purchases.view')) {
        f.push({ name: 'purchase_id', label: 'Purchase', type: 'remote', endpoint: '/purchases', optionLabel: p => p.number || `Draft #${p.id}`, params: { status: 'posted' } })
      }
      return f
    }
  },
  methods: {
    isOpen (row) { return ['available', 'partially_sold'].includes(row.status) },
    statusLabel (s) { return (BUNDLE_STATUS[s] || [s])[0] },
    statusTone (s) { return (BUNDLE_STATUS[s] || [s, 'neutral'])[1] },
    printSelected () {
      const skipped = this.selected.length - this.printable.length
      if (skipped) this.$q.notify({ type: 'warning', message: `${skipped} closed bundle${skipped === 1 ? '' : 's'} skipped: nothing left to label.` })
      this.$router.push({ name: 'print-labels', query: { ids: this.printable.map(b => b.id).join(',') } })
    }
  }
}
</script>
