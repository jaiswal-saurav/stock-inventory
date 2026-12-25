<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1500px] tw-mx-auto">
    <div v-if="!customer" class="tw-grid tw-gap-5">
      <q-skeleton height="80px" class="tw-rounded-card" />
      <q-skeleton height="300px" class="tw-rounded-card" />
    </div>
    <template v-else>
      <PageHeader :title="customer.name" :subtitle="subtitle">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Customers" :to="{ name: 'customers' }" />
          <q-btn v-if="canManage" outline no-caps color="primary" class="si-btn" icon="edit" label="Edit" @click="editOpen = true" />
          <q-btn v-if="canLedger" outline no-caps color="primary" class="si-btn" icon="description" label="Statement"
                 :to="{ name: 'print-customer-statement', params: { id } }" />
          <q-btn v-if="canLedger && Number(summary.balance) > 0" outline no-caps class="si-btn si-btn-whatsapp" icon="chat"
                 label="Reminder" @click="remind" />
          <q-btn v-if="canRefund && Number(summary.advance) > 0" outline no-caps color="primary" class="si-btn" icon="currency_exchange"
                 label="Refund" @click="refundOpen = true" />
          <q-btn v-if="canBill && customer.is_active" outline no-caps color="primary" class="si-btn" icon="point_of_sale"
                 label="New bill" :to="{ name: 'bill-new' }" />
          <q-btn v-if="canPay" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="payments"
                 label="Receive payment" @click="payOpen = true" />
        </template>
      </PageHeader>

      <div v-if="canLedger" class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
        <StatCard :label="Number(summary.balance) < 0 ? 'Advance with us' : 'Customer owes'"
                  :value="formatINR(Math.abs(Number(summary.balance || 0)))" :loading="summaryLoading" icon="account_balance_wallet"
                  color="#f79009" shade="#b54708" :hint="balanceHint" />
        <StatCard label="Overdue" :value="formatINR(summary.overdue)" :loading="summaryLoading" icon="schedule"
                  color="#f04438" shade="#b42318"
                  :hint="summary.oldest_due_days ? `Oldest ${summary.oldest_due_days} days past due` : 'Nothing past due'" />
        <StatCard label="Credit limit" :value="summary.credit_limit ? formatINR(summary.credit_limit) : 'No limit'" :loading="summaryLoading"
                  icon="credit_score" color="#7c3aed" shade="#5b21b6" :hint="creditHint" />
        <StatCard label="Received" :value="formatINR(summary.paid)" :loading="summaryLoading" icon="payments"
                  color="#12b76a" shade="#027a48" :hint="lastPaymentHint" />
      </div>

      <div class="si-card tw-overflow-hidden">
        <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary"
                class="tw-px-2 tw-border-b tw-border-slate-200/70 tw-text-slate-600">
          <q-tab v-if="canLedger" name="bills" icon="request_quote" :label="summary.open_bills ? `Bills (${summary.open_bills} open)` : 'Bills'" />
          <q-tab v-if="canLedger" name="ledger" icon="receipt_long" label="Ledger" />
          <q-tab v-if="canInvoices" name="history" icon="shopping_bag" label="Purchase history" />
          <q-tab v-if="canPayments" name="payments" icon="payments" label="Receipts" />
          <q-tab v-if="canReturns" name="returns" icon="assignment_return" label="Returns" />
          <q-tab name="details" icon="info" label="Details" />
        </q-tabs>

        <q-tab-panels v-model="tab" animated keep-alive class="tw-bg-transparent">
          <q-tab-panel v-if="canLedger" name="bills" class="tw-p-0">
            <CustomerBillsTable ref="bills" :customer-id="id" :export-name="`${customer.name} bills`" />
          </q-tab-panel>

          <q-tab-panel v-if="canLedger" name="ledger" class="tw-p-0">
            <ServerTable ref="ledger" :endpoint="`/customers/${id}/ledger`" :export-name="`${customer.name} ledger`" :columns="ledgerColumns"
                         :filters="ledgerFilters" default-sort="entry_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" search-placeholder="Search reference or narration"
                         empty-icon="receipt_long" empty-title="No entries yet" empty-text="Confirmed bills, receipts and credit notes appear here.">
              <template #body-cell-entry_type="props">
                <q-td :props="props"><StatusBadge v-bind="badge(CUSTOMER_ENTRY, props.row.entry_type)" /></q-td>
              </template>
              <template #body-cell-reference_no="props">
                <q-td :props="props">
                  <router-link v-if="props.row.reference_type === 'invoice'" class="tw-font-mono tw-text-brand-600 tw-no-underline"
                               :to="{ name: 'invoice-detail', params: { id: props.row.reference_id } }">{{ props.row.reference_no }}</router-link>
                  <a v-else-if="props.row.reference_type === 'customer_payment'" href="#" class="tw-font-mono tw-text-brand-600 tw-no-underline"
                     @click.prevent="showPayment(props.row.reference_id)">{{ props.row.reference_no }}</a>
                  <router-link v-else-if="props.row.reference_type === 'goods_return'" class="tw-font-mono tw-text-brand-600 tw-no-underline"
                               :to="{ name: 'goods-return-detail', params: { id: props.row.reference_id } }">{{ props.row.reference_no }}</router-link>
                  <span v-else class="tw-font-mono">{{ props.row.reference_no || '—' }}</span>
                  <div class="tw-text-xs si-muted">{{ props.row.narration }}</div>
                </q-td>
              </template>
            </ServerTable>
          </q-tab-panel>

          <q-tab-panel v-if="canInvoices" name="history" class="tw-p-0">
            <InvoiceTable :customer-id="customer.id" />
          </q-tab-panel>

          <q-tab-panel v-if="canPayments" name="payments" class="tw-p-0">
            <ServerTable ref="payments" endpoint="/payments" :base-params="{ customer_id: id }" :columns="paymentColumns"
                         :export-name="`${customer.name} receipts`" default-sort="payment_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" empty-icon="payments" empty-title="No receipts yet">
              <template #body-cell-number="props">
                <q-td :props="props">
                  <a href="#" class="tw-font-mono tw-text-brand-600 tw-no-underline" @click.prevent="showPayment(props.row.id)">{{ props.row.number }}</a>
                </q-td>
              </template>
              <template #body-cell-status="props">
                <q-td :props="props">
                  <StatusBadge :label="props.row.status === 'posted' ? 'Received' : 'Reversed'" :tone="props.row.status === 'posted' ? 'success' : 'danger'" />
                </q-td>
              </template>
            </ServerTable>
          </q-tab-panel>

          <q-tab-panel v-if="canReturns" name="returns" class="tw-p-0">
            <ReturnsTable ref="returns" :customer-id="id" />
          </q-tab-panel>

          <q-tab-panel name="details" class="tw-p-6">
            <dl class="tw-grid sm:tw-grid-cols-2 lg:tw-grid-cols-3 tw-gap-x-8 tw-gap-y-4 tw-m-0">
              <div v-for="d in details" :key="d.label">
                <dt class="si-eyebrow">{{ d.label }}</dt>
                <dd class="tw-m-0 tw-mt-1 tw-text-slate-800">{{ d.value || '—' }}</dd>
              </div>
            </dl>
          </q-tab-panel>
        </q-tab-panels>
      </div>

      <PartyFormDialog v-model="editOpen" kind="customer" :party="customer" @saved="load" />
      <CustomerPaymentDialog v-model="payOpen" :customer="payCustomer" @saved="afterMoney" />
      <RefundDialog v-model="refundOpen" :customer="customer" @saved="afterMoney" />
      <ReceiptDetailDialog v-model="detailOpen" :payment-id="detailId" @changed="afterMoney" />
    </template>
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
import StatusBadge from '@/components/StatusBadge.vue'
import InvoiceTable from '@/pages/sales/InvoiceTable.vue'
import { badge } from '@/pages/sales/sales'
import CustomerBillsTable from '@/pages/receivables/CustomerBillsTable.vue'
import CustomerPaymentDialog from '@/pages/receivables/CustomerPaymentDialog.vue'
import ReceiptDetailDialog from '@/pages/receivables/ReceiptDetailDialog.vue'
import RefundDialog from '@/pages/receivables/RefundDialog.vue'
import ReturnsTable from '@/pages/returns/ReturnsTable.vue'
import { CUSTOMER_ENTRY, reminderText, whatsappLink } from '@/pages/receivables/receivables'
import PartyFormDialog from './PartyFormDialog.vue'

const money = v => (Number(v) ? formatINR(v) : '')

export default {
  name: 'CustomerDetailPage',
  components: { PageHeader, ServerTable, StatCard, StatusBadge, InvoiceTable, PartyFormDialog, CustomerBillsTable,
    CustomerPaymentDialog, ReceiptDetailDialog, RefundDialog, ReturnsTable },
  data () {
    return {
      customer: null,
      summary: {},
      summaryLoading: false,
      tab: 'bills',
      editOpen: false,
      payOpen: false,
      refundOpen: false,
      detailOpen: false,
      detailId: null,
      CUSTOMER_ENTRY,
      ledgerColumns: [
        { name: 'entry_date', label: 'Date', field: 'entry_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'entry_type', label: 'Type', field: 'entry_type', align: 'left', exportValue: r => (CUSTOMER_ENTRY[r.entry_type] || [r.entry_type])[0] },
        { name: 'narration', label: 'Narration', field: 'narration', align: 'left', classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left' },
        { name: 'debit', label: 'Debit (+)', field: 'debit', align: 'right', format: money },
        { name: 'credit', label: 'Credit (−)', field: 'credit', align: 'right', format: money },
        { name: 'running_balance', label: 'Balance', field: 'running_balance', align: 'right', format: formatINR, classes: 'tw-font-semibold' }
      ],
      ledgerFilters: [
        { name: 'entry_type', label: 'Type', options: Object.entries(CUSTOMER_ENTRY).map(([value, [label]]) => ({ label, value })) },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ],
      paymentColumns: [
        { name: 'number', label: 'Receipt', field: 'number', align: 'left', sortable: true, classes: 'tw-font-mono' },
        { name: 'payment_date', label: 'Date', field: 'payment_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'method', label: 'Method', field: r => r.payment_method.name, align: 'left' },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left', format: v => v || '—' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true, format: formatINR },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => (r.status === 'posted' ? 'Received' : 'Reversed') }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    id () { return Number(this.$route.params.id) },
    canManage () { return this.authStore.can('customers.manage') },
    canBill () { return this.authStore.can('invoices.create') },
    canInvoices () { return this.authStore.can('invoices.view') },
    canLedger () { return this.authStore.can('ledger.view') },
    canPayments () { return this.authStore.can('payments.view') },
    canPay () { return this.authStore.can('payments.create') },
    canRefund () { return this.authStore.can('returns.settle') },
    canReturns () { return this.authStore.can('returns.view') },
    payCustomer () { return { ...this.customer, balance: this.summary.balance ?? this.customer.balance } },
    subtitle () { return [this.customer.code, this.customer.city, this.customer.phone].filter(Boolean).join(' · ') },
    balanceHint () {
      const s = this.summary
      if (Number(s.balance) < 0) return 'Paid ahead: used by the next bill'
      if (Number(s.advance)) return `Includes ${formatINR(s.advance)} advance not yet used`
      if (s.open_bills) return `${s.open_bills} open bill${s.open_bills === 1 ? '' : 's'}`
      return 'All bills settled'
    },
    creditHint () {
      const s = this.summary
      if (!s.credit_limit) return 'Bills are not checked'
      return Number(s.credit_available) < 0 ? `Over the limit by ${formatINR(-Number(s.credit_available))}` : `${formatINR(s.credit_available)} available`
    },
    lastPaymentHint () {
      const p = this.summary.last_payment
      return p ? `Last ${formatINR(p.amount)} on ${formatDate(p.date)}` : 'No payment yet'
    },
    details () {
      const c = this.customer
      return [
        { label: 'Contact person', value: c.contact_person },
        { label: 'Phone', value: [c.phone, c.alt_phone].filter(Boolean).join(', ') },
        { label: 'Email', value: c.email },
        { label: 'GSTIN', value: c.gstin },
        { label: 'Address', value: [c.address_line1, c.address_line2, c.city, c.state, c.pincode].filter(Boolean).join(', ') },
        { label: 'Credit limit', value: c.credit_limit ? formatINR(c.credit_limit) : 'No limit' },
        { label: 'Status', value: c.is_active ? 'Active' : 'Inactive' },
        { label: 'Notes', value: c.notes }
      ]
    }
  },
  watch: {
    '$route.params.id' () { if (this.$route.name === 'customer-detail') this.load() }
  },
  created () {
    if (!this.canLedger) this.tab = this.canInvoices ? 'history' : 'details'
    if (this.$route.query.tab) this.tab = this.$route.query.tab
    this.load()
  },
  methods: {
    formatINR,
    badge,
    async load () {
      try {
        const { data } = await api.get(`/customers/${this.id}`)
        this.customer = data.data
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'customers' })
        return
      }
      this.loadSummary()
    },
    async loadSummary () {
      if (!this.canLedger) return
      this.summaryLoading = true
      try {
        this.summary = (await api.get(`/customers/${this.id}/summary`)).data.data
      } catch (err) { notifyError(err) } finally { this.summaryLoading = false }
    },
    showPayment (id) {
      this.detailId = id
      this.detailOpen = true
    },
    afterMoney () {
      this.loadSummary()
      this.$refs.bills?.refresh()
      this.$refs.ledger?.refresh()
      this.$refs.payments?.refresh()
    },
    async remind () {
      try {
        const { data } = await api.get(`/customers/${this.id}/bills`, { params: { status: 'open', sort: 'due_date', order: 'asc', page_size: 50 } })
        const text = reminderText({ business: this.authStore.business?.name || '', customer: this.customer.name,
                                    balance: this.summary.balance, overdue: this.summary.overdue, openBills: data.items })
        window.open(whatsappLink(this.customer.phone, text), '_blank', 'noopener')
      } catch (err) { notifyError(err) }
    }
  }
}
</script>

<style scoped>
.si-btn-whatsapp { color: #128c4a; }
</style>
