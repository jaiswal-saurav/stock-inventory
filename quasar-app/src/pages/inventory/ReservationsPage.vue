<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Pieces held for confirmed invoices. Dispatch turns them into sales; cancelling an invoice puts them back on the shelf." />

    <div class="si-card tw-p-4 tw-mb-5 tw-flex tw-items-start tw-gap-3 tw-text-sm">
      <q-icon name="info" size="20px" class="tw-text-brand-500" />
      <div class="si-muted">
        Reservations are created by invoices (billing arrives in Phase 5). Reserved pieces can't be sold to anyone else
        or adjusted, so stock is never promised twice.
      </div>
    </div>

    <ServerTable endpoint="/inventory/reservations" :columns="columns" :filters="filters" default-sort="created_at" default-descending
                 search-placeholder="Search bundle code" empty-icon="bookmark_added"
                 empty-title="No reservations" empty-text="Confirmed invoices will hold their pieces here until dispatch.">
      <template #body-cell-bundle="props">
        <q-td :props="props">
          <router-link :to="{ name: 'bundle-detail', params: { id: props.row.bundle_id } }"
                       class="tw-font-mono tw-font-semibold tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.bundle_code }}</router-link>
          <div class="tw-text-xs si-muted">{{ props.row.product_name }}</div>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props"><StatusBadge v-bind="statusBadge(props.value)" /></q-td>
      </template>
    </ServerTable>
  </q-page>
</template>

<script>
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { RESERVATION_STATUS, badge } from './bundleStatus'
import { formatDateTime } from '@/utils/format'

export default {
  name: 'ReservationsPage',
  components: { PageHeader, ServerTable, StatusBadge },
  data () {
    return {
      columns: [
        { name: 'created_at', label: 'Held since', field: 'created_at', align: 'left', sortable: true, format: v => formatDateTime(v) },
        { name: 'bundle', label: 'Bundle', field: 'bundle_code', align: 'left' },
        { name: 'pieces', label: 'Pieces', field: 'pieces', align: 'right', sortable: true },
        { name: 'reference', label: 'For', field: r => r.reference_type ? `${r.reference_type} #${r.reference_id}` : (r.note || '—'), align: 'left' },
        { name: 'closed_at', label: 'Closed', field: 'closed_at', align: 'left', format: v => formatDateTime(v) },
        { name: 'status', label: 'Status', field: 'status', align: 'left', exportValue: r => RESERVATION_STATUS[r.status][0] }
      ],
      filters: [
        { name: 'status', label: 'Status', options: Object.entries(RESERVATION_STATUS).map(([value, [label]]) => ({ label, value })) }
      ]
    }
  },
  methods: {
    statusBadge (s) { return badge(RESERVATION_STATUS, s) }
  }
}
</script>
