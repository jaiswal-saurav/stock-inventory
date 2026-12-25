<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <div v-if="!bundle" class="tw-grid tw-gap-5">
      <q-skeleton height="90px" class="tw-rounded-card" />
      <q-skeleton height="400px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="bundle.code" :subtitle="headerLine">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Bundles" :to="{ name: 'bundles' }" />
          <q-btn v-if="canPrint && isOpen" outline no-caps color="primary" class="si-btn" icon="autorenew" label="Replace QR"
                 @click="replaceQr" />
          <q-btn v-if="canAdjust && hasStock" outline no-caps color="primary" class="si-btn" icon="tune" label="Adjust stock"
                 @click="adjustOpen = true" />
          <q-btn v-if="canSplit && isOpen" outline no-caps color="primary" class="si-btn" icon="call_split" label="Split"
                 @click="splitOpen = true" />
          <q-btn v-if="canPrint && isOpen" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print"
                 :label="bundle.print_count ? 'Reprint label' : 'Print label'"
                 :to="{ name: 'print-labels', query: { ids: String(bundle.id) } }" />
        </template>
      </PageHeader>

      <div class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
        <StatCard label="Available to sell" :value="`${bundle.pieces_available} / ${bundle.pieces_total}`" icon="inventory_2"
                  :hint="setAsideHint" />
        <StatCard label="Selling rate" :value="formatINR(bundle.selling_rate_per_piece)" icon="sell" color="#12b76a" shade="#027a48"
                  :hint="`${formatINR(bundle.selling_price_per_bundle)} for ${bundle.pieces_total} pcs`" />
        <StatCard v-if="bundle.purchase_rate_per_piece !== undefined" label="Cost rate" :value="formatINR(bundle.purchase_rate_per_piece)"
                  icon="request_quote" color="#f79009" shade="#b54708"
                  :hint="`${formatINR(bundle.purchase_price_per_bundle)} for ${bundle.pieces_total} pcs`" />
        <StatCard label="Labels printed" :value="bundle.print_count" icon="print" color="#7c3aed" shade="#5b21b6"
                  :hint="bundle.last_printed_at ? `Last ${formatDateTime(bundle.last_printed_at)}` : 'Not printed yet'" />
      </div>

      <div class="tw-grid tw-gap-5 lg:tw-grid-cols-[320px_1fr]">
        <!-- Identity -->
        <aside class="si-card tw-p-6 tw-self-start">
          <div class="tw-flex tw-justify-center">
            <div class="tw-p-4 tw-rounded-2xl tw-bg-white tw-shadow-raised tw-border tw-border-slate-100">
              <QrCode v-if="isOpen || ['damaged', 'quarantined'].includes(bundle.status)" :value="bundle.qr_token" size="180px" :label="bundle.code" />
              <div v-else class="tw-h-[180px] tw-w-[180px] tw-flex tw-flex-col tw-items-center tw-justify-center tw-text-center si-muted">
                <q-icon name="qr_code_2" size="56px" class="tw-text-slate-300" />
                <div class="tw-text-sm tw-mt-2">Closed bundle</div>
              </div>
            </div>
          </div>
          <div class="tw-text-center tw-mt-4">
            <div class="tw-font-mono tw-text-xl tw-font-semibold tw-text-slate-900">{{ bundle.code }}</div>
            <StatusBadge class="tw-mt-2" :label="statusLabel(bundle.status)" :tone="statusTone(bundle.status)" />
          </div>
          <q-separator class="tw-my-5" />
          <div class="si-eyebrow tw-mb-2">Where the pieces are</div>
          <div class="tw-flex tw-h-2.5 tw-rounded-full tw-overflow-hidden tw-bg-slate-100">
            <div v-for="s in bucketRows" :key="s.key" :style="{ width: s.pct + '%', background: s.color }" />
          </div>
          <div class="tw-grid tw-gap-y-1.5 tw-mt-3 tw-text-sm">
            <div v-for="s in bucketRows" :key="s.key" class="tw-flex tw-items-center tw-gap-2">
              <span class="tw-h-2.5 tw-w-2.5 tw-rounded-sm tw-shrink-0" :style="{ background: s.color }" />
              <span class="si-muted tw-truncate">{{ s.label }}</span>
              <b class="tw-ml-auto tw-tabular-nums tw-text-slate-800">{{ s.value }}</b>
              <q-tooltip>{{ s.help }}</q-tooltip>
            </div>
          </div>
          <q-separator class="tw-my-5" />
          <dl class="tw-grid tw-grid-cols-[110px_1fr] tw-gap-y-2.5 tw-text-sm">
            <dt class="si-muted">Product</dt>
            <dd class="tw-font-medium tw-text-slate-900">{{ bundle.product.name }}</dd>
            <dt class="si-muted">SKU</dt>
            <dd class="tw-font-mono">{{ bundle.product.sku }}</dd>
            <template v-if="bundle.product.design_no"><dt class="si-muted">Design</dt><dd>{{ bundle.product.design_no }}</dd></template>
            <template v-if="bundle.design_qr_id">
              <dt class="si-muted">Design QR</dt>
              <dd><router-link :to="{ name: 'bundles', query: { design_qr_id: bundle.design_qr_id } }"
                               class="tw-text-brand-600 tw-no-underline">{{ bundle.design_code }}</router-link>
                <span class="si-muted"> · shared by its bundles</span></dd>
            </template>
            <template v-if="bundle.product.color"><dt class="si-muted">Colour</dt><dd>{{ bundle.product.color }}</dd></template>
            <template v-if="bundle.product.fabric"><dt class="si-muted">Fabric</dt><dd>{{ bundle.product.fabric }}</dd></template>
            <dt class="si-muted">Received</dt>
            <dd>{{ formatDateTime(bundle.received_at) }}</dd>
            <template v-if="bundle.purchase_number">
              <dt class="si-muted">Purchase</dt>
              <dd>
                <router-link v-if="canPurchases" class="tw-font-mono tw-text-brand-600 tw-no-underline"
                             :to="{ name: 'purchase-detail', params: { id: bundle.purchase_id } }">{{ bundle.purchase_number }}</router-link>
                <span v-else class="tw-font-mono">{{ bundle.purchase_number }}</span>
              </dd>
            </template>
            <template v-if="bundle.parent_bundle_id">
              <dt class="si-muted">Split from</dt>
              <dd>
                <router-link class="tw-font-mono tw-text-brand-600 tw-no-underline"
                             :to="{ name: 'bundle-detail', params: { id: bundle.parent_bundle_id } }">{{ bundle.parent_code }}</router-link>
              </dd>
            </template>
          </dl>
        </aside>

        <!-- History -->
        <div class="si-card tw-overflow-hidden tw-self-start">
          <q-tabs v-model="tab" dense no-caps align="left" active-color="primary" indicator-color="primary"
                  class="tw-px-2 tw-border-b tw-border-slate-200/70 tw-text-slate-600">
            <q-tab name="movements" icon="swap_vert" label="Stock movements" />
            <q-tab name="adjustments" icon="tune" :label="`Adjustments (${bundle.adjustments.length})`" />
            <q-tab name="lineage" icon="account_tree" :label="`Split bundles (${bundle.children.length})`" />
            <q-tab name="qr" icon="qr_code_2" label="QR history" />
            <q-tab name="prints" icon="print" label="Print history" />
          </q-tabs>

          <q-tab-panels v-model="tab" animated class="tw-bg-transparent">
            <q-tab-panel name="movements" class="tw-p-0">
              <q-table flat class="si-table" :rows="bundle.movements" :columns="movementColumns" row-key="id"
                       hide-pagination :pagination="{ rowsPerPage: 0 }">
                <template #body-cell-quantity="props">
                  <q-td :props="props">
                    <span :class="['tw-font-semibold tw-tabular-nums', props.value > 0 ? 'tw-text-emerald-600' : 'tw-text-red-600']">
                      {{ props.value > 0 ? '+' : '' }}{{ props.value }}
                    </span>
                  </q-td>
                </template>
                <template #body-cell-movement_type="props">
                  <q-td :props="props"><StatusBadge :label="movementLabel(props.value)" :tone="props.row.quantity > 0 ? 'success' : 'warning'" /></q-td>
                </template>
                <template #body-cell-bucket="props">
                  <q-td :props="props"><StatusBadge v-bind="bucketBadge(props.value)" /></q-td>
                </template>
                <template #body-cell-note="props">
                  <q-td :props="props">
                    <router-link v-if="props.row.reference_type === 'bundle'" class="tw-text-brand-600 tw-no-underline"
                                 :to="{ name: 'bundle-detail', params: { id: props.row.reference_id } }">{{ props.value }}</router-link>
                    <span v-else>{{ props.value }}</span>
                  </q-td>
                </template>
              </q-table>
            </q-tab-panel>

            <q-tab-panel name="adjustments" class="tw-p-0">
              <AdjustmentList :rows="bundle.adjustments" :show-bundle="false" @changed="load" />
            </q-tab-panel>

            <q-tab-panel name="lineage" class="tw-p-6">
              <div class="tw-flex tw-flex-col tw-items-start tw-gap-0">
                <div v-if="bundle.parent_bundle_id" class="si-node si-node-muted">
                  <q-icon name="north" size="16px" />
                  <router-link class="tw-font-mono tw-text-brand-600 tw-no-underline"
                               :to="{ name: 'bundle-detail', params: { id: bundle.parent_bundle_id } }">{{ bundle.parent_code }}</router-link>
                  <span class="si-muted tw-text-xs">parent</span>
                </div>
                <div class="si-node si-node-self">
                  <q-icon name="inventory_2" size="16px" />
                  <span class="tw-font-mono tw-font-semibold">{{ bundle.code }}</span>
                  <span class="tw-text-xs si-muted">{{ bundle.pieces_available }} of {{ bundle.pieces_total }} pcs left</span>
                </div>
                <div class="tw-pl-6 tw-border-l-2 tw-border-dashed tw-border-slate-200 tw-ml-4 tw-flex tw-flex-col tw-gap-2 tw-pt-2">
                  <div v-for="c in bundle.children" :key="c.id" class="si-node">
                    <q-icon name="subdirectory_arrow_right" size="16px" class="tw-text-slate-400" />
                    <router-link class="tw-font-mono tw-text-brand-600 tw-no-underline" :to="{ name: 'bundle-detail', params: { id: c.id } }">{{ c.code }}</router-link>
                    <span class="tw-text-xs si-muted">{{ c.pieces_available }} / {{ c.pieces_total }} pcs · {{ formatDateTime(c.received_at) }}</span>
                    <StatusBadge :label="statusLabel(c.status)" :tone="statusTone(c.status)" />
                  </div>
                  <div v-if="!bundle.children.length" class="tw-text-sm si-muted tw-py-2">No pieces have been split off this bundle.</div>
                </div>
              </div>
            </q-tab-panel>

            <q-tab-panel name="qr" class="tw-p-0">
              <q-table flat class="si-table" :rows="bundle.qr_codes" :columns="qrColumns" row-key="id" hide-pagination
                       :pagination="{ rowsPerPage: 0 }">
                <template #body-cell-status="props">
                  <q-td :props="props"><StatusBadge :label="props.value === 'active' ? 'Active' : 'Replaced'" :tone="props.value === 'active' ? 'success' : 'neutral'" /></q-td>
                </template>
              </q-table>
            </q-tab-panel>

            <q-tab-panel name="prints" class="tw-p-0">
              <q-table flat class="si-table" :rows="bundle.print_log" :columns="printColumns" row-key="id" hide-pagination
                       :pagination="{ rowsPerPage: 0 }" no-data-label="This bundle's label hasn't been printed yet.">
                <template #body-cell-is_reprint="props">
                  <q-td :props="props"><StatusBadge :label="props.value ? 'Reprint' : 'First print'" :tone="props.value ? 'warning' : 'brand'" /></q-td>
                </template>
              </q-table>
            </q-tab-panel>
          </q-tab-panels>
        </div>
      </div>

      <SplitBundleDialog v-model="splitOpen" :bundle="bundle" @done="afterSplit" />
      <AdjustStockDialog v-model="adjustOpen" :initial-bundle="bundle" @done="afterAdjust" />
    </template>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import PageHeader from '@/components/PageHeader.vue'
import QrCode from '@/components/QrCode.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import SplitBundleDialog from './SplitBundleDialog.vue'
import AdjustStockDialog from './AdjustStockDialog.vue'
import AdjustmentList from './AdjustmentList.vue'
import { LABEL_LAYOUTS } from '@/config/labels'
import { BUCKETS, BUNDLE_STATUS, MOVEMENT_TYPES, badge } from './bundleStatus'
import { formatDateTime, formatINR } from '@/utils/format'

const BUCKET_COLORS = {
  available: '#3b65f5', reserved: '#0ea5e9', damaged: '#ef4444', quarantined: '#f59e0b', sold: '#12b76a',
  split_out: '#a78bfa', supplier_returned: '#94a3b8', written_off: '#475569'
}

export default {
  name: 'BundleDetailPage',
  components: { PageHeader, QrCode, StatCard, StatusBadge, SplitBundleDialog, AdjustStockDialog, AdjustmentList },

  data () {
    return {
      bundle: null,
      tab: 'movements',
      splitOpen: false,
      adjustOpen: false,
      movementColumns: [
        { name: 'created_at', label: 'When', field: 'created_at', align: 'left', format: v => formatDateTime(v) },
        { name: 'movement_type', label: 'Type', field: 'movement_type', align: 'left' },
        { name: 'bucket', label: 'Stock', field: 'bucket', align: 'left' },
        { name: 'quantity', label: 'Pieces', field: 'quantity', align: 'right' },
        { name: 'balance_after', label: 'Balance', field: 'balance_after', align: 'right' },
        { name: 'note', label: 'Note', field: 'note', align: 'left' }
      ],
      qrColumns: [
        { name: 'status', label: 'Status', field: 'status', align: 'left' },
        { name: 'created_at', label: 'Issued', field: r => `${formatDateTime(r.created_at)}${r.created_by ? ' · ' + r.created_by : ''}`, align: 'left' },
        { name: 'revoked_at', label: 'Replaced', field: r => r.revoked_at ? `${formatDateTime(r.revoked_at)} · ${r.revoked_by || ''}` : '—', align: 'left' },
        { name: 'revoke_reason', label: 'Reason', field: r => r.revoke_reason || '—', align: 'left' }
      ],
      printColumns: [
        { name: 'printed_at', label: 'Printed', field: 'printed_at', align: 'left', format: v => formatDateTime(v) },
        { name: 'printed_by', label: 'By', field: r => r.printed_by || '—', align: 'left' },
        { name: 'is_reprint', label: 'Type', field: 'is_reprint', align: 'left' },
        { name: 'layout', label: 'Label', field: r => LABEL_LAYOUTS[r.layout]?.label || r.layout, align: 'left' },
        { name: 'copies', label: 'Copies', field: 'copies', align: 'right' }
      ]
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    id () { return Number(this.$route.params.id) },
    canPrint () { return this.authStore.can('qr.print') },
    canSplit () { return this.authStore.can('bundles.split') },
    canPurchases () { return this.authStore.can('purchases.view') },
    canAdjust () { return this.authStore.can('inventory.adjust') },
    // Pieces still in the shop that an adjustment could move (reserved pieces belong to an invoice).
    hasStock () { return this.bundle.pieces_available + this.bundle.pieces_damaged + this.bundle.pieces_quarantined > 0 },
    setAsideHint () {
      const b = this.bundle
      const parts = [b.pieces_reserved && `${b.pieces_reserved} reserved`, b.pieces_damaged && `${b.pieces_damaged} damaged`,
        b.pieces_quarantined && `${b.pieces_quarantined} quarantined`].filter(Boolean)
      return parts.length ? parts.join(' · ') : this.statusLabel(b.status)
    },
    bucketRows () {
      const b = this.bundle
      const keys = Object.keys(BUCKET_COLORS).filter(k => b[`pieces_${k}`] || k === 'available')
      const total = keys.reduce((s, k) => s + b[`pieces_${k}`], 0) || 1
      return keys.map(k => ({ key: k, color: BUCKET_COLORS[k], label: BUCKETS[k][0], help: BUCKETS[k][2],
        value: b[`pieces_${k}`], pct: (b[`pieces_${k}`] / total) * 100 }))
    },
    isOpen () { return ['available', 'partially_sold'].includes(this.bundle?.status) },
    headerLine () {
      const p = this.bundle.product
      return [p.name, p.design_no && `Design ${p.design_no}`, p.color].filter(Boolean).join(' · ')
    }
  },

  watch: {
    '$route.params.id' () { if (this.$route.name === 'bundle-detail') this.load() }
  },

  created () { this.load() },

  methods: {
    formatDateTime,
    formatINR,
    statusLabel (s) { return (BUNDLE_STATUS[s] || [s])[0] },
    statusTone (s) { return (BUNDLE_STATUS[s] || [s, 'neutral'])[1] },
    movementLabel (t) { return MOVEMENT_TYPES[t] || t },
    bucketBadge (b) { return badge(BUCKETS, b) },
    afterAdjust () {
      this.tab = 'adjustments'
      this.load()
    },
    async load () {
      try {
        const { data } = await api.get(`/bundles/${this.id}`)
        this.bundle = data.data
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'bundles' })
      }
    },
    afterSplit ({ child, print }) {
      if (print) this.$router.push({ name: 'print-labels', query: { ids: String(child.id) } })
      else this.load()
    },
    replaceQr () {
      this.$q.dialog({
        title: `Replace the QR label of ${this.bundle.code}?`,
        message: 'Use this when a label is lost, torn or copied. The old label stops working at once; ' +
          'print and stick the new label on the bundle.',
        html: false,
        prompt: { model: '', type: 'text', outlined: true, dense: true, label: 'Reason *', isValid: v => !!v.trim() },
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Replace QR', color: 'primary' },
        persistent: true
      }).onOk(async reason => {
        try {
          const { data } = await api.post(`/bundles/${this.bundle.id}/qr`, { reason: reason.trim() }, withIdempotency())
          this.bundle = data.data
          this.$q.notify({
            type: 'positive',
            message: `New QR issued for ${this.bundle.code}. The old label no longer scans.`,
            actions: [{ label: 'Print new label', color: 'white', noCaps: true, handler: () => this.$router.push({ name: 'print-labels', query: { ids: String(this.bundle.id) } }) }]
          })
        } catch (err) {
          notifyError(err)
        }
      })
    }
  }
}
</script>

<style scoped>
.si-node { display: inline-flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 10px;
  background: #fff; border: 1px solid #e2e8f0; box-shadow: 0 1px 2px rgba(15, 23, 42, .05); }
.si-node-self { border-color: #a5b8ff; background: #eef4ff; box-shadow: 0 4px 14px rgba(37, 71, 234, .12); }
.si-node-muted { margin-bottom: 8px; }
</style>
