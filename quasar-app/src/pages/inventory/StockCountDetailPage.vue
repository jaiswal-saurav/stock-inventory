<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <div v-if="!count" class="tw-grid tw-gap-5">
      <q-skeleton height="90px" class="tw-rounded-card" />
      <q-skeleton height="400px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="count.number" :subtitle="`${count.scope}${count.note ? ' · ' + count.note : ''} · started by ${count.started_by || '—'} ${formatDateTime(count.started_at)}`">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Counts" :to="{ name: 'stock-counts' }" />
          <template v-if="isOpen && canAdjust">
            <q-btn outline no-caps color="negative" class="si-btn" icon="close" label="Cancel count" @click="cancelCount" />
            <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="done_all" label="Finish count"
                   :disable="!count.lines.length" @click="finish" />
          </template>
          <StatusBadge v-else v-bind="statusBadge" />
        </template>
      </PageHeader>

      <div class="tw-grid tw-gap-5 sm:tw-grid-cols-3 tw-mb-6">
        <StatCard label="Bundles counted" :value="count.counted_bundles" icon="fact_check" :hint="`${count.not_counted.length} still to count`" />
        <StatCard label="Differences" :value="count.differences" icon="difference" color="#f79009" shade="#b54708"
                  :hint="diffHint" />
        <StatCard label="Pieces counted" :value="countedPieces" icon="inventory_2" color="#12b76a" shade="#027a48"
                  :hint="`Expected ${expectedPieces} in counted bundles`" />
      </div>

      <!-- Scan & count -->
      <div v-if="isOpen && canAdjust" class="si-card tw-p-5 tw-mb-6">
        <div class="si-section-title">Scan and count</div>
        <div class="tw-text-sm si-muted tw-mt-0.5">Scan a bundle's QR label (or type its code), count the pieces in it, press Enter.</div>
        <div class="tw-flex tw-flex-wrap tw-items-start tw-gap-3 tw-mt-4">
          <q-input ref="lookup" v-model="lookup" class="si-field tw-w-full sm:tw-w-80" outlined dense autofocus :loading="finding"
                   label="Scan QR or bundle code" :error="!!lookupError" :error-message="lookupError" @keydown.enter.prevent="findBundle">
            <template #prepend><q-icon name="qr_code_scanner" class="tw-text-slate-400" /></template>
          </q-input>
          <template v-if="target">
            <div class="tw-rounded-xl tw-bg-brand-50/60 tw-ring-1 tw-ring-brand-200 tw-px-4 tw-py-2">
              <div class="tw-font-mono tw-font-semibold tw-text-slate-900">{{ target.code }}</div>
              <div class="tw-text-xs si-muted">{{ target.product.name }}</div>
            </div>
            <q-input ref="pieces" v-model.number="pieces" class="si-field tw-w-40" outlined dense type="number" :min="0"
                     label="Pieces counted" @keydown.enter.prevent="record" />
            <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="check" label="Save" :loading="saving" @click="record" />
            <q-btn flat no-caps class="si-btn" label="Clear" @click="clearTarget" />
          </template>
        </div>
      </div>

      <div class="tw-grid tw-gap-5 lg:tw-grid-cols-[1fr_340px]">
        <div class="si-card tw-overflow-hidden tw-self-start">
          <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary"
                  class="tw-px-2 tw-border-b tw-border-slate-200/70 tw-text-slate-600">
            <q-tab name="lines" icon="checklist" :label="`Counted (${count.lines.length})`" />
            <q-tab v-if="count.adjustments.length" name="adjustments" icon="tune" :label="`Adjustments (${count.adjustments.length})`" />
          </q-tabs>
          <q-tab-panels v-model="tab" animated class="tw-bg-transparent">
            <q-tab-panel name="lines" class="tw-p-0">
              <q-table flat class="si-table" :rows="count.lines" :columns="lineColumns" row-key="id" hide-pagination
                       :pagination="{ rowsPerPage: 0 }" no-data-label="Nothing counted yet. Scan the first bundle.">
                <template #body-cell-bundle_code="props">
                  <q-td :props="props">
                    <router-link :to="{ name: 'bundle-detail', params: { id: props.row.bundle_id } }"
                                 class="tw-font-mono tw-font-semibold tw-text-slate-900 hover:tw-text-brand-600 tw-no-underline">{{ props.value }}</router-link>
                    <div class="tw-text-xs si-muted tw-truncate tw-max-w-[220px]">{{ props.row.product_name }}</div>
                  </q-td>
                </template>
                <template #body-cell-difference="props">
                  <q-td :props="props">
                    <span v-if="props.value === 0" class="tw-text-emerald-700 tw-text-sm">Match</span>
                    <span v-else :class="['tw-font-semibold tw-tabular-nums', props.value > 0 ? 'tw-text-brand-600' : 'tw-text-red-600']">
                      {{ props.value > 0 ? `+${props.value} found` : `${props.value} missing` }}
                    </span>
                  </q-td>
                </template>
                <template #body-cell-actions="props">
                  <q-td :props="props" auto-width>
                    <template v-if="isOpen && canAdjust">
                      <q-btn flat round dense icon="edit" class="tw-text-slate-500" @click="recount(props.row)"><q-tooltip>Recount</q-tooltip></q-btn>
                      <q-btn flat round dense icon="delete_outline" class="tw-text-slate-500" @click="removeLine(props.row)"><q-tooltip>Remove</q-tooltip></q-btn>
                    </template>
                  </q-td>
                </template>
              </q-table>
            </q-tab-panel>
            <q-tab-panel name="adjustments" class="tw-p-0">
              <AdjustmentList :rows="count.adjustments" @changed="load" />
            </q-tab-panel>
          </q-tab-panels>
        </div>

        <!-- Not counted yet -->
        <aside class="si-card tw-p-5 tw-self-start">
          <div class="tw-flex tw-items-center tw-justify-between">
            <div class="si-section-title">{{ isOpen ? 'Still to count' : 'Not counted' }}</div>
            <StatusBadge :label="String(count.not_counted.length)" :tone="count.not_counted.length ? 'warning' : 'success'" />
          </div>
          <div class="tw-text-xs si-muted tw-mt-1">Bundles in this count with pieces on the shelf. Bundles left uncounted are not adjusted.</div>
          <div class="tw-mt-3 tw-flex tw-flex-col tw-gap-1.5 tw-max-h-[480px] tw-overflow-y-auto">
            <button v-for="b in count.not_counted" :key="b.bundle_id" type="button" :disabled="!isOpen || !canAdjust"
                    class="si-row" @click="pickPending(b)">
              <span class="tw-font-mono tw-font-medium tw-text-slate-800">{{ b.bundle_code }}</span>
              <span class="tw-text-xs si-muted tw-truncate tw-flex-1 tw-text-left">{{ b.product_name }}</span>
            </button>
            <div v-if="!count.not_counted.length" class="tw-text-sm tw-text-emerald-700 tw-py-2">Every bundle has been counted.</div>
          </div>
        </aside>
      </div>
    </template>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AdjustmentList from './AdjustmentList.vue'
import { COUNT_STATUS, badge } from './bundleStatus'
import { formatDateTime } from '@/utils/format'

export default {
  name: 'StockCountDetailPage',
  components: { PageHeader, StatCard, StatusBadge, AdjustmentList },

  data () {
    return {
      count: null,
      tab: 'lines',
      lookup: '',
      lookupError: '',
      finding: false,
      target: null,
      pieces: null,
      saving: false,
      lineColumns: [
        { name: 'bundle_code', label: 'Bundle', field: 'bundle_code', align: 'left' },
        { name: 'expected_pieces', label: 'Expected', field: 'expected_pieces', align: 'right' },
        { name: 'counted_pieces', label: 'Counted', field: 'counted_pieces', align: 'right' },
        { name: 'difference', label: 'Difference', field: 'difference', align: 'left' },
        { name: 'counted_by', label: 'By', field: r => `${r.counted_by || '—'} · ${formatDateTime(r.counted_at)}`, align: 'left' },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    id () { return Number(this.$route.params.id) },
    isOpen () { return this.count?.status === 'open' },
    canAdjust () { return this.authStore.can('inventory.adjust') },
    statusBadge () { return badge(COUNT_STATUS, this.count.status) },
    countedPieces () { return this.count.lines.reduce((s, l) => s + l.counted_pieces, 0) },
    expectedPieces () { return this.count.lines.reduce((s, l) => s + l.expected_pieces, 0) },
    diffHint () {
      const missing = this.count.lines.reduce((s, l) => s + Math.max(0, -l.difference), 0)
      const found = this.count.lines.reduce((s, l) => s + Math.max(0, l.difference), 0)
      return missing || found ? `${missing} missing · ${found} found` : 'Counted bundles all match'
    }
  },

  watch: {
    '$route.params.id' () { if (this.$route.name === 'stock-count-detail') this.load() }
  },

  created () { this.load() },

  methods: {
    formatDateTime,
    async load () {
      try {
        this.count = (await api.get(`/inventory/counts/${this.id}`)).data.data
        if (!this.count.adjustments.length) this.tab = 'lines'
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'stock-counts' })
      }
    },
    focusLookup () { this.$nextTick(() => this.$refs.lookup?.focus()) },
    focusPieces () { this.$nextTick(() => { this.$refs.pieces?.focus(); this.$refs.pieces?.select?.() }) },
    clearTarget () {
      this.target = null
      this.pieces = null
      this.lookup = ''
      this.focusLookup()
    },
    // Blind count: the expected number is not shown until the count is saved.
    async findBundle () {
      const text = (this.lookup || '').trim()
      this.lookupError = ''
      if (!text) return
      this.finding = true
      try {
        if (text.length >= 32) {
          this.target = { ...(await api.get(`/scan/${encodeURIComponent(text)}`)).data.data }
        } else {
          const { data } = await api.get('/bundles', { params: { q: text, page_size: 5 } })
          const match = data.items.find(b => b.code.toLowerCase() === text.toLowerCase()) || (data.items.length === 1 && data.items[0])
          if (!match) { this.lookupError = `No bundle "${text}"`; return }
          this.target = match
        }
        const existing = this.count.lines.find(l => l.bundle_id === this.target.id)
        this.pieces = existing ? existing.counted_pieces : null
        this.focusPieces()
      } catch (err) {
        if ([404, 410].includes(err.status)) this.lookupError = err.message
        else notifyError(err)
      } finally {
        this.finding = false
      }
    },
    pickPending (b) {
      this.target = { id: b.bundle_id, code: b.bundle_code, product: { name: b.product_name } }
      this.pieces = null
      this.lookup = b.bundle_code
      this.focusPieces()
    },
    recount (line) {
      this.pickPending({ bundle_id: line.bundle_id, bundle_code: line.bundle_code, product_name: line.product_name })
      this.pieces = line.counted_pieces
    },
    async record () {
      if (!Number.isInteger(this.pieces) || this.pieces < 0) {
        this.$q.notify({ type: 'warning', message: 'Enter the number of pieces counted (0 or more).' })
        return
      }
      this.saving = true
      try {
        const { data } = await api.post(`/inventory/counts/${this.id}/lines`, { bundle_id: this.target.id, counted_pieces: this.pieces })
        this.count = data.data
        const line = this.count.lines.find(l => l.bundle_id === this.target.id)
        this.$q.notify(line && line.difference !== 0
          ? { type: 'warning', message: `${line.bundle_code}: ${line.counted_pieces} counted, ${line.expected_pieces} expected` }
          : { type: 'positive', message: `${this.target.code}: matches`, timeout: 1200 })
        this.clearTarget()
      } catch (err) {
        notifyError(err)
      } finally {
        this.saving = false
      }
    },
    async removeLine (line) {
      try {
        this.count = (await api.delete(`/inventory/counts/${this.id}/lines/${line.id}`)).data.data
      } catch (err) {
        notifyError(err)
      }
    },
    finish () {
      const diffs = this.count.lines.filter(l => l.difference !== 0)
      const message = diffs.length
        ? `${diffs.length} bundle${diffs.length === 1 ? '' : 's'} differ. Each difference becomes an adjustment ` +
          '(missing pieces → write-off, extra pieces → found) that changes stock once approved.'
        : 'Every counted bundle matches. No adjustments will be made.'
      const pending = this.count.not_counted.length
      this.$q.dialog({
        title: `Finish ${this.count.number}?`,
        message: message + (pending ? ` ${pending} bundle${pending === 1 ? ' was' : 's were'} not counted and will not be changed.` : ''),
        cancel: { flat: true, noCaps: true, label: 'Keep counting', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Finish count', color: 'primary' }
      }).onOk(async () => {
        try {
          this.count = (await api.post(`/inventory/counts/${this.id}/finish`, {}, withIdempotency())).data.data
          if (this.count.adjustments.length) this.tab = 'adjustments'
          this.$q.notify({ type: 'positive', message: `${this.count.number} finished` })
        } catch (err) {
          notifyError(err)
        }
      })
    },
    cancelCount () {
      this.$q.dialog({
        title: `Cancel ${this.count.number}?`,
        message: 'Nothing is adjusted. The counted figures are kept for reference.',
        cancel: { flat: true, noCaps: true, label: 'Back', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Cancel count', color: 'negative' }
      }).onOk(async () => {
        try {
          this.count = (await api.post(`/inventory/counts/${this.id}/cancel`, {}, withIdempotency())).data.data
        } catch (err) {
          notifyError(err)
        }
      })
    }
  }
}
</script>

<style scoped>
.si-row { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 10px; background: #fff;
  border: 1px solid #e2e8f0; cursor: pointer; transition: all .15s ease; }
.si-row:hover:not(:disabled) { border-color: #a5b8ff; background: #eef4ff; }
.si-row:disabled { cursor: default; }
</style>
