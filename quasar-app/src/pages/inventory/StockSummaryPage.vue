<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="How many pieces you have of each design, and where they are: on sale, held for invoices or set aside.">
      <template #actions>
        <q-btn v-if="canAdjust" outline no-caps color="primary" class="si-btn" icon="fact_check" label="Stock count" :to="{ name: 'stock-counts' }" />
        <q-btn v-if="canAdjust" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="tune" label="Adjust stock"
               @click="adjustOpen = true" />
      </template>
    </PageHeader>

    <div class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
      <StatCard label="Available to sell" :value="num(b.available)" icon="inventory_2" :loading="loading"
                hint="Pieces on the shelf" :to="{ name: 'bundles', query: { status: 'available' } }" />
      <StatCard label="Reserved" :value="num(b.reserved)" icon="bookmark_added" color="#0ea5e9" shade="#0369a1" :loading="loading"
                hint="Held for confirmed invoices" :to="{ name: 'stock-reservations', query: { status: 'active' } }" />
      <StatCard label="Set aside" :value="num(setAside)" icon="report" color="#f79009" shade="#b54708" :loading="loading"
                :hint="`${num(b.damaged)} damaged · ${num(b.quarantined)} quarantined`" />
      <StatCard v-if="totals.value_at_cost !== undefined" label="Stock value at cost" :value="formatINR(totals.value_at_cost)"
                icon="account_balance_wallet" color="#12b76a" shade="#027a48" :loading="loading" hint="Available + reserved pieces" />
      <StatCard v-else label="Waiting for approval" :value="num(totals.pending_adjustments)" icon="pending_actions"
                color="#7c3aed" shade="#5b21b6" :loading="loading" hint="Stock adjustments" :to="{ name: 'stock-adjustments', query: { status: 'pending' } }" />
    </div>

    <!-- Where every piece went: one bar, one segment per bucket -->
    <div class="si-card tw-p-5 tw-mb-6">
      <div class="tw-flex tw-flex-wrap tw-items-center tw-gap-3">
        <div class="si-section-title">Every piece received</div>
        <div class="tw-text-sm si-muted">{{ num(received) }} pieces bought or found, by where they are now</div>
        <q-space />
        <router-link v-if="totals.pending_adjustments" :to="{ name: 'stock-adjustments', query: { status: 'pending' } }" class="tw-no-underline">
          <StatusBadge :label="`${totals.pending_adjustments} adjustment${totals.pending_adjustments === 1 ? '' : 's'} waiting`" tone="warning" />
        </router-link>
        <q-btn flat dense no-caps class="si-btn" :loading="checking" @click="checkLedger">
          <StatusBadge v-if="reconcile" :label="reconcile.ok ? 'Ledger balanced' : `${reconcile.mismatches.length} mismatch${reconcile.mismatches.length === 1 ? '' : 'es'}`"
                       :tone="reconcile.ok ? 'success' : 'danger'" />
          <q-tooltip>Re-check that every bundle's pieces match its movement history ({{ reconcile ? reconcile.checked_bundles : 0 }} bundles)</q-tooltip>
        </q-btn>
      </div>
      <div class="tw-flex tw-h-3 tw-rounded-full tw-overflow-hidden tw-bg-slate-100 tw-mt-4 tw-shadow-inner">
        <div v-for="s in segments" :key="s.key" :style="{ width: s.pct + '%', background: s.color }">
          <q-tooltip>{{ s.label }}: {{ num(s.value) }} pcs</q-tooltip>
        </div>
      </div>
      <div class="tw-flex tw-flex-wrap tw-gap-x-5 tw-gap-y-2 tw-mt-3 tw-text-xs">
        <div v-for="s in segments" :key="s.key" class="tw-flex tw-items-center tw-gap-1.5">
          <span class="tw-h-2.5 tw-w-2.5 tw-rounded-sm" :style="{ background: s.color }" />
          <span class="si-muted">{{ s.label }}</span>
          <b class="tw-tabular-nums tw-text-slate-700">{{ num(s.value) }}</b>
        </div>
      </div>
      <div v-if="reconcile && !reconcile.ok" class="tw-mt-4 tw-rounded-xl tw-bg-red-50 tw-p-3 tw-text-sm tw-text-red-700">
        Some bundles don't match their movement history. Contact support with these codes:
        <span class="tw-font-mono">{{ reconcile.mismatches.slice(0, 10).map(m => `${m.bundle_code} (${m.bucket})`).join(', ') }}</span>
      </div>
    </div>

    <ServerTable ref="table" endpoint="/inventory/summary" :columns="columns" :filters="filters" row-key="product_id" default-sort="name"
                 search-placeholder="Search product, SKU, design, colour" empty-icon="inventory_2"
                 empty-title="No stock yet" empty-text="Post a purchase to receive bundles into stock.">
      <template #body-cell-name="props">
        <q-td :props="props">
          <router-link :to="{ name: 'bundles', query: { product_id: props.row.product_id } }" class="tw-font-medium tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.name }}</router-link>
          <div class="tw-text-xs si-muted tw-font-mono">{{ props.row.sku }}<span v-if="props.row.design_no"> · {{ props.row.design_no }}</span><span v-if="props.row.color"> · {{ props.row.color }}</span></div>
        </q-td>
      </template>
      <template #body-cell-available="props">
        <q-td :props="props">
          <span :class="['tw-font-semibold tw-tabular-nums', props.value ? 'tw-text-slate-900' : 'tw-text-red-600']">{{ num(props.value) }}</span>
          <div v-if="props.row.low_stock" class="tw-text-xs tw-text-amber-700"><q-icon name="notifications_active" size="12px" /> Low (alert at {{ props.row.reorder_level }})</div>
        </q-td>
      </template>
      <template #body-cell-set_aside="props">
        <q-td :props="props">
          <span v-if="props.row.damaged" class="tw-text-red-600 tw-tabular-nums">{{ props.row.damaged }} dmg</span>
          <span v-if="props.row.damaged && props.row.quarantined" class="si-muted"> · </span>
          <span v-if="props.row.quarantined" class="tw-text-amber-700 tw-tabular-nums">{{ props.row.quarantined }} qtn</span>
          <span v-if="!props.row.damaged && !props.row.quarantined" class="si-muted">—</span>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn flat round dense icon="swap_vert" class="tw-text-slate-500" :to="{ name: 'stock-movements', query: { product_id: props.row.product_id } }">
            <q-tooltip>Movements</q-tooltip>
          </q-btn>
        </q-td>
      </template>
    </ServerTable>

    <AdjustStockDialog v-model="adjustOpen" @done="afterAdjust" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AdjustStockDialog from './AdjustStockDialog.vue'
import { BUCKETS } from './bundleStatus'
import { formatINR } from '@/utils/format'

const COLORS = {
  available: '#3b65f5', reserved: '#0ea5e9', damaged: '#ef4444', quarantined: '#f59e0b',
  sold: '#12b76a', supplier_returned: '#94a3b8', written_off: '#475569'
}

export default {
  name: 'StockSummaryPage',
  components: { PageHeader, ServerTable, StatCard, StatusBadge, AdjustStockDialog },

  data () {
    return { totals: {}, loading: false, reconcile: null, checking: false, adjustOpen: false }
  },

  computed: {
    ...mapStores(useAuthStore),
    canAdjust () { return this.authStore.can('inventory.adjust') },
    b () { return this.totals.buckets || {} },
    setAside () { return this.totals.buckets ? this.b.damaged + this.b.quarantined : undefined },
    // split_out pieces live on in their child bundles, so they're not counted twice.
    received () { return Object.keys(COLORS).reduce((sum, k) => sum + (this.b[k] || 0), 0) },
    segments () {
      const total = this.received || 1
      return Object.entries(COLORS).filter(([k]) => this.b[k])
        .map(([key, color]) => ({ key, color, label: BUCKETS[key][0], value: this.b[key], pct: (this.b[key] / total) * 100 }))
    },
    columns () {
      const cols = [
        { name: 'name', label: 'Product', field: 'name', align: 'left', sortable: true },
        { name: 'bundles', label: 'Open bundles', field: 'bundles', align: 'right', sortable: true },
        { name: 'available', label: 'Available', field: 'available', align: 'right', sortable: true },
        { name: 'reserved', label: 'Reserved', field: 'reserved', align: 'right', sortable: true, format: v => v || '—' },
        { name: 'set_aside', label: 'Set aside', field: 'damaged', align: 'right', exportValue: r => r.damaged + r.quarantined },
        { name: 'sold', label: 'Sold', field: 'sold', align: 'right', sortable: true, format: v => v || '—' }
      ]
      if (this.authStore.can('purchases.view')) {
        cols.push({ name: 'value_at_cost', label: 'Value at cost', field: 'value_at_cost', align: 'right', sortable: true, format: formatINR })
      }
      cols.push({ name: 'actions', label: '', field: 'product_id', align: 'right' })
      return cols
    },
    filters () {
      return [
        { name: 'stock', label: 'Stock', options: [
          { label: 'In stock', value: 'in_stock' }, { label: 'Low stock', value: 'low' }, { label: 'Out of stock', value: 'out_of_stock' }, { label: 'Has set-aside pieces', value: 'set_aside' }] },
        { name: 'category_id', label: 'Category', type: 'remote', endpoint: '/categories' }
      ]
    }
  },

  created () { this.load(); this.checkLedger() },

  methods: {
    formatINR,
    num (v) { return v === undefined || v === null ? '—' : Number(v).toLocaleString('en-IN') },
    async load () {
      this.loading = true
      try {
        this.totals = (await api.get('/inventory/totals')).data.data
      } catch (err) {
        notifyError(err)
      } finally {
        this.loading = false
      }
    },
    afterAdjust () {
      this.load()
      this.$refs.table.refresh()
    },
    async checkLedger () {
      this.checking = true
      try {
        this.reconcile = (await api.get('/inventory/reconcile')).data.data
      } catch (err) {
        notifyError(err)
      } finally {
        this.checking = false
      }
    }
  }
}
</script>
