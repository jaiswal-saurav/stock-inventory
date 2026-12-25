<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Saree designs, their GST and default bundle prices, with live stock.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="add" label="Add product"
               class="si-btn si-btn-primary" @click="open(null)" />
      </template>
    </PageHeader>

    <ServerTable ref="table" endpoint="/products" :columns="columns" :filters="filters" default-sort="name"
                 search-placeholder="Search name, SKU, design, fabric, HSN" empty-icon="checkroom"
                 empty-title="No products yet" empty-text="Add the designs you buy so they can be used on purchases.">
      <template #body-cell-name="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-3">
            <div class="tw-h-9 tw-w-9 tw-shrink-0 tw-rounded-lg tw-flex tw-items-center tw-justify-center tw-text-white tw-font-semibold tw-text-sm tw-shadow-bevel"
                 :style="{ background: swatch(props.row) }">{{ props.row.name.slice(0, 1).toUpperCase() }}</div>
            <div class="tw-min-w-0">
              <div class="tw-font-medium tw-text-slate-900 tw-truncate">{{ props.row.name }}</div>
              <div class="tw-text-xs si-muted tw-truncate">
                <span class="tw-font-mono">{{ props.row.sku }}</span>
                <span v-if="props.row.design_no"> · Design {{ props.row.design_no }}</span>
                <span v-if="props.row.fabric"> · {{ props.row.fabric }}</span>
              </div>
            </div>
          </div>
        </q-td>
      </template>
      <template #body-cell-category="props">
        <q-td :props="props">{{ props.row.category ? props.row.category.name : '—' }}</q-td>
      </template>
      <template #body-cell-available_pieces="props">
        <q-td :props="props">
          <div class="tw-font-semibold" :class="props.row.available_pieces ? 'tw-text-slate-900' : 'tw-text-slate-400'">
            {{ props.row.available_pieces.toLocaleString('en-IN') }} pcs
          </div>
          <div class="tw-text-xs si-muted">{{ props.row.available_bundles }} bundles</div>
          <StatusBadge v-if="props.row.low_stock" class="tw-mt-1" :label="`Low · alert at ${props.row.reorder_level}`" tone="warning" />
        </q-td>
      </template>
      <template #body-cell-is_active="props">
        <q-td :props="props"><StatusBadge :label="props.row.is_active ? 'Active' : 'Inactive'" :tone="props.row.is_active ? 'success' : 'neutral'" /></q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn v-if="canBundles" flat round dense icon="inventory_2" class="tw-text-slate-500"
                 :to="{ name: 'bundles', query: { product_id: props.row.id } }"><q-tooltip>View bundles</q-tooltip></q-btn>
          <q-btn v-if="canManage" flat round dense icon="edit" class="tw-text-slate-500" @click="open(props.row)"><q-tooltip>Edit</q-tooltip></q-btn>
        </q-td>
      </template>
    </ServerTable>

    <ProductFormDialog v-model="dialog" :product="editing" @saved="$refs.table.refresh()" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ProductFormDialog from './ProductFormDialog.vue'

const SWATCHES = ['#2547ea', '#7c3aed', '#db2777', '#ea580c', '#0d9488', '#ca8a04', '#4f46e5', '#059669']

export default {
  name: 'ProductsPage',
  components: { PageHeader, ServerTable, StatusBadge, ProductFormDialog },
  data () {
    return {
      dialog: false,
      editing: null,
      columns: [
        { name: 'name', label: 'Product', field: 'name', align: 'left', sortable: true },
        { name: 'category', label: 'Category', field: 'category', align: 'left' },
        { name: 'gst_rate', label: 'GST', field: 'gst_rate', align: 'right', sortable: true, format: v => `${Number(v)}%` },
        { name: 'selling_price_per_bundle', label: 'Selling / bundle', field: 'selling_price_per_bundle', align: 'right', sortable: true, format: formatINR },
        { name: 'available_pieces', label: 'In stock', field: 'available_pieces', align: 'right', sortable: true },
        { name: 'reorder_level', label: 'Alert at', field: 'reorder_level', align: 'right', sortable: true, format: v => (v ? `${v} pcs` : '—'), exportValue: r => r.reorder_level || '' },
        { name: 'is_active', label: 'Status', field: 'is_active', align: 'left', sortable: true },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ],
      filters: [
        { name: 'category_id', label: 'Category', type: 'remote', endpoint: '/product-categories' },
        { name: 'stock', label: 'Stock', options: [{ label: 'In stock', value: 'in_stock' }, { label: 'Low stock', value: 'low' }, { label: 'Out of stock', value: 'out_of_stock' }] },
        { name: 'is_active', label: 'Status', options: [{ label: 'Active', value: 'true' }, { label: 'Inactive', value: 'false' }] }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('products.manage') },
    canBundles () { return this.authStore.can('bundles.view') }
  },
  methods: {
    open (row) { this.editing = row; this.dialog = true },
    swatch (row) {
      const c = SWATCHES[row.id % SWATCHES.length]
      return `linear-gradient(135deg, ${c}, ${c}cc)`
    }
  }
}
</script>
