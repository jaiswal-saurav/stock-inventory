<template>
  <ServerTable ref="table" :endpoint="supplierId ? `/suppliers/${supplierId}/bills` : '/supplier-bills'" :columns="columns"
               :filters="filters" default-sort="entry_date" :sync-url="!supplierId" :export-name="exportName"
               :class="supplierId ? 'tw-shadow-none tw-border-0 tw-rounded-none' : ''"
               :search-placeholder="supplierId ? 'Search purchase or supplier bill no.' : 'Search purchase, bill no. or supplier'"
               empty-icon="request_quote" empty-title="No bills" empty-text="Posted purchases appear here with what is paid and still owed.">
    <template #body-cell-number="props">
      <q-td :props="props">
        <router-link v-if="props.row.purchase_id" :to="{ name: 'purchase-detail', params: { id: props.row.purchase_id } }"
                     class="tw-font-mono tw-font-semibold tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.number }}</router-link>
        <span v-else class="tw-font-medium tw-text-slate-800">{{ props.row.number }}</span>
        <div class="tw-text-xs si-muted">{{ props.row.supplier_invoice_no ? `Bill ${props.row.supplier_invoice_no}` : '' }}</div>
      </q-td>
    </template>
    <template #body-cell-supplier="props">
      <q-td :props="props">
        <router-link :to="{ name: 'supplier-detail', params: { id: props.row.supplier_id } }"
                     class="tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.supplier_name }}</router-link>
      </q-td>
    </template>
    <template #body-cell-paid="props">
      <q-td :props="props">
        <div class="tw-flex tw-items-center tw-gap-2 tw-justify-end">
          <div class="tw-w-16 tw-h-1.5 tw-rounded-full tw-bg-slate-100 tw-overflow-hidden">
            <div class="tw-h-full tw-rounded-full tw-bg-emerald-500" :style="{ width: `${Math.min(100, (Number(props.row.paid) / Number(props.row.amount)) * 100)}%` }" />
          </div>
          <span class="tw-tabular-nums">{{ formatINR(props.value) }}</span>
        </div>
      </q-td>
    </template>
    <template #body-cell-outstanding="props">
      <q-td :props="props">
        <span :class="['tw-font-semibold tw-tabular-nums', Number(props.value) ? 'tw-text-slate-900' : 'tw-text-emerald-700']">{{ formatINR(props.value) }}</span>
      </q-td>
    </template>
    <template #body-cell-age_days="props">
      <q-td :props="props">
        <span v-if="props.row.status === 'paid'" class="si-muted">—</span>
        <StatusBadge v-else :label="`${props.value} day${props.value === 1 ? '' : 's'}`" :tone="ageTone(props.value)" />
      </q-td>
    </template>
    <template #body-cell-status="props">
      <q-td :props="props"><StatusBadge v-bind="statusBadge(props.value)" /></q-td>
    </template>
  </ServerTable>
</template>

<script>
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { formatDate, formatINR } from '@/utils/format'

export const BILL_STATUS = {
  unpaid: ['Unpaid', 'danger'],
  partly_paid: ['Partly paid', 'warning'],
  paid: ['Paid', 'success']
}

/** Bill-wise outstanding: each posted purchase (and opening balance) with what is paid and still owed. */
export default {
  name: 'SupplierBillsTable',
  components: { ServerTable, StatusBadge },
  props: {
    supplierId: { type: Number, default: null },
    exportName: { type: String, default: '' }
  },
  computed: {
    columns () {
      const cols = [
        { name: 'number', label: 'Bill', field: 'number', align: 'left' },
        { name: 'entry_date', label: 'Date', field: 'entry_date', align: 'left', sortable: true, format: v => formatDate(v) }
      ]
      if (!this.supplierId) cols.push({ name: 'supplier', label: 'Supplier', field: 'supplier_name', align: 'left', sortable: true })
      cols.push(
        { name: 'supplier_invoice_no', label: 'Supplier bill no.', field: 'supplier_invoice_no', align: 'left', classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'amount', label: 'Bill amount', field: 'amount', align: 'right', sortable: true, format: formatINR },
        { name: 'paid', label: 'Paid', field: 'paid', align: 'right' },
        { name: 'outstanding', label: 'Outstanding', field: 'outstanding', align: 'right', sortable: true },
        { name: 'age_days', label: 'Age', field: 'age_days', align: 'left', exportValue: r => (r.status === 'paid' ? '' : r.age_days) },
        { name: 'status', label: 'Status', field: 'status', align: 'left', exportValue: r => BILL_STATUS[r.status][0] }
      )
      return cols
    },
    filters () {
      const f = [{ name: 'status', label: 'Status', options: [{ label: 'Open (owed)', value: 'open' }, { label: 'Paid', value: 'paid' }] }]
      if (!this.supplierId) f.push({ name: 'supplier_id', label: 'Supplier', type: 'remote', endpoint: '/suppliers' })
      f.push({ name: 'date_from', label: 'From', type: 'date' }, { name: 'date_to', label: 'To', type: 'date' })
      return f
    }
  },
  methods: {
    formatINR,
    statusBadge (s) { const [label, tone] = BILL_STATUS[s] || [s, 'neutral']; return { label, tone } },
    ageTone (days) { return days > 90 ? 'danger' : days > 30 ? 'warning' : 'neutral' },
    refresh () { return this.$refs.table.refresh() }
  }
}
</script>
