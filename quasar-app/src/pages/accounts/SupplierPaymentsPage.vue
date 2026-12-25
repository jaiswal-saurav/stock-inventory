<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Money paid to suppliers. Each payment reduces what you owe; mistakes are reversed, never edited.">
      <template #actions>
        <q-btn v-if="canCreate" color="primary" unelevated no-caps icon="payments" label="Record payment"
               class="si-btn si-btn-primary" @click="payOpen = true" />
      </template>
    </PageHeader>

    <ServerTable ref="table" endpoint="/supplier-payments" :columns="columns" :filters="filters" default-sort="payment_date"
                 default-descending search-placeholder="Search number, reference, supplier" empty-icon="payments"
                 empty-title="No payments yet" empty-text="Record a payment when you pay a supplier.">
      <template #body-cell-number="props">
        <q-td :props="props">
          <a href="#" class="tw-font-mono tw-font-medium tw-text-brand-600 tw-no-underline" @click.prevent="showPayment(props.row.id)">{{ props.row.number }}</a>
          <div class="tw-text-xs si-muted">{{ props.row.reference_no ? `Ref ${props.row.reference_no}` : '' }}</div>
        </q-td>
      </template>
      <template #body-cell-supplier="props">
        <q-td :props="props">
          <router-link :to="{ name: 'supplier-detail', params: { id: props.row.supplier.id } }" class="tw-text-slate-900 tw-no-underline tw-font-medium">
            {{ props.row.supplier.name }}
          </router-link>
          <div class="tw-text-xs si-muted tw-font-mono">{{ props.row.supplier.code }}</div>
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
          <StatusBadge :label="props.row.status === 'posted' ? 'Paid' : 'Reversed'" :tone="props.row.status === 'posted' ? 'success' : 'danger'" />
          <div v-if="props.row.reversal_reason" class="tw-text-xs si-muted tw-mt-0.5 tw-max-w-[220px] tw-truncate" :title="props.row.reversal_reason">
            {{ props.row.reversal_reason }}
          </div>
        </q-td>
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

    <SupplierPaymentDialog v-model="payOpen" @saved="$refs.table.refresh()" />
    <PaymentDetailDialog v-model="detailOpen" :payment-id="detailId" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import SupplierPaymentDialog from './SupplierPaymentDialog.vue'
import PaymentDetailDialog from './PaymentDetailDialog.vue'

export default {
  name: 'SupplierPaymentsPage',
  components: { PageHeader, ServerTable, StatusBadge, SupplierPaymentDialog, PaymentDetailDialog },
  data () {
    return {
      payOpen: false,
      detailOpen: false,
      detailId: null,
      columns: [
        { name: 'number', label: 'Payment', field: 'number', align: 'left', sortable: true },
        { name: 'payment_date', label: 'Date', field: 'payment_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'supplier', label: 'Supplier', field: r => r.supplier.name, align: 'left', sortable: true },
        { name: 'method', label: 'Method', field: r => r.payment_method.name, align: 'left' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => (r.status === 'posted' ? 'Paid' : 'Reversed') },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore, useLookupsStore),
    canCreate () { return this.authStore.can('supplier_payments.create') },
    canReverse () { return this.authStore.can('supplier_payments.reverse') },
    filters () {
      return [
        { name: 'supplier_id', label: 'Supplier', type: 'remote', endpoint: '/suppliers' },
        { name: 'payment_method_id', label: 'Method', options: this.lookupsStore.paymentMethods.map(m => ({ label: m.name, value: m.id })) },
        { name: 'status', label: 'Status', options: [{ label: 'Paid', value: 'posted' }, { label: 'Reversed', value: 'reversed' }] },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
    }
  },
  created () {
    this.lookupsStore.fetchPaymentMethods().catch(notifyError)
  },
  methods: {
    showPayment (id) {
      this.detailId = id
      this.detailOpen = true
    },
    formatINR,
    reverse (row) {
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Reverse ${row.number}?`,
        message: `${formatINR(row.amount)} to ${row.supplier.name} will be added back to what you owe. Give a reason:`,
        prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Reverse payment', color: 'negative' }
      }).onOk(async reason => {
        try {
          await api.post(`/supplier-payments/${row.id}/reverse`, { reason: reason.trim() }, withIdempotency({}, key))
          this.$q.notify({ type: 'positive', message: `${row.number} reversed` })
          this.$refs.table.refresh()
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
