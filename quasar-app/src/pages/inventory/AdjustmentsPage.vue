<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Damaged, quarantined, written-off, returned and found pieces. Requests change stock only once approved.">
      <template #actions>
        <q-btn v-if="authStore.can('inventory.adjust')" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="tune"
               label="New adjustment" @click="adjustOpen = true" />
      </template>
    </PageHeader>

    <ServerTable ref="table" endpoint="/inventory/adjustments" :columns="columns" :filters="filters" default-sort="created_at" default-descending
                 search-placeholder="Search ADJ number, bundle, product, reason" empty-icon="tune"
                 empty-title="No adjustments" empty-text="Mark damaged pieces, write off losses or return goods to a supplier.">
      <template #body-cell-number="props">
        <q-td :props="props">
          <div class="tw-font-mono tw-font-semibold tw-text-slate-900">{{ props.row.number }}</div>
          <div class="tw-text-xs si-muted">{{ formatDateTime(props.row.requested_at) }}</div>
        </q-td>
      </template>
      <template #body-cell-bundle="props">
        <q-td :props="props">
          <router-link :to="{ name: 'bundle-detail', params: { id: props.row.bundle.id } }"
                       class="tw-font-mono tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.bundle.code }}</router-link>
          <div class="tw-text-xs si-muted tw-truncate tw-max-w-[200px]">{{ props.row.product.name }}</div>
        </q-td>
      </template>
      <template #body-cell-action="props">
        <q-td :props="props">
          <div class="tw-font-medium tw-text-slate-800">{{ props.row.action_label }}</div>
          <div class="tw-text-xs si-muted">
            <span v-if="props.row.from_bucket">{{ bucketLabel(props.row.from_bucket) }} → </span>{{ bucketLabel(props.row.to_bucket) }}
            <span v-if="props.row.stock_count_id"> · from a stock count</span>
          </div>
        </q-td>
      </template>
      <template #body-cell-pieces="props">
        <q-td :props="props">
          <span class="tw-font-semibold tw-tabular-nums">{{ props.value }}</span>
          <div v-if="props.row.debit_amount || props.row.debit_amount_preview" class="tw-text-xs si-muted">
            Debit {{ formatINR(props.row.debit_amount || props.row.debit_amount_preview) }}
          </div>
        </q-td>
      </template>
      <template #body-cell-reason="props">
        <q-td :props="props" class="tw-max-w-[220px]">
          <div class="tw-truncate">{{ props.value }}</div>
          <div class="tw-text-xs si-muted">by {{ props.row.requested_by || '—' }}</div>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props">
          <StatusBadge v-bind="statusBadge(props.value)" />
          <div v-if="props.row.decided_by" class="tw-text-xs si-muted tw-mt-0.5 tw-truncate tw-max-w-[200px]">
            {{ props.row.decided_by }}<span v-if="props.row.decision_note">: {{ props.row.decision_note }}</span>
          </div>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <div v-if="props.row.status === 'pending'" class="tw-flex tw-items-center tw-gap-1.5 tw-justify-end">
            <q-btn v-if="canApprove(props.row)" round dense unelevated size="sm" color="positive" icon="check" class="tw-shadow-bevel"
                   @click="approveAdjustment(props.row)"><q-tooltip>Approve</q-tooltip></q-btn>
            <q-btn v-if="canApprove(props.row)" round dense outline size="sm" color="negative" icon="close"
                   @click="rejectAdjustment(props.row)"><q-tooltip>Reject</q-tooltip></q-btn>
            <span v-else-if="isOwnRequest(props.row) && authStore.can('inventory.approve')" class="tw-text-xs si-muted tw-self-center tw-mr-1">
              Needs another approver
            </span>
            <q-btn v-if="canCancel(props.row)" flat dense round icon="undo" class="tw-text-slate-500" @click="cancelAdjustment(props.row)">
              <q-tooltip>Cancel request</q-tooltip>
            </q-btn>
          </div>
        </q-td>
      </template>
    </ServerTable>

    <AdjustStockDialog v-model="adjustOpen" @done="onAdjustmentDecided" />
  </q-page>
</template>

<script>
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AdjustStockDialog from './AdjustStockDialog.vue'
import adjustmentDecisions from './adjustmentDecisions'
import { ADJUSTMENT_ACTIONS, ADJUSTMENT_STATUS, BUCKETS, badge } from './bundleStatus'
import { formatDateTime, formatINR } from '@/utils/format'

export default {
  name: 'AdjustmentsPage',
  components: { PageHeader, ServerTable, StatusBadge, AdjustStockDialog },
  mixins: [adjustmentDecisions],

  data () {
    return {
      adjustOpen: false,
      columns: [
        { name: 'number', label: 'Request', field: 'number', align: 'left', sortable: true },
        { name: 'bundle', label: 'Bundle', field: r => r.bundle.code, align: 'left' },
        { name: 'action', label: 'Change', field: 'action', align: 'left', exportValue: r => r.action_label },
        { name: 'pieces', label: 'Pieces', field: 'pieces', align: 'right', sortable: true },
        { name: 'reason', label: 'Reason', field: 'reason', align: 'left' },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => ADJUSTMENT_STATUS[r.status][0] },
        { name: 'requested_by', label: 'Requested by', field: 'requested_by', align: 'left', classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'decided_by', label: 'Decided by', field: 'decided_by', align: 'left', classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ],
      filters: [
        { name: 'status', label: 'Status', options: Object.entries(ADJUSTMENT_STATUS).map(([value, [label]]) => ({ label, value })) },
        { name: 'action', label: 'Change', options: Object.entries(ADJUSTMENT_ACTIONS).map(([value, a]) => ({ label: a.label, value })) },
        { name: 'mine', label: 'Requested by', options: [{ label: 'Me', value: 'true' }] },
        { name: 'product_id', label: 'Product', type: 'remote', endpoint: '/products', optionLabel: p => `${p.name} (${p.sku})` }
      ]
    }
  },

  methods: {
    formatDateTime,
    formatINR,
    bucketLabel (b) { return (BUCKETS[b] || [b])[0] },
    statusBadge (s) { return badge(ADJUSTMENT_STATUS, s) },
    onAdjustmentDecided () { this.$refs.table.refresh() }
  }
}
</script>
