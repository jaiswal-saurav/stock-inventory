<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Who owes you, how much is past due, and since when. Send a reminder or record a payment from here.">
      <template #actions>
        <q-btn v-if="canPay" color="primary" unelevated no-caps icon="payments" label="Receive payment"
               class="si-btn si-btn-primary" @click="openPay(null)" />
      </template>
    </PageHeader>

    <div class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
      <StatCard label="To collect" :value="formatINR(summary.receivable)" :loading="summaryLoading" icon="account_balance_wallet"
                color="#f79009" shade="#b54708" :hint="`${summary.customers_owing || 0} customers owe you`" />
      <StatCard label="Overdue" :value="formatINR(summary.overdue)" :loading="summaryLoading" icon="schedule"
                color="#f04438" shade="#b42318" hint="Past the due date" />
      <StatCard label="Not yet due" :value="formatINR(notDue)" :loading="summaryLoading" icon="event_available"
                color="#12b76a" shade="#027a48" hint="Within credit days" />
      <StatCard label="Advances held" :value="formatINR(summary.advances)" :loading="summaryLoading" icon="savings"
                color="#7c3aed" shade="#5b21b6" hint="Paid ahead by customers" />
    </div>

    <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary" class="tw-mb-4 tw-text-slate-600">
      <q-tab name="customers" icon="groups" label="By customer" />
      <q-tab name="bills" icon="request_quote" label="By bill" />
    </q-tabs>

    <ServerTable v-if="tab === 'customers'" ref="table" endpoint="/receivables" :columns="columns" :filters="filters"
                 default-sort="overdue" default-descending search-placeholder="Search customer, phone, city"
                 export-name="Outstanding" empty-icon="task_alt" empty-title="Nobody owes you" empty-text="All customer bills are settled.">
      <template #body-cell-name="props">
        <q-td :props="props">
          <router-link :to="{ name: 'customer-detail', params: { id: props.row.customer_id } }" class="tw-text-slate-900 tw-no-underline tw-font-medium">
            {{ props.row.name }}
          </router-link>
          <div class="tw-text-xs si-muted">{{ [props.row.code, props.row.city, props.row.phone].filter(Boolean).join(' · ') }}</div>
        </q-td>
      </template>
      <template #body-cell-balance="props">
        <q-td :props="props">
          <span class="tw-font-semibold tw-tabular-nums" :class="Number(props.row.balance) < 0 ? 'tw-text-violet-700' : 'tw-text-slate-900'">
            {{ Number(props.row.balance) < 0 ? `${formatINR(-Number(props.row.balance))} adv.` : formatINR(props.row.balance) }}
          </span>
          <div v-if="props.row.over_limit" class="tw-text-xs tw-text-red-600">Over limit {{ formatINR(props.row.credit_limit) }}</div>
          <div v-else-if="props.row.credit_limit" class="tw-text-xs si-muted">Limit {{ formatINR(props.row.credit_limit) }}</div>
        </q-td>
      </template>
      <template #body-cell-overdue="props">
        <q-td :props="props">
          <span v-if="Number(props.row.overdue)" class="tw-font-semibold tw-text-red-600 tw-tabular-nums">{{ formatINR(props.row.overdue) }}</span>
          <span v-else class="si-muted">—</span>
          <div v-if="props.row.overdue_days" class="tw-text-xs tw-text-red-600">oldest {{ props.row.overdue_days }} days</div>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn v-if="Number(props.row.balance) > 0" flat dense round icon="chat" class="si-btn-whatsapp" @click="remind(props.row)">
            <q-tooltip>WhatsApp reminder</q-tooltip>
          </q-btn>
          <q-btn flat dense round icon="description" class="tw-text-slate-500"
                 :to="{ name: 'print-customer-statement', params: { id: props.row.customer_id } }">
            <q-tooltip>Statement</q-tooltip>
          </q-btn>
          <q-btn v-if="canPay && Number(props.row.balance) > 0" flat dense round color="primary" icon="payments" @click="openPay(props.row)">
            <q-tooltip>Receive payment</q-tooltip>
          </q-btn>
        </q-td>
      </template>
    </ServerTable>

    <CustomerBillsTable v-else ref="bills" export-name="Customer bills" />

    <CustomerPaymentDialog v-model="payOpen" :customer="payCustomer" @saved="refresh" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatCard from '@/components/StatCard.vue'
import CustomerBillsTable from './CustomerBillsTable.vue'
import CustomerPaymentDialog from './CustomerPaymentDialog.vue'
import { reminderText, whatsappLink } from './receivables'

export default {
  name: 'OutstandingPage',
  components: { PageHeader, ServerTable, StatCard, CustomerBillsTable, CustomerPaymentDialog },
  data () {
    return {
      tab: 'customers',
      summary: {},
      summaryLoading: false,
      payOpen: false,
      payCustomer: null,
      columns: [
        { name: 'name', label: 'Customer', field: 'name', align: 'left', sortable: true },
        { name: 'balance', label: 'Balance', field: 'balance', align: 'right', sortable: true },
        { name: 'overdue', label: 'Overdue', field: 'overdue', align: 'right', sortable: true },
        { name: 'open_bills', label: 'Open bills', field: 'open_bills', align: 'right' },
        { name: 'oldest_due', label: 'Oldest due', field: 'oldest_due_date', align: 'left', sortable: true, format: v => (v ? formatDate(v) : '—') },
        { name: 'last_payment', label: 'Last paid', field: 'last_payment_date', align: 'left', sortable: true, format: v => (v ? formatDate(v) : 'Never') },
        { name: 'actions', label: '', field: 'customer_id', align: 'right' }
      ],
      filters: [
        { name: 'status', label: 'Show', options: [
          { label: 'Owing', value: 'due' }, { label: 'Overdue', value: 'overdue' },
          { label: 'Over credit limit', value: 'over_limit' }, { label: 'Has advance', value: 'advance' }] }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canPay () { return this.authStore.can('payments.create') },
    notDue () { return Math.max(0, Number(this.summary.receivable || 0) - Number(this.summary.overdue || 0)).toFixed(2) }
  },
  watch: {
    // Each tab has its own table; don't carry one tab's search, page or sort into the other.
    tab () { this.$router.replace({ query: {} }).catch(() => {}) }
  },
  created () { this.loadSummary() },
  methods: {
    formatINR,
    async loadSummary () {
      this.summaryLoading = true
      try {
        this.summary = (await api.get('/receivables/summary')).data.data
      } catch (err) { notifyError(err) } finally { this.summaryLoading = false }
    },
    refresh () {
      this.loadSummary()
      this.$refs.table?.refresh()
      this.$refs.bills?.refresh()
    },
    openPay (row) {
      this.payCustomer = row ? { id: row.customer_id, name: row.name, code: row.code, balance: row.balance } : null
      this.payOpen = true
    },
    async remind (row) {
      try {
        const { data } = await api.get(`/customers/${row.customer_id}/bills`, { params: { status: 'open', sort: 'due_date', order: 'asc', page_size: 50 } })
        const text = reminderText({ business: this.authStore.business?.name || '', customer: row.name, balance: row.balance,
                                    overdue: row.overdue, openBills: data.items })
        window.open(whatsappLink(row.phone, text), '_blank', 'noopener')
      } catch (err) { notifyError(err) }
    }
  }
}
</script>

<style scoped>
.si-btn-whatsapp { color: #128c4a; }
</style>
