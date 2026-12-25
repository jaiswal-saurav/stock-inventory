<template>
  <q-table flat class="si-table" :rows="rows" :columns="columns" row-key="id" hide-pagination :pagination="{ rowsPerPage: 0 }"
           no-data-label="No adjustments.">
    <template #body-cell-number="props">
      <q-td :props="props">
        <div class="tw-font-mono tw-font-semibold tw-text-slate-900">{{ props.value }}</div>
        <div class="tw-text-xs si-muted">{{ formatDateTime(props.row.requested_at) }} · {{ props.row.requested_by || '—' }}</div>
      </q-td>
    </template>
    <template #body-cell-action="props">
      <q-td :props="props">
        <div class="tw-font-medium tw-text-slate-800">{{ props.row.action_label }} · {{ props.row.pieces }} pcs</div>
        <div class="tw-text-xs si-muted tw-truncate tw-max-w-[260px]">
          <span v-if="showBundle" class="tw-font-mono">{{ props.row.bundle.code }} · </span>{{ props.row.reason }}
        </div>
      </q-td>
    </template>
    <template #body-cell-status="props">
      <q-td :props="props">
        <StatusBadge v-bind="statusBadge(props.value)" />
        <div v-if="props.row.debit_amount" class="tw-text-xs si-muted tw-mt-0.5">Debit note {{ formatINR(props.row.debit_amount) }}</div>
        <div v-if="props.row.decision_note" class="tw-text-xs si-muted tw-mt-0.5 tw-truncate tw-max-w-[200px]">{{ props.row.decision_note }}</div>
      </q-td>
    </template>
    <template #body-cell-actions="props">
      <q-td :props="props" auto-width>
        <div v-if="props.row.status === 'pending'" class="tw-flex tw-gap-1 tw-justify-end">
          <q-btn v-if="canApprove(props.row)" flat dense round icon="check_circle" color="positive" @click="approveAdjustment(props.row)">
            <q-tooltip>Approve</q-tooltip>
          </q-btn>
          <q-btn v-if="canApprove(props.row)" flat dense round icon="cancel" color="negative" @click="rejectAdjustment(props.row)">
            <q-tooltip>Reject</q-tooltip>
          </q-btn>
          <q-btn v-if="canCancel(props.row)" flat dense round icon="undo" class="tw-text-slate-500" @click="cancelAdjustment(props.row)">
            <q-tooltip>Cancel request</q-tooltip>
          </q-btn>
        </div>
      </q-td>
    </template>
  </q-table>
</template>

<script>
import StatusBadge from '@/components/StatusBadge.vue'
import adjustmentDecisions from './adjustmentDecisions'
import { ADJUSTMENT_STATUS, badge } from './bundleStatus'
import { formatDateTime, formatINR } from '@/utils/format'

/** Compact adjustment list with approve / reject / cancel, for the bundle and stock count pages. */
export default {
  name: 'AdjustmentList',
  components: { StatusBadge },
  mixins: [adjustmentDecisions],
  props: {
    rows: { type: Array, required: true },
    showBundle: { type: Boolean, default: true }
  },
  emits: ['changed'],
  data () {
    return {
      columns: [
        { name: 'number', label: 'Request', field: 'number', align: 'left' },
        { name: 'action', label: 'Change', field: 'action', align: 'left' },
        { name: 'status', label: 'Status', field: 'status', align: 'left' },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },
  methods: {
    formatDateTime,
    formatINR,
    statusBadge (s) { return badge(ADJUSTMENT_STATUS, s) },
    onAdjustmentDecided () { this.$emit('changed') }
  }
}
</script>
