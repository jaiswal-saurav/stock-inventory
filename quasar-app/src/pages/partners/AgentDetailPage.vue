<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <div v-if="!agent" class="tw-grid tw-gap-5">
      <q-skeleton height="90px" class="tw-rounded-card" />
      <q-skeleton height="400px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="agent.name" :subtitle="headerLine">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Agents" :to="{ name: 'agents' }" />
          <q-btn v-if="canEdit" outline no-caps color="primary" class="si-btn" icon="edit" label="Edit" @click="editOpen = true" />
          <q-btn v-if="canLedger" outline no-caps color="primary" class="si-btn" icon="description" label="Statement"
                 :to="{ name: 'print-agent-statement', params: { id } }" />
          <q-btn v-if="canPay" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="payments"
                 label="Pay commission" @click="payOpen = true" />
        </template>
      </PageHeader>

      <div v-if="canLedger" class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
        <StatCard :label="Number(summary.balance) < 0 ? 'Paid in advance' : 'Commission due'"
                  :value="formatINR(Math.abs(Number(summary.balance || 0)))" :loading="summaryLoading" icon="account_balance"
                  color="#f79009" shade="#b54708" hint="What you owe the agent now" />
        <StatCard label="Commission earned" :value="formatINR(summary.commission)" :loading="summaryLoading" icon="handshake"
                  :hint="`${summary.purchases || 0} purchase${summary.purchases === 1 ? '' : 's'} · ${formatINR(summary.purchase_value)} before GST`" />
        <StatCard label="Paid" :value="formatINR(summary.paid)" :loading="summaryLoading" icon="payments"
                  color="#12b76a" shade="#027a48" hint="Net of reversals" />
        <StatCard label="Commission rate" :value="`${Number(agent.commission_percent)}%`" :loading="summaryLoading" icon="percent"
                  color="#7c3aed" shade="#5b21b6" hint="Default on new purchases" />
      </div>

      <div class="si-card tw-overflow-hidden">
        <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary"
                class="tw-px-2 tw-border-b tw-border-slate-200/70 tw-text-slate-600">
          <q-tab v-if="canLedger" name="ledger" icon="receipt_long" label="Ledger" />
          <q-tab v-if="canPurchases" name="purchases" icon="local_shipping" label="Purchases" />
          <q-tab v-if="canLedger" name="payments" icon="payments" label="Payments" />
          <q-tab name="details" icon="info" label="Details" />
        </q-tabs>

        <q-tab-panels v-model="tab" animated keep-alive class="tw-bg-transparent">
          <q-tab-panel v-if="canLedger" name="ledger" class="tw-p-0">
            <ServerTable ref="ledger" :endpoint="`/agents/${id}/ledger`" :export-name="`${agent.name} ledger`" :columns="ledgerColumns"
                         :filters="ledgerFilters" default-sort="entry_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" search-placeholder="Search reference or narration"
                         empty-icon="receipt_long" empty-title="No entries yet" empty-text="Commission on posted purchases and payments appear here.">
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
            <ServerTable endpoint="/purchases" :base-params="{ agent_id: id }" :columns="purchaseColumns"
                         default-sort="purchase_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" empty-icon="local_shipping" empty-title="No purchases through this agent">
              <template #body-cell-number="props">
                <q-td :props="props">
                  <router-link :to="{ name: 'purchase-detail', params: { id: props.row.id } }" class="tw-font-mono tw-text-brand-600 tw-no-underline">
                    {{ props.row.number || `Draft #${props.row.id}` }}
                  </router-link>
                  <div class="tw-text-xs si-muted">{{ props.row.supplier.name }}</div>
                </q-td>
              </template>
              <template #body-cell-status="props">
                <q-td :props="props"><StatusBadge :label="props.row.status" :tone="props.row.status === 'posted' ? 'success' : 'warning'" /></q-td>
              </template>
            </ServerTable>
          </q-tab-panel>

          <q-tab-panel v-if="canLedger" name="payments" class="tw-p-0">
            <ServerTable ref="payments" endpoint="/agent-payments" :base-params="{ agent_id: id }" :columns="paymentColumns"
                         :export-name="`${agent.name} payments`" default-sort="payment_date" default-descending :sync-url="false"
                         class="tw-shadow-none tw-border-0 tw-rounded-none" empty-icon="payments" empty-title="No payments yet">
              <template #body-cell-amount="props">
                <q-td :props="props">
                  <span class="tw-font-semibold" :class="props.row.status === 'reversed' ? 'tw-line-through tw-text-slate-400' : ''">{{ formatINR(props.row.amount) }}</span>
                  <div v-if="props.row.reversal_reason" class="tw-text-xs tw-text-red-600">{{ props.row.reversal_reason }}</div>
                </q-td>
              </template>
              <template #body-cell-status="props">
                <q-td :props="props"><StatusBadge :label="props.row.status === 'posted' ? 'Paid' : 'Reversed'" :tone="props.row.status === 'posted' ? 'success' : 'danger'" /></q-td>
              </template>
              <template #body-cell-actions="props">
                <q-td :props="props" auto-width>
                  <q-btn v-if="canReverse && props.row.status === 'posted'" flat dense round color="negative" icon="undo"
                         :aria-label="`Reverse ${props.row.number}`" @click="reverse(props.row)">
                    <q-tooltip>Reverse</q-tooltip>
                  </q-btn>
                </q-td>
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

      <PartyFormDialog v-model="editOpen" kind="agent" :party="agent" @saved="load" />
      <AgentPaymentDialog v-if="canPay" v-model="payOpen" :agent="agent" :balance="summary.balance" @saved="refreshAll" />
    </template>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import PartyFormDialog from './PartyFormDialog.vue'
import AgentPaymentDialog from '@/pages/accounts/AgentPaymentDialog.vue'

const ENTRY = {
  opening: ['Opening', 'info'], commission: ['Commission', 'warning'],
  payment: ['Payment', 'success'], payment_reversal: ['Reversal', 'danger']
}
const money = v => (Number(v) ? formatINR(v) : '')

export default {
  name: 'AgentDetailPage',
  components: { PageHeader, ServerTable, StatCard, StatusBadge, PartyFormDialog, AgentPaymentDialog },
  data () {
    return {
      agent: null,
      summary: {},
      summaryLoading: false,
      tab: 'ledger',
      editOpen: false,
      payOpen: false,
      ledgerColumns: [
        { name: 'entry_date', label: 'Date', field: 'entry_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'entry_type', label: 'Type', field: 'entry_type', align: 'left', exportValue: r => (ENTRY[r.entry_type] || [r.entry_type])[0] },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left' },
        { name: 'credit', label: 'Commission (+)', field: 'credit', align: 'right', format: money },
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
        { name: 'subtotal', label: 'Value before GST', field: 'subtotal', align: 'right', format: formatINR },
        { name: 'commission_percent', label: 'Rate', field: 'commission_percent', align: 'right', format: v => `${Number(v)}%` },
        { name: 'commission_amount', label: 'Commission', field: 'commission_amount', align: 'right', format: formatINR },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true }
      ],
      paymentColumns: [
        { name: 'number', label: 'Payment', field: 'number', align: 'left', sortable: true, classes: 'tw-font-mono' },
        { name: 'payment_date', label: 'Date', field: 'payment_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'method', label: 'Method', field: r => r.payment_method.name, align: 'left' },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left', format: v => v || '—' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => (r.status === 'posted' ? 'Paid' : 'Reversed') },
        { name: 'actions', label: '', field: 'id', align: 'right' }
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
    canReverse () { return this.authStore.can('supplier_payments.reverse') },
    headerLine () {
      const a = this.agent
      return [a.code, `${Number(a.commission_percent)}% commission`, a.city, a.phone].filter(Boolean).join(' · ')
    },
    details () {
      const a = this.agent
      return [
        { label: 'Contact person', value: a.contact_person }, { label: 'Phone', value: [a.phone, a.alt_phone].filter(Boolean).join(', ') },
        { label: 'Email', value: a.email }, { label: 'GSTIN', value: a.gstin },
        { label: 'Address', value: [a.address_line1, a.address_line2, a.city, a.pincode].filter(Boolean).join(', ') },
        { label: 'Commission', value: `${Number(a.commission_percent)}% of the purchase value before GST` },
        { label: 'Status', value: a.is_active ? 'Active' : 'Inactive' }, { label: 'Notes', value: a.notes }
      ]
    }
  },
  watch: {
    '$route.params.id' () { if (this.$route.name === 'agent-detail') this.load() }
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
        const { data } = await api.get(`/agents/${this.id}`)
        this.agent = data.data
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'agents' })
        return
      }
      this.loadSummary()
    },
    async loadSummary () {
      if (!this.canLedger) return
      this.summaryLoading = true
      try {
        const { data } = await api.get(`/agents/${this.id}/summary`)
        this.summary = data.data
      } catch (err) { notifyError(err) } finally { this.summaryLoading = false }
    },
    refreshAll () {
      this.loadSummary()
      this.$refs.ledger?.refresh()
      this.$refs.payments?.refresh()
    },
    reverse (row) {
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Reverse ${row.number}?`,
        message: `${formatINR(row.amount)} paid to ${row.agent.name} will be added back to the commission due. Give a reason:`,
        prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Reverse payment', color: 'negative' }
      }).onOk(async reason => {
        try {
          await api.post(`/agent-payments/${row.id}/reverse`, { reason: reason.trim() }, withIdempotency({}, key))
          this.$q.notify({ type: 'positive', message: `${row.number} reversed` })
          this.refreshAll()
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
