<template>
  <ServerTable ref="table" endpoint="/goods-returns" :base-params="baseParams" :columns="visibleColumns" :filters="filters"
               default-sort="number" default-descending :sync-url="syncUrl" :export-name="exportName"
               :class="embedded ? 'tw-shadow-none tw-border-0 tw-rounded-none' : ''"
               search-placeholder="Search return, credit note, bill, customer" empty-icon="assignment_return"
               empty-title="No returns" empty-text="Goods returned by customers are recorded from the bill.">
    <template #body-cell-number="props">
      <q-td :props="props">
        <router-link :to="{ name: 'goods-return-detail', params: { id: props.row.id } }" class="tw-font-mono tw-font-medium tw-text-brand-600 tw-no-underline">
          {{ props.row.number }}
        </router-link>
        <div v-if="props.row.credit_note_no" class="tw-text-xs si-muted tw-font-mono">{{ props.row.credit_note_no }}</div>
      </q-td>
    </template>
    <template #body-cell-invoice="props">
      <q-td :props="props">
        <router-link :to="{ name: 'invoice-detail', params: { id: props.row.invoice.id } }" class="tw-font-mono tw-text-slate-700 tw-no-underline">
          {{ props.row.invoice.number }}
        </router-link>
      </q-td>
    </template>
    <template #body-cell-customer="props">
      <q-td :props="props">
        <router-link :to="{ name: 'customer-detail', params: { id: props.row.customer.id } }" class="tw-text-slate-900 tw-no-underline tw-font-medium">
          {{ props.row.customer.name }}
        </router-link>
      </q-td>
    </template>
    <template #body-cell-status="props">
      <q-td :props="props">
        <StatusBadge v-bind="badge(RETURN_STATUS, props.row.status)" />
        <div v-if="props.row.status === 'draft'" class="tw-text-xs tw-mt-0.5" :class="props.row.pending_inspection ? 'tw-text-amber-700' : 'tw-text-emerald-700'">
          {{ props.row.pending_inspection ? `${props.row.pending_inspection} to inspect` : 'Ready to approve' }}
        </div>
      </q-td>
    </template>
  </ServerTable>
</template>

<script>
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { formatDate, formatINR } from '@/utils/format'
import { badge, options } from '@/pages/sales/sales'
import { RETURN_STATUS } from '@/pages/receivables/receivables'

export default {
  name: 'ReturnsTable',
  components: { ServerTable, StatusBadge },
  props: {
    customerId: { type: Number, default: null },
    invoiceId: { type: Number, default: null },
    syncUrl: { type: Boolean, default: false },
    exportName: { type: String, default: 'Goods returns' }
  },
  data () {
    return {
      RETURN_STATUS,
      columns: [
        { name: 'number', label: 'Return', field: 'number', align: 'left', sortable: true },
        { name: 'return_date', label: 'Date', field: 'return_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'invoice', label: 'Bill', field: r => r.invoice.number, align: 'left' },
        { name: 'customer', label: 'Customer', field: r => r.customer.name, align: 'left', sortable: true },
        { name: 'pieces', label: 'Pieces', field: 'pieces', align: 'right' },
        { name: 'reason', label: 'Reason', field: 'reason', align: 'left', classes: 'tw-max-w-[220px] tw-truncate' },
        { name: 'total', label: 'Value', field: 'total', align: 'right', sortable: true, format: formatINR, classes: 'tw-font-semibold' },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => RETURN_STATUS[r.status][0] }
      ]
    }
  },
  computed: {
    embedded () { return !!(this.customerId || this.invoiceId) },
    baseParams () {
      const p = {}
      if (this.customerId) p.customer_id = this.customerId
      if (this.invoiceId) p.invoice_id = this.invoiceId
      return p
    },
    visibleColumns () {
      return this.columns.filter(c => !(this.customerId && c.name === 'customer') && !(this.invoiceId && c.name === 'invoice'))
    },
    filters () {
      const f = [
        { name: 'status', label: 'Status', options: options(RETURN_STATUS) },
        { name: 'pending_inspection', label: 'Inspection', options: [{ label: 'Waiting for inspection', value: 'true' }, { label: 'Inspected', value: 'false' }] }
      ]
      if (!this.embedded) f.push({ name: 'customer_id', label: 'Customer', type: 'remote', endpoint: '/customers' })
      return f.concat([{ name: 'date_from', label: 'From', type: 'date' }, { name: 'date_to', label: 'To', type: 'date' }])
    }
  },
  methods: {
    badge,
    refresh () { this.$refs.table.refresh() }
  }
}
</script>
