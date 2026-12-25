<template>
  <ServerTable ref="table" :endpoint="customerId ? `/customers/${customerId}/bills` : '/customer-bills'" :columns="visibleColumns"
               :filters="filters" default-sort="due_date" :sync-url="!customerId" :export-name="exportName"
               :class="customerId ? 'tw-shadow-none tw-border-0 tw-rounded-none' : ''"
               search-placeholder="Search bill number or customer" empty-icon="request_quote" empty-title="No bills"
               empty-text="Confirmed bills and opening balances appear here.">
    <template #body-cell-number="props">
      <q-td :props="props">
        <router-link v-if="props.row.invoice_id" :to="{ name: 'invoice-detail', params: { id: props.row.invoice_id } }"
                     class="tw-font-mono tw-font-medium tw-text-brand-600 tw-no-underline">{{ props.row.number }}</router-link>
        <span v-else class="tw-font-medium">{{ props.row.number }}</span>
      </q-td>
    </template>
    <template #body-cell-customer="props">
      <q-td :props="props">
        <router-link :to="{ name: 'customer-detail', params: { id: props.row.customer_id } }" class="tw-text-slate-900 tw-no-underline tw-font-medium">
          {{ props.row.customer_name }}
        </router-link>
      </q-td>
    </template>
    <template #body-cell-due_date="props">
      <q-td :props="props">
        {{ formatDate(props.row.due_date) }}
        <div v-if="props.row.overdue_days" class="tw-text-xs tw-text-red-600 tw-font-medium">{{ props.row.overdue_days }} days overdue</div>
      </q-td>
    </template>
    <template #body-cell-status="props">
      <q-td :props="props"><StatusBadge v-bind="badge(BILL_STATUS, props.row.status)" /></q-td>
    </template>
  </ServerTable>
</template>

<script>
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { formatDate, formatINR } from '@/utils/format'
import { badge } from '@/pages/sales/sales'
import { BILL_STATUS } from './receivables'

export default {
  name: 'CustomerBillsTable',
  components: { ServerTable, StatusBadge },
  props: {
    customerId: { type: Number, default: null },
    exportName: { type: String, default: 'Customer bills' }
  },
  data () {
    return {
      BILL_STATUS,
      columns: [
        { name: 'number', label: 'Bill', field: 'number', align: 'left' },
        { name: 'customer', label: 'Customer', field: 'customer_name', align: 'left', sortable: true },
        { name: 'entry_date', label: 'Date', field: 'entry_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'due_date', label: 'Due', field: 'due_date', align: 'left', sortable: true },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true, format: formatINR },
        { name: 'paid', label: 'Paid', field: 'paid', align: 'right', format: formatINR },
        { name: 'outstanding', label: 'Outstanding', field: 'outstanding', align: 'right', sortable: true, format: formatINR, classes: 'tw-font-semibold' },
        { name: 'status', label: 'Status', field: 'status', align: 'left', exportValue: r => BILL_STATUS[r.status][0] }
      ]
    }
  },
  computed: {
    visibleColumns () { return this.customerId ? this.columns.filter(c => c.name !== 'customer') : this.columns },
    filters () {
      const f = [{ name: 'status', label: 'Status', options: [
        { label: 'Unpaid or part paid', value: 'open' }, { label: 'Overdue', value: 'overdue' }, { label: 'Paid', value: 'paid' }] }]
      if (!this.customerId) f.push({ name: 'customer_id', label: 'Customer', type: 'remote', endpoint: '/customers' })
      return f.concat([{ name: 'date_from', label: 'From', type: 'date' }, { name: 'date_to', label: 'To', type: 'date' }])
    }
  },
  methods: {
    formatDate,
    badge,
    refresh () { this.$refs.table.refresh() }
  }
}
</script>
