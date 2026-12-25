<template>
  <ServerTable ref="table" :endpoint="orders ? '/orders' : '/invoices'" :columns="columns" :filters="filters"
               :base-params="baseParams" default-sort="created_at" default-descending
               search-placeholder="Search bill no., customer, phone, LR / tracking no." empty-icon="receipt_long"
               :empty-title="orders ? 'No orders yet' : 'No bills yet'" :empty-text="orders ? 'Confirmed bills show up here.' : 'Start a new bill at the counter.'"
               :export-name="orders ? 'orders' : 'bills'" :sync-url="!customerId">
    <template #body-cell-number="props">
      <q-td :props="props">
        <router-link :to="link(props.row)" class="tw-no-underline">
          <div class="tw-font-mono tw-font-medium" :class="props.row.number ? 'tw-text-brand-700' : 'tw-text-slate-500'">
            {{ props.row.number || `Draft #${props.row.id}` }}
          </div>
        </router-link>
        <div class="tw-text-xs si-muted">{{ DOC_TYPES[props.row.doc_type] }} · {{ formatDate(props.row.invoice_date) }}</div>
      </q-td>
    </template>
    <template #body-cell-customer="props">
      <q-td :props="props">
        <div class="tw-font-medium tw-text-slate-900">{{ props.row.customer ? props.row.customer.name : 'No customer yet' }}</div>
        <div class="tw-text-xs si-muted">{{ props.row.customer && props.row.customer.phone || '' }}</div>
      </q-td>
    </template>
    <template #body-cell-qty="props">
      <q-td :props="props">
        <div class="tw-font-medium">{{ props.row.total_pieces }} pcs</div>
        <div class="tw-text-xs si-muted">{{ props.row.line_count }} bundle{{ props.row.line_count === 1 ? '' : 's' }}</div>
      </q-td>
    </template>
    <template #body-cell-order_status="props">
      <q-td :props="props"><StatusBadge v-bind="badge(ORDER_STATUS, props.row.order_status)" /></q-td>
    </template>
    <template #body-cell-delivery_status="props">
      <q-td :props="props">
        <StatusBadge v-if="props.row.order_status !== 'draft'" v-bind="badge(DELIVERY_STATUS, props.row.delivery_status)" />
        <div v-if="props.row.delivery.transporter || props.row.delivery.tracking_no" class="tw-text-xs si-muted tw-mt-0.5">
          {{ [props.row.delivery.transporter, props.row.delivery.tracking_no].filter(Boolean).join(' · ') }}
        </div>
      </q-td>
    </template>
    <template #body-cell-payment_status="props">
      <q-td :props="props">
        <StatusBadge v-if="!['draft', 'cancelled'].includes(props.row.order_status)" v-bind="badge(PAYMENT_STATUS, props.row.payment_status)" />
      </q-td>
    </template>
    <template #body-cell-actions="props">
      <q-td :props="props" auto-width>
        <q-btn flat round dense :icon="props.row.order_status === 'draft' ? 'edit' : 'visibility'" class="tw-text-slate-500" :to="link(props.row)" />
      </q-td>
    </template>
  </ServerTable>
</template>
<script>
import { formatDate, formatINR } from '@/utils/format'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { DELIVERY_STATUS, DOC_TYPES, ORDER_STATUS, PAYMENT_STATUS, badge, options } from './sales'

export default {
  name: 'InvoiceTable',
  components: { ServerTable, StatusBadge },
  props: {
    orders: { type: Boolean, default: false },
    customerId: { type: Number, default: null } // fixed filter (customer history tab)
  },
  data () {
    return { DOC_TYPES, ORDER_STATUS, DELIVERY_STATUS, PAYMENT_STATUS }
  },
  computed: {
    baseParams () { return this.customerId ? { customer_id: this.customerId } : {} },
    columns () {
      const cols = [
        { name: 'number', label: 'Bill', field: 'number', align: 'left', sortable: true },
        { name: 'customer', label: 'Customer', field: r => r.customer?.name, align: 'left', sortable: true },
        { name: 'qty', label: 'Quantity', field: 'total_pieces', align: 'left' },
        { name: 'total', label: 'Total', field: 'total', align: 'right', sortable: true, format: formatINR, classes: 'tw-font-semibold' },
        { name: 'order_status', label: 'Order', field: r => ORDER_STATUS[r.order_status]?.[0], align: 'left', sortable: true },
        { name: 'delivery_status', label: 'Delivery', field: r => DELIVERY_STATUS[r.delivery_status]?.[0], align: 'left', sortable: true },
        { name: 'payment_status', label: 'Payment', field: r => PAYMENT_STATUS[r.payment_status]?.[0], align: 'left' },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
      return this.customerId ? cols.filter(c => c.name !== 'customer') : cols
    },
    filters () {
      const orderOpts = options(ORDER_STATUS).filter(o => !this.orders || o.value !== 'draft')
      const f = [
        { name: 'order_status', label: 'Order', options: orderOpts },
        { name: 'delivery_status', label: 'Delivery', options: options(DELIVERY_STATUS) },
        { name: 'doc_type', label: 'Type', options: options(DOC_TYPES) },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
      if (!this.customerId) f.splice(3, 0, { name: 'customer_id', label: 'Customer', type: 'remote', endpoint: '/customers' })
      return f
    }
  },
  methods: {
    formatDate,
    badge,
    link (row) {
      return row.order_status === 'draft'
        ? { name: 'bill-edit', params: { id: row.id } }
        : { name: 'invoice-detail', params: { id: row.id } }
    },
    refresh () { this.$refs.table.refresh() }
  }
}
</script>
