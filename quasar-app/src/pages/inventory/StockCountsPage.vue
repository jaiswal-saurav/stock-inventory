<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Count the pieces on the shelf, bundle by bundle. Differences become adjustments for approval.">
      <template #actions>
        <q-btn v-if="authStore.can('inventory.adjust')" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="fact_check"
               label="Start a count" @click="startOpen = true" />
      </template>
    </PageHeader>

    <ServerTable endpoint="/inventory/counts" :columns="columns" :filters="filters" default-sort="created_at" default-descending
                 search-placeholder="Search SC number or note" empty-icon="fact_check"
                 empty-title="No stock counts yet" empty-text="Start a count for the whole shop, one category or one product.">
      <template #body-cell-number="props">
        <q-td :props="props">
          <router-link :to="{ name: 'stock-count-detail', params: { id: props.row.id } }"
                       class="tw-font-mono tw-font-semibold tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.row.number }}</router-link>
          <div v-if="props.row.note" class="tw-text-xs si-muted tw-truncate tw-max-w-[240px]">{{ props.row.note }}</div>
        </q-td>
      </template>
      <template #body-cell-differences="props">
        <q-td :props="props">
          <StatusBadge v-if="props.value" :label="`${props.value} different`" tone="warning" />
          <span v-else-if="props.row.counted_bundles" class="tw-text-emerald-700 tw-text-sm">All match</span>
          <span v-else class="si-muted">—</span>
        </q-td>
      </template>
      <template #body-cell-status="props">
        <q-td :props="props"><StatusBadge v-bind="statusBadge(props.value)" /></q-td>
      </template>
    </ServerTable>

    <FormDialog v-model="startOpen" title="Start a stock count" icon="fact_check" submit-label="Start counting" :saving="saving"
                subtitle="Only one count can be open at a time." @open="resetStart" @submit="start">
      <div class="tw-grid tw-gap-4">
        <q-option-group v-model="scope" inline :options="[
          { label: 'Whole shop', value: 'all' }, { label: 'One category', value: 'category' }, { label: 'One product', value: 'product' }]" />
        <RemoteSelect v-if="scope === 'category'" v-model="categoryId" endpoint="/categories" label="Category *"
                      :error="!!errors.category_id" :error-message="errors.category_id" />
        <RemoteSelect v-if="scope === 'product'" v-model="productId" endpoint="/products" label="Product *"
                      :option-label="p => `${p.name} (${p.sku})`" :error="!!errors.product_id" :error-message="errors.product_id" />
        <q-input v-model="note" class="si-field" outlined dense label="Note (optional)" maxlength="255" hint="e.g. Month-end count, Rack B" />
      </div>
    </FormDialog>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import FormDialog from '@/components/FormDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { COUNT_STATUS, badge } from './bundleStatus'
import { formatDateTime } from '@/utils/format'

export default {
  name: 'StockCountsPage',
  components: { FormDialog, PageHeader, RemoteSelect, ServerTable, StatusBadge },

  data () {
    return {
      startOpen: false,
      saving: false,
      scope: 'all',
      categoryId: null,
      productId: null,
      note: '',
      errors: {},
      columns: [
        { name: 'number', label: 'Count', field: 'number', align: 'left', sortable: true },
        { name: 'started_at', label: 'Started', field: r => `${formatDateTime(r.started_at)} · ${r.started_by || ''}`, align: 'left' },
        { name: 'counted_bundles', label: 'Bundles counted', field: 'counted_bundles', align: 'right' },
        { name: 'differences', label: 'Differences', field: 'differences', align: 'left', exportValue: r => r.differences },
        { name: 'finished_at', label: 'Closed', field: r => r.finished_at ? `${formatDateTime(r.finished_at)} · ${r.finished_by || ''}` : '—', align: 'left' },
        { name: 'status', label: 'Status', field: 'status', align: 'left', sortable: true, exportValue: r => COUNT_STATUS[r.status][0] }
      ],
      filters: [
        { name: 'status', label: 'Status', options: Object.entries(COUNT_STATUS).map(([value, [label]]) => ({ label, value })) }
      ]
    }
  },

  computed: { ...mapStores(useAuthStore) },

  methods: {
    statusBadge (s) { return badge(COUNT_STATUS, s) },
    resetStart () {
      this.scope = 'all'
      this.categoryId = this.productId = null
      this.note = ''
      this.errors = {}
    },
    async start () {
      this.errors = {}
      const body = { note: this.note.trim() || null }
      if (this.scope === 'category') {
        if (!this.categoryId) { this.errors.category_id = 'Choose a category'; return }
        body.category_id = this.categoryId
      }
      if (this.scope === 'product') {
        if (!this.productId) { this.errors.product_id = 'Choose a product'; return }
        body.product_id = this.productId
      }
      this.saving = true
      try {
        const { data } = await api.post('/inventory/counts', body, withIdempotency())
        this.startOpen = false
        this.$router.push({ name: 'stock-count-detail', params: { id: data.data.id } })
      } catch (err) {
        if (err.status === 400 && err.details) this.errors = { ...err.details }
        notifyError(err)
        if (err.status === 409 && err.details?.id) {
          this.startOpen = false
          this.$router.push({ name: 'stock-count-detail', params: { id: err.details.id } })
        }
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
