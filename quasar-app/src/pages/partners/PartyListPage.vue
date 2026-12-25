<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader :subtitle="SUBTITLES[kind]">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="add" :label="`Add ${kind}`"
               class="si-btn si-btn-primary" @click="open(null)" />
      </template>
    </PageHeader>

    <ServerTable ref="table" :endpoint="`/${kind}s`" :columns="columns" :filters="filters" default-sort="name"
                 search-placeholder="Search name, code, phone, GSTIN, city" :empty-icon="ICONS[kind]"
                 :empty-title="`No ${kind}s yet`" :empty-text="`Add your first ${kind} to get started.`">
      <template #body-cell-name="props">
        <q-td :props="props">
          <router-link :to="{ name: `${kind}-detail`, params: { id: props.row.id } }"
                       class="tw-flex tw-items-center tw-gap-3 tw-no-underline">
            <UserAvatar :name="props.row.name" :size="36" />
            <div class="tw-min-w-0">
              <div class="tw-font-medium tw-text-slate-900 tw-truncate">{{ props.row.name }}</div>
              <div class="tw-text-xs si-muted tw-truncate">
                <span class="tw-font-mono">{{ props.row.code }}</span>
                <span v-if="props.row.contact_person"> · {{ props.row.contact_person }}</span>
              </div>
            </div>
          </router-link>
        </q-td>
      </template>
      <template #body-cell-gstin="props">
        <q-td :props="props">
          <div class="tw-font-mono tw-text-xs">{{ props.row.gstin || '—' }}</div>
          <div class="tw-text-xs si-muted">{{ props.row.state || 'State not set' }}</div>
        </q-td>
      </template>
      <template #body-cell-balance="props">
        <q-td :props="props">
          <span class="tw-font-semibold" :class="Number(props.row.balance) > 0 ? 'tw-text-amber-700' : 'tw-text-slate-500'">
            {{ formatINR(props.row.balance) }}
          </span>
        </q-td>
      </template>
      <template #body-cell-is_active="props">
        <q-td :props="props"><StatusBadge :label="props.row.is_active ? 'Active' : 'Inactive'" :tone="props.row.is_active ? 'success' : 'neutral'" /></q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn flat round dense icon="receipt_long" class="tw-text-slate-500"
                 :to="{ name: `${kind}-detail`, params: { id: props.row.id } }"><q-tooltip>{{ kind === 'customer' ? 'Purchase history' : 'Account & history' }}</q-tooltip></q-btn>
          <q-btn v-if="canManage" flat round dense icon="edit" class="tw-text-slate-500" @click="open(props.row)"><q-tooltip>Edit</q-tooltip></q-btn>
        </q-td>
      </template>
    </ServerTable>

    <PartyFormDialog v-model="dialog" :kind="kind" :party="editing" @saved="$refs.table.refresh()" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import PartyFormDialog from './PartyFormDialog.vue'

const SUBTITLES = {
  supplier: 'Mills and wholesalers you buy from, with what you owe each.',
  customer: 'Retailers and shops you sell to.',
  agent: 'Agents (brokers) you buy through, their commission % and the commission you owe them.'
}
const ICONS = { supplier: 'factory', customer: 'storefront', agent: 'handshake' }
const LABELS = { supplier: 'Supplier', customer: 'Customer', agent: 'Agent' }

export default {
  name: 'PartyListPage',
  components: { PageHeader, ServerTable, StatusBadge, UserAvatar, PartyFormDialog },
  props: { kind: { type: String, required: true } },
  data () {
    return { dialog: false, editing: null, SUBTITLES, ICONS }
  },
  computed: {
    ...mapStores(useAuthStore),
    // Agents share the supplier permissions.
    canManage () { return this.authStore.can(this.kind === 'customer' ? 'customers.manage' : 'suppliers.manage') },
    // Amounts owed are shown only to roles with supplier ledger access (the API omits them otherwise).
    showBalance () { return this.kind !== 'customer' && this.authStore.can('supplier_ledger.view') },
    columns () {
      const cols = [
        { name: 'name', label: LABELS[this.kind], field: 'name', align: 'left', sortable: true },
        { name: 'phone', label: 'Phone', field: 'phone', align: 'left', format: v => v || '—' },
        { name: 'city', label: 'City', field: 'city', align: 'left', sortable: true, format: v => v || '—' },
        { name: 'gstin', label: 'GSTIN / state', field: 'gstin', align: 'left' }
      ]
      if (this.kind === 'agent') cols.push({ name: 'commission_percent', label: 'Commission', field: 'commission_percent', align: 'right', format: v => `${Number(v)}%` })
      if (this.showBalance) cols.push({ name: 'balance', label: this.kind === 'agent' ? 'Commission due' : 'We owe', field: 'balance', align: 'right', sortable: true })
      if (this.kind === 'customer') cols.push({ name: 'credit_limit', label: 'Credit limit', field: 'credit_limit', align: 'right', format: v => (v ? formatINR(v) : '—') })
      cols.push({ name: 'is_active', label: 'Status', field: 'is_active', align: 'left', sortable: true })
      cols.push({ name: 'actions', label: '', field: 'id', align: 'right' })
      return cols
    },
    filters () {
      const f = [{ name: 'is_active', label: 'Status', options: [{ label: 'Active', value: 'true' }, { label: 'Inactive', value: 'false' }] }]
      if (this.showBalance) f.push({ name: 'has_balance', label: 'Balance', options: [{ label: 'Amount due', value: 'true' }, { label: 'Settled', value: 'false' }] })
      return f
    }
  },
  methods: {
    formatINR,
    open (row) { this.editing = row; this.dialog = true }
  }
}
</script>
