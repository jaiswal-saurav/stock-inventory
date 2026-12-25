<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1200px] tw-mx-auto">
    <PageHeader subtitle="Scan a bundle or design QR label with the USB scanner, or type a bundle code such as B-00012." />

    <div class="si-card tw-p-6 tw-mb-6">
      <form class="tw-flex tw-gap-3" @submit.prevent="lookup">
        <q-input ref="input" v-model="query" class="si-field si-scan-input tw-flex-1" outlined autofocus
                 placeholder="Scan QR or type bundle code…" :loading="loading" input-class="tw-font-mono tw-text-lg"
                 @blur="refocusSoon">
          <template #prepend><q-icon name="qr_code_scanner" size="28px" class="tw-text-brand-600" /></template>
        </q-input>
        <q-btn type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary tw-px-6" icon="search" label="Find" />
      </form>
      <div class="tw-text-xs si-muted tw-mt-2">
        The cursor stays in this box, so you can scan bundle after bundle. Scanners type the code and press Enter for you.
      </div>
    </div>

    <!-- Result -->
    <div v-if="problem" :class="['si-card tw-p-6 tw-mb-6 tw-flex tw-items-start tw-gap-4 tw-border-l-4',
                                problem.kind === 'replaced' ? 'tw-border-amber-500' : 'tw-border-red-500']">
      <q-icon :name="problem.kind === 'replaced' ? 'report' : 'error_outline'" size="32px"
              :class="problem.kind === 'replaced' ? 'tw-text-amber-500' : 'tw-text-red-500'" />
      <div>
        <div class="tw-font-semibold tw-text-slate-900">{{ problem.title }}</div>
        <div class="tw-text-sm si-muted tw-mt-1">{{ problem.message }}</div>
        <q-btn v-if="problem.bundleId" class="si-btn tw-mt-3" outline no-caps color="primary" icon="open_in_new"
               :label="`Open ${problem.bundleCode}`" :to="{ name: 'bundle-detail', params: { id: problem.bundleId } }" />
      </div>
    </div>

    <DesignCard v-if="design" :design="design" class="tw-mb-6 si-scan-result">
      <template #actions>
        <q-btn v-if="canPrint" outline no-caps color="primary" class="si-btn" icon="print" label="Print design label"
               :to="{ name: 'print-labels', query: { designs: String(design.id) } }" />
      </template>
    </DesignCard>

    <div v-if="bundle" class="si-card tw-overflow-hidden tw-mb-6 si-scan-result">
      <div class="tw-p-6 tw-grid tw-gap-6 md:tw-grid-cols-[1fr_auto] tw-items-start">
        <div>
          <div class="tw-flex tw-items-center tw-gap-3 tw-flex-wrap">
            <div class="tw-font-mono tw-text-3xl tw-font-bold tw-text-slate-900">{{ bundle.code }}</div>
            <StatusBadge :label="statusLabel(bundle.status)" :tone="statusTone(bundle.status)" />
            <span v-if="bundle.parent_code" class="tw-text-xs si-muted">split from {{ bundle.parent_code }}</span>
          </div>
          <div class="tw-text-lg tw-font-medium tw-text-slate-800 tw-mt-1">{{ bundle.product.name }}</div>
          <div class="tw-text-sm si-muted">{{ productLine }}</div>

          <div class="tw-mt-5 tw-grid tw-grid-cols-2 sm:tw-grid-cols-4 tw-gap-4">
            <div>
              <div class="tw-text-xs si-muted tw-uppercase tw-tracking-wide">Pieces left</div>
              <div class="tw-text-2xl tw-font-semibold tw-tabular-nums">{{ bundle.pieces_available }}<span class="tw-text-sm si-muted"> / {{ bundle.pieces_total }}</span></div>
            </div>
            <div>
              <div class="tw-text-xs si-muted tw-uppercase tw-tracking-wide">Bundle price</div>
              <div class="tw-text-2xl tw-font-semibold tw-tabular-nums">{{ formatINR(bundle.selling_price_per_bundle) }}</div>
            </div>
            <div>
              <div class="tw-text-xs si-muted tw-uppercase tw-tracking-wide">Per piece</div>
              <div class="tw-text-2xl tw-font-semibold tw-tabular-nums">{{ formatINR(bundle.selling_rate_per_piece) }}</div>
            </div>
            <div v-if="bundle.purchase_rate_per_piece !== undefined">
              <div class="tw-text-xs si-muted tw-uppercase tw-tracking-wide">Cost / piece</div>
              <div class="tw-text-2xl tw-font-semibold tw-tabular-nums tw-text-slate-500">{{ formatINR(bundle.purchase_rate_per_piece) }}</div>
            </div>
          </div>
          <div class="tw-mt-4 tw-h-2 tw-rounded-full tw-bg-slate-100 tw-overflow-hidden">
            <div class="tw-h-full tw-rounded-full tw-bg-brand-500" :style="{ width: `${(bundle.pieces_available / bundle.pieces_total) * 100}%` }" />
          </div>
          <div v-if="bundle.product_stock && bundle.product_stock.low_stock"
               class="tw-mt-4 tw-flex tw-items-center tw-gap-2 tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-px-3 tw-py-2 tw-text-sm tw-text-amber-800">
            <q-icon name="notifications_active" size="18px" />
            <span>Low stock: only <b>{{ bundle.product_stock.available_pieces }}</b> pieces of this design left in the shop
              (alert at {{ bundle.product_stock.reorder_level }}). Time to reorder.</span>
          </div>
        </div>
        <div class="tw-flex md:tw-flex-col tw-gap-2 tw-flex-wrap">
          <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="open_in_new" label="Open bundle"
                 :to="{ name: 'bundle-detail', params: { id: bundle.id } }" />
          <q-btn v-if="canSplit && isOpen" outline no-caps color="primary" class="si-btn" icon="call_split" label="Split"
                 @click="splitOpen = true" />
          <q-btn v-if="canPrint && isOpen" outline no-caps color="primary" class="si-btn" icon="print" label="Print label"
                 :to="{ name: 'print-labels', query: { ids: String(bundle.id) } }" />
        </div>
      </div>
    </div>

    <!-- Recent scans -->
    <div v-if="history.length" class="si-card tw-overflow-hidden">
      <div class="tw-px-6 tw-py-4 tw-border-b tw-border-slate-100 tw-flex tw-items-center">
        <div class="si-section-title tw-mr-auto">Scanned this session</div>
        <q-btn flat dense no-caps class="si-btn tw-text-slate-500" label="Clear" @click="history = []" />
      </div>
      <q-list separator>
        <q-item v-for="h in history" :key="h.at" clickable :to="h.design ? undefined : { name: 'bundle-detail', params: { id: h.id } }"
                @click="h.design && reopen(h)">
          <q-item-section avatar><q-icon name="qr_code_2" class="tw-text-slate-500" /></q-item-section>
          <q-item-section>
            <q-item-label class="tw-font-mono tw-font-semibold">{{ h.code }}</q-item-label>
            <q-item-label caption>{{ h.product }}</q-item-label>
          </q-item-section>
          <q-item-section side>
            <q-item-label class="tw-tabular-nums">{{ h.pieces }} pcs</q-item-label>
            <q-item-label caption>{{ timeLabel(h.at) }}</q-item-label>
          </q-item-section>
        </q-item>
      </q-list>
    </div>

    <SplitBundleDialog v-model="splitOpen" :bundle="bundle" @done="afterSplit" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api } from '@/boot/axios'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import SplitBundleDialog from './SplitBundleDialog.vue'
import DesignCard from './DesignCard.vue'
import { BUNDLE_STATUS } from './bundleStatus'
import { formatINR } from '@/utils/format'

const CODE_RE = /^B-\d{1,10}$/i

export default {
  name: 'ScanPage',
  components: { PageHeader, StatusBadge, SplitBundleDialog, DesignCard },

  data () {
    return { query: '', loading: false, bundle: null, design: null, problem: null, history: [], splitOpen: false, refocusTimer: null }
  },

  computed: {
    ...mapStores(useAuthStore),
    canSplit () { return this.authStore.can('bundles.split') },
    canPrint () { return this.authStore.can('qr.print') },
    isOpen () { return ['available', 'partially_sold'].includes(this.bundle?.status) },
    productLine () {
      const p = this.bundle.product
      return [p.sku, p.design_no && `Design ${p.design_no}`, p.color, p.fabric].filter(Boolean).join(' · ')
    }
  },

  beforeUnmount () { clearTimeout(this.refocusTimer) },

  methods: {
    formatINR,
    statusLabel (s) { return (BUNDLE_STATUS[s] || [s])[0] },
    statusTone (s) { return (BUNDLE_STATUS[s] || [s, 'neutral'])[1] },
    timeLabel (at) { return new Date(at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }) },
    refocusSoon () {
      // Keep the scan box ready, unless a dialog is open or the user clicked another field.
      clearTimeout(this.refocusTimer)
      this.refocusTimer = setTimeout(() => {
        const active = document.activeElement
        if (!this.splitOpen && (!active || active === document.body)) this.$refs.input?.focus()
      }, 300)
    },
    async lookup () {
      const raw = this.query.trim()
      if (!raw) return
      this.loading = true
      this.problem = null
      try {
        const found = CODE_RE.test(raw) ? await this.byCode(raw.toUpperCase()) : await this.byToken(raw)
        this.design = null
        if (found && found.kind === 'design') {
          this.bundle = null
          this.design = found
          this.history.unshift({ id: found.id, design: found, code: `Design ${found.design_code}`,
            product: found.supplier.name, pieces: found.available_pieces, at: Date.now() })
          this.history = this.history.slice(0, 15)
          return
        }
        const bundle = found
        if (bundle) {
          this.bundle = bundle
          this.history.unshift({ id: bundle.id, code: bundle.code, product: bundle.product.name, pieces: bundle.pieces_available, at: Date.now() })
          this.history = this.history.slice(0, 15)
        }
      } catch (err) {
        this.bundle = null
        this.design = null
        if (err.status === 410) {
          this.problem = { kind: 'replaced', title: 'Old label: this QR was replaced', message: err.message,
            bundleId: err.details?.bundle_id, bundleCode: err.details?.bundle_code }
        } else if (err.status === 404) {
          this.problem = { kind: 'missing', title: 'No bundle found', message: 'Check that the label belongs to this shop, or type the bundle code.' }
        } else {
          this.problem = { kind: 'missing', title: 'Lookup failed', message: err.message }
        }
      } finally {
        this.loading = false
        this.query = ''
        this.$refs.input?.focus()
      }
    },
    reopen (h) { this.bundle = null; this.design = h.design },
    async byToken (token) {
      const { data } = await api.get(`/scan/${encodeURIComponent(token)}`)
      return data.data
    },
    async byCode (code) {
      const { data } = await api.get('/bundles', { params: { q: code, page_size: 5 } })
      const match = data.items.find(b => b.code.toUpperCase() === code)
      if (!match) throw Object.assign(new Error('not found'), { status: 404 })
      return match
    },
    afterSplit ({ parent, child, print }) {
      if (print) {
        this.$router.push({ name: 'print-labels', query: { ids: String(child.id) } })
        return
      }
      this.bundle = parent
      this.$refs.input?.focus()
    }
  }
}
</script>

<style scoped>
.si-scan-input :deep(.q-field__control) { height: 60px; }
.si-scan-result { animation: si-pop .25s ease-out; }
@keyframes si-pop { from { transform: translateY(6px); opacity: 0; } to { transform: none; opacity: 1; } }
</style>
