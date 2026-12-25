<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <div v-if="!supplier" class="tw-grid tw-gap-5">
      <q-skeleton height="90px" class="tw-rounded-card" />
      <q-skeleton height="400px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="supplier.name" :subtitle="headerLine">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Suppliers" :to="{ name: 'suppliers' }" />
          <q-btn v-if="canEdit" outline no-caps color="primary" class="si-btn" icon="edit" label="Edit" @click="editOpen = true" />
          <q-btn v-if="canLedger" outline no-caps color="primary" class="si-btn" icon="description" label="Statement"
                 :to="{ name: 'print-supplier-statement', params: { id } }" />
          <q-btn v-if="canPay" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="payments"
                 label="Record payment" @click="payOpen = true" />
        </template>
      </PageHeader>

      <div v-if="canLedger" class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
        <StatCard :label="Number(summary.balance) < 0 ? 'Advance paid' : 'We owe'" :value="formatINR(Math.abs(Number(summary.balance || 0)))"
                  :loading="summaryLoading" icon="account_balance"
                  color="#f79009" shade="#b54708" :hint="oweHint" />
        <StatCard label="Purchased" :value="formatINR(summary.purchased)" :loading="summaryLoading" icon="local_shipping"
                  :hint="Number(summary.returned) ? `Posted purchases · ${formatINR(summary.returned)} returned` : 'Posted purchases'" />
        <StatCard label="Paid" :value="formatINR(summary.paid)" :loading="summaryLoading" icon="payments"
                  color="#12b76a" shade="#027a48" hint="Net of reversals" />
        <StatCard label="Opening balance" :value="formatINR(summary.opening)" :loading="summaryLoading" icon="history"
                  color="#7c3aed" shade="#5b21b6" hint="Carried from before" />
      </div>

      <div class="si-card tw-overflow-hidden">
        <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary"
                class="tw-px-2 tw-border-b tw-border-slate-200/70 tw-text-slate-600">
          <q-tab v-if="canLedger" name="bills" icon="request_quote" :label="summary.open_bills ? `Bills (${summary.open_bills} open)` : 'Bills'" />
          <q-tab v-if="canLedger" name="ledger" icon="receipt_long" label="Ledger" />
          <q-tab v-if="canPurchases" name="purchases" icon="local_shipping" label="Purchases" />
          <q-tab v-if="canLedger" name="payments" icon="payments" label="Payments" />
          <q-tab name="details" icon="info" label="Details" />
        </q-tabs>

        <q-tab-panels v-model="tab" animated keep-alive class="tw-bg-transparent">
          <q-tab-panel v-if="canLedger" name="bills" class="tw-p-0">
            <SupplierBillsTable ref="bills" :supplier-id="id" :export-name="`${supplier.name} bills`" />
          </q-tab-panel>

          <q-tab-panel v-if="canLedger" name="ledger" class="tw-p-0">
            <ServerTable ref="ledger" :endpoint="`/suppliers/${id}/ledger`" :export-name="`${supplier.name} ledger`" :columns="ledgerColumns" :filters="ledgerFilters"
                         default-sort="entry_date" default-descending :sync-url="false" class="tw-shadow-none tw-border-0 tw-rounded-none"
                         search-placeholder="Search reference or narration" empty-icon="receipt_long" empty-title="No entries yet"
                         empty-text="Posted purchases and payments appear here.">
              <template #body-cell-entry_type="props">
                <q-td :props="props"><StatusBadge :label="entryLabel(props.row.entry_type)" :tone="entryTone(props.row.entry_type)" /></q-td>
              </template>
              <template #body-cell-reference_no="props">
                <q-td :props="props">
                  <router-link v-if="props.row.reference_type === 'purchase'" class="tw-font-mono tw-text-brand-600 tw-no-underline"
                               :to="{ name: 'purchase-detail', params: { id: props.row.reference_id } }">{{ props.row.reference_no }}</router-link>
                  <span v-else class="tw-font-mono">{{ props.row.reference_no || '—' }}</span>
                  <div class="tw-text-xs si-muted">{{ props.row.narration }}</div>
                </q-td>
              </template>
            </ServerTable>
          </q-tab-panel>

          <q-tab-panel v-if="canPurchases" name="purchases" class="tw-p-0">
            <ServerTable :endpoint="'/purchases'" :base-params="{ supplier_id: id }" :columns="purchaseColumns"
                         default-sort="purchase_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" empty-icon="local_shipping" empty-title="No purchases yet">
              <template #body-cell-number="props">
                <q-td :props="props">
                  <router-link :to="{ name: 'purchase-detail', params: { id: props.row.id } }" class="tw-font-mono tw-text-brand-600 tw-no-underline">
                    {{ props.row.number || `Draft #${props.row.id}` }}
                  </router-link>
                  <div class="tw-text-xs si-muted">{{ props.row.supplier_invoice_no ? `Bill ${props.row.supplier_invoice_no}` : '' }}</div>
                </q-td>
              </template>
              <template #body-cell-status="props">
                <q-td :props="props"><StatusBadge :label="props.row.status" :tone="props.row.status === 'posted' ? 'success' : 'warning'" /></q-td>
              </template>
            </ServerTable>
          </q-tab-panel>

          <q-tab-panel v-if="canLedger" name="payments" class="tw-p-0">
            <ServerTable ref="payments" endpoint="/supplier-payments" :base-params="{ supplier_id: id }" :columns="paymentColumns"
                         :export-name="`${supplier.name} payments`"
                         default-sort="payment_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" empty-icon="payments" empty-title="No payments yet">
              <template #body-cell-number="props">
                <q-td :props="props">
                  <a href="#" class="tw-font-mono tw-text-brand-600 tw-no-underline" @click.prevent="showPayment(props.row.id)">{{ props.row.number }}</a>
                </q-td>
              </template>
              <template #body-cell-status="props">
                <q-td :props="props"><StatusBadge :label="props.row.status === 'posted' ? 'Paid' : 'Reversed'" :tone="props.row.status === 'posted' ? 'success' : 'danger'" /></q-td>
              </template>
            </ServerTable>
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

      <PartyFormDialog v-model="editOpen" kind="supplier" :party="supplier" @saved="load" />
      <SupplierPaymentDialog v-model="payOpen" :supplier="supplier" @saved="afterPayment" />
      <PaymentDetailDialog v-model="detailOpen" :payment-id="detailId" />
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
import PartyFormDialog from './PartyFormDialog.vue'
import SupplierPaymentDialog from '@/pages/accounts/SupplierPaymentDialog.vue'
import PaymentDetailDialog from '@/pages/accounts/PaymentDetailDialog.vue'
import SupplierBillsTable from '@/pages/accounts/SupplierBillsTable.vue'

const ENTRY = {
  opening: ['Opening', 'info'], purchase: ['Purchase', 'warning'],
  payment: ['Payment', 'success'], payment_reversal: ['Reversal', 'danger'],
  supplier_return: ['Goods returned', 'brand']
}
const money = v => (Number(v) ? formatINR(v) : '')

export default {
  name: 'SupplierDetailPage',
  components: { PageHeader, ServerTable, StatCard, StatusBadge, PartyFormDialog, SupplierPaymentDialog, PaymentDetailDialog, SupplierBillsTable },
  data () {
    return {
      supplier: null,
      summary: {},
      summaryLoading: false,
      tab: 'bills',
      detailOpen: false,
      detailId: null,
      editOpen: false,
      payOpen: false,
      ledgerColumns: [
        { name: 'entry_date', label: 'Date', field: 'entry_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'entry_type', label: 'Type', field: 'entry_type', align: 'left', exportValue: r => (ENTRY[r.entry_type] || [r.entry_type])[0] },
        { name: 'narration', label: 'Narration', field: 'narration', align: 'left', classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left' },
        { name: 'credit', label: 'Bill / opening (+)', field: 'credit', align: 'right', format: money },
        { name: 'debit', label: 'Paid (−)', field: 'debit', align: 'right', format: money },
        { name: 'running_balance', label: 'Balance', field: 'running_balance', align: 'right', format: formatINR, classes: 'tw-font-semibold' }
      ],
      ledgerFilters: [
        { name: 'entry_type', label: 'Type', options: Object.entries(ENTRY).map(([value, [label]]) => ({ label, value })) },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ],
      purchaseColumns: [
        { name: 'number', label: 'Purchase', field: 'number', align: 'left', sortable: true },
        { name: 'purchase_date', label: 'Date', field: 'purchase_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'bundle_count', label: 'Bundles', field: 'bundle_count', align: 'right' },
        { name: 'total', label: 'Total', field: 'total', align: 'right', sortable: true, format: formatINR },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true }
      ],
      paymentColumns: [
        { name: 'number', label: 'Payment', field: 'number', align: 'left', sortable: true, classes: 'tw-font-mono' },
        { name: 'payment_date', label: 'Date', field: 'payment_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'method', label: 'Method', field: r => r.payment_method.name, align: 'left' },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left', format: v => v || '—' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true, format: formatINR },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => (r.status === 'posted' ? 'Paid' : 'Reversed') }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    id () { return Number(this.$route.params.id) },
    canLedger () { return this.authStore.can('supplier_ledger.view') },
    canPurchases () { return this.authStore.can('purchases.view') },
    canEdit () { return this.authStore.can('suppliers.manage') },
    canPay () { return this.authStore.can('supplier_payments.create') },
    oweHint () {
      const s = this.summary
      if (Number(s.balance) < 0) return 'Paid ahead: used by the next bill'
      if (Number(s.advance)) return `Advance paid ${formatINR(s.advance)} (used by the next bill)`
      if (s.open_bills) return `${s.open_bills} open bill${s.open_bills === 1 ? '' : 's'} · oldest ${formatDate(s.oldest_open_bill_date)}`
      return 'Current balance payable'
    },
    headerLine () {
      const s = this.supplier
      return [s.code, s.gstin ? `GSTIN ${s.gstin}` : null, s.state, s.phone].filter(Boolean).join(' · ')
    },
    details () {
      const s = this.supplier
      return [
        { label: 'Contact person', value: s.contact_person }, { label: 'Phone', value: [s.phone, s.alt_phone].filter(Boolean).join(', ') },
        { label: 'Email', value: s.email }, { label: 'GSTIN', value: s.gstin },
        { label: 'State', value: s.state ? `${s.state} (${s.state_code})` : '' },
        { label: 'Address', value: [s.address_line1, s.address_line2, s.city, s.pincode].filter(Boolean).join(', ') },
        { label: 'Status', value: s.is_active ? 'Active' : 'Inactive' }, { label: 'Notes', value: s.notes }
      ]
    }
  },
  watch: {
    '$route.params.id' () { if (this.$route.name === 'supplier-detail') this.load() }
  },
  created () {
    if (!this.canLedger) this.tab = this.canPurchases ? 'purchases' : 'details'
    this.load()
  },
  methods: {
    formatINR,
    entryLabel (t) { return (ENTRY[t] || [t])[0] },
    entryTone (t) { return (ENTRY[t] || [t, 'neutral'])[1] },
    async load () {
      try {
        const { data } = await api.get(`/suppliers/${this.id}`)
        this.supplier = data.data
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'suppliers' })
        return
      }
      this.loadSummary()
    },
    async loadSummary () {
      if (!this.canLedger) return
      this.summaryLoading = true
      try {
        const { data } = await api.get(`/suppliers/${this.id}/summary`)
        this.summary = data.data
      } catch (err) { notifyError(err) } finally { this.summaryLoading = false }
    },
    showPayment (id) {
      this.detailId = id
      this.detailOpen = true
    },
    afterPayment () {
      this.load()
      this.$refs.bills?.refresh()
      this.$refs.ledger?.refresh()
      this.$refs.payments?.refresh()
    }
  }
}
</script>
