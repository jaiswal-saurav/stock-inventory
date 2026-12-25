<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Money received from customers, and money refunded to them. Mistakes are reversed, never edited.">
      <template #actions>
        <q-btn v-if="canRefund" outline no-caps color="primary" icon="currency_exchange" label="Refund" class="si-btn" @click="refundOpen = true" />
        <q-btn v-if="canCreate" color="primary" unelevated no-caps icon="payments" label="Receive payment"
               class="si-btn si-btn-primary" @click="payOpen = true" />
      </template>
    </PageHeader>

    <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary" class="tw-mb-4 tw-text-slate-600">
      <q-tab name="receipts" icon="payments" label="Receipts" />
      <q-tab name="refunds" icon="currency_exchange" label="Refunds" />
    </q-tabs>

    <ServerTable v-if="tab === 'receipts'" ref="table" endpoint="/payments" :columns="columns" :filters="filters" default-sort="payment_date"
                 default-descending search-placeholder="Search receipt, reference, customer" empty-icon="payments"
                 empty-title="No receipts yet" empty-text="Receive a payment when a customer pays.">
      <template #body-cell-number="props">
        <q-td :props="props">
          <a href="#" class="tw-font-mono tw-font-medium tw-text-brand-600 tw-no-underline" @click.prevent="show(props.row.id)">{{ props.row.number }}</a>
          <div class="tw-text-xs si-muted">{{ props.row.reference_no ? `Ref ${props.row.reference_no}` : '' }}</div>
        </q-td>
      </template>
      <template #body-cell-customer="props">
        <q-td :props="props">
          <router-link :to="{ name: 'customer-detail', params: { id: props.row.customer.id } }" class="tw-text-slate-900 tw-no-underline tw-font-medium">
            {{ props.row.customer.name }}
          </router-link>
          <div class="tw-text-xs si-muted tw-font-mono">{{ props.row.customer.code }}</div>
        </q-td>
      </template>
      <template #body-cell-amount="props">
        <q-td :props="props">
          <span class="tw-font-semibold" :class="props.row.status === 'reversed' ? 'tw-line-through tw-text-slate-400' : 'tw-text-slate-900'">
            {{ formatINR(props.row.amount) }}
          </span>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props">
          <StatusBadge :label="props.row.status === 'posted' ? 'Received' : 'Reversed'" :tone="props.row.status === 'posted' ? 'success' : 'danger'" />
          <div v-if="props.row.reversal_reason" class="tw-text-xs si-muted tw-mt-0.5 tw-max-w-[220px] tw-truncate" :title="props.row.reversal_reason">
            {{ props.row.reversal_reason }}
          </div>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn flat dense round icon="print" class="tw-text-slate-500" :to="{ name: 'print-receipt', params: { id: props.row.id } }">
            <q-tooltip>Print / share</q-tooltip>
          </q-btn>
          <q-btn v-if="canReverse && props.row.status === 'posted'" flat dense round color="negative" icon="undo"
                 :aria-label="`Reverse ${props.row.number}`" @click="reverse(props.row)">
            <q-tooltip>Reverse</q-tooltip>
          </q-btn>
        </q-td>
      </template>
    </ServerTable>

    <ServerTable v-else ref="refunds" endpoint="/refunds" :columns="refundColumns" :filters="refundFilters" default-sort="refund_date"
                 default-descending search-placeholder="Search refund, customer, reference" empty-icon="currency_exchange"
                 empty-title="No refunds" empty-text="Refunds pay back a customer's advance or the value of returned goods.">
      <template #body-cell-customer="props">
        <q-td :props="props">
          <router-link :to="{ name: 'customer-detail', params: { id: props.row.customer.id } }" class="tw-text-slate-900 tw-no-underline tw-font-medium">
            {{ props.row.customer.name }}
          </router-link>
        </q-td>
      </template>
      <template #body-cell-goods_return="props">
        <q-td :props="props">
          <router-link v-if="props.row.goods_return" :to="{ name: 'goods-return-detail', params: { id: props.row.goods_return.id } }"
                       class="tw-font-mono tw-text-brand-600 tw-no-underline">{{ props.row.goods_return.credit_note_no || props.row.goods_return.number }}</router-link>
          <span v-else class="si-muted">Advance</span>
        </q-td>
      </template>
    </ServerTable>

    <CustomerPaymentDialog v-model="payOpen" @saved="refresh" />
    <RefundDialog v-model="refundOpen" @saved="refresh" />
    <ReceiptDetailDialog v-model="detailOpen" :payment-id="detailId" @changed="refresh" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useLookupsStore } from '@/stores/lookups'
import { notifyError } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import CustomerPaymentDialog from './CustomerPaymentDialog.vue'
import ReceiptDetailDialog from './ReceiptDetailDialog.vue'
import RefundDialog from './RefundDialog.vue'
import { reverseReceipt } from './receivables'

export default {
  name: 'ReceiptsPage',
  components: { PageHeader, ServerTable, StatusBadge, CustomerPaymentDialog, ReceiptDetailDialog, RefundDialog },
  data () {
    return {
      tab: this.$route.query.tab === 'refunds' ? 'refunds' : 'receipts',
      payOpen: false,
      refundOpen: false,
      detailOpen: false,
      detailId: null,
      columns: [
        { name: 'number', label: 'Receipt', field: 'number', align: 'left', sortable: true },
        { name: 'payment_date', label: 'Date', field: 'payment_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'customer', label: 'Customer', field: r => r.customer.name, align: 'left', sortable: true },
        { name: 'method', label: 'Method', field: r => r.payment_method.name, align: 'left' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => (r.status === 'posted' ? 'Received' : 'Reversed') },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ],
      refundColumns: [
        { name: 'number', label: 'Refund', field: 'number', align: 'left', classes: 'tw-font-mono' },
        { name: 'refund_date', label: 'Date', field: 'refund_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'customer', label: 'Customer', field: r => r.customer.name, align: 'left', sortable: true },
        { name: 'goods_return', label: 'Against', field: r => (r.goods_return ? r.goods_return.credit_note_no : 'Advance'), align: 'left' },
        { name: 'method', label: 'Paid by', field: r => r.payment_method.name, align: 'left' },
        { name: 'reference_no', label: 'Reference', field: 'reference_no', align: 'left', format: v => v || '—' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true, format: formatINR, classes: 'tw-font-semibold' }
      ],
      refundFilters: [
        { name: 'customer_id', label: 'Customer', type: 'remote', endpoint: '/customers' },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore, useLookupsStore),
    canCreate () { return this.authStore.can('payments.create') },
    canReverse () { return this.authStore.can('payments.reverse') },
    canRefund () { return this.authStore.can('returns.settle') },
    filters () {
      return [
        { name: 'customer_id', label: 'Customer', type: 'remote', endpoint: '/customers' },
        { name: 'payment_method_id', label: 'Method', options: this.lookupsStore.paymentMethods.map(m => ({ label: m.name, value: m.id })) },
        { name: 'status', label: 'Status', options: [{ label: 'Received', value: 'posted' }, { label: 'Reversed', value: 'reversed' }] },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
    }
  },
  created () {
    this.lookupsStore.fetchPaymentMethods().catch(notifyError)
  },
  methods: {
    formatINR,
    show (id) {
      this.detailId = id
      this.detailOpen = true
    },
    refresh () {
      this.$refs.table?.refresh()
      this.$refs.refunds?.refresh()
    },
    reverse (row) { reverseReceipt(this, row, this.refresh) }
  }
}
</script>
