<template>
  <div class="si-print-root">
    <!-- Toolbar: screen only -->
    <div class="si-no-print tw-sticky tw-top-0 tw-z-10 tw-bg-white/95 tw-backdrop-blur tw-border-b tw-border-slate-200 tw-shadow-sm">
      <div class="tw-max-w-[1200px] tw-mx-auto tw-px-6 tw-py-3 tw-flex tw-flex-wrap tw-items-center tw-gap-3">
        <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Back" @click="goBack" />
        <div class="tw-mr-auto">
          <div class="tw-font-semibold tw-text-slate-900">{{ designMode ? 'Print design QR labels' : 'Print QR labels' }}</div>
          <div class="tw-text-xs si-muted">{{ summary }}</div>
        </div>
        <q-btn-toggle v-if="!designMode && hasDesign" v-model="qr" dense no-caps unelevated rounded toggle-color="primary"
                      color="grey-2" text-color="grey-8"
                      :options="[{ label: 'Design QR (billing)', value: 'design' }, { label: 'Bundle QR', value: 'bundle' }]" />
        <q-select v-model="layout" class="si-field tw-w-72" outlined dense emit-value map-options
                  :options="layoutOptions" label="Label size" />
        <q-select v-model="copies" class="si-field tw-w-28" outlined dense :options="[1, 2, 3, 4, 5]" label="Copies" />
        <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print"
               :label="`Print ${labelCount} label${labelCount === 1 ? '' : 's'}`"
               :disable="!labels.length || loading" :loading="printing" @click="print" />
      </div>
    </div>

    <div v-if="loading" class="si-no-print tw-flex tw-justify-center tw-py-24"><q-spinner size="40px" color="primary" /></div>

    <div v-else-if="error" class="si-no-print tw-max-w-lg tw-mx-auto tw-my-16 si-card tw-p-8 tw-text-center">
      <q-icon name="error_outline" size="40px" class="tw-text-red-500" />
      <div class="tw-mt-3 tw-font-semibold tw-text-slate-900">Labels could not be prepared</div>
      <div class="tw-mt-1 tw-text-sm si-muted">{{ error }}</div>
      <q-btn class="si-btn tw-mt-5" outline color="primary" no-caps label="Back" @click="goBack" />
    </div>

    <template v-else>
      <div class="si-no-print tw-max-w-[1200px] tw-mx-auto tw-px-6 tw-pt-5">
        <div class="tw-flex tw-items-start tw-gap-3 tw-rounded-xl tw-bg-brand-50 tw-text-brand-900 tw-px-4 tw-py-3 tw-text-sm">
          <q-icon name="info" size="20px" class="tw-text-brand-600 tw-mt-0.5" />
          <div>
            In the print dialog choose your label printer, paper size <b>{{ current.page === 'A4' ? 'A4' : current.page.replace(' ', ' × ') }}</b>,
            margins <b>None</b> and scale <b>100%</b>. {{ reprintCount ? `${reprintCount} of these were printed before; this will be logged as a reprint.` : '' }}
          </div>
        </div>
      </div>

      <!-- Labels: real size on screen and on paper -->
      <div :class="['si-labels', `si-layout-${layout}`]">
        <template v-if="current.perSheet > 1">
          <div v-for="(sheet, s) in sheets" :key="s" class="si-sheet">
            <div v-for="(l, i) in sheet" :key="i" class="si-label">
              <div class="si-qr" v-html="svgOf(l)" />
              <div class="si-text">
                <div class="si-code">{{ codeOf(l) }}</div>
                <div class="si-name">{{ l.product_name }}</div>
                <div class="si-meta">{{ metaLine(l) }}</div>
                <div class="si-pcs">{{ pcsLine(l) }}</div>
              </div>
            </div>
          </div>
        </template>
        <template v-else>
          <div v-for="(l, i) in printList" :key="i" class="si-label">
            <div class="si-qr" v-html="svgOf(l)" />
            <div class="si-text">
              <div v-if="layout === 'thermal_75x50'" class="si-biz">{{ businessName }}</div>
              <div class="si-code">{{ codeOf(l) }}</div>
              <div class="si-name">{{ l.product_name }}</div>
              <div class="si-meta">{{ metaLine(l) }}</div>
              <div class="si-pcs">{{ pcsLine(l) }}</div>
              <div v-if="layout === 'thermal_75x50' && l.received_on" class="si-date">Recd {{ formatDate(l.received_on) }}</div>
            </div>
          </div>
        </template>
      </div>
    </template>
  </div>
</template>

<script>
/**
 * Bundle QR label printing. ?ids=1,2,3 or ?purchase_id=7 (&layout=thermal_50x25).
 * Bundle labels carry the Design QR by default (one per supplier + design code, scanned at billing;
 * decision Q17), or the bundle's own QR. ?designs=1,2 prints design labels on their own.
 * Loading the labels is not a print; clicking Print logs the print (first print or reprint)
 * and then opens the browser's print dialog. Works offline: QR codes are drawn locally.
 */
import QRCode from 'qrcode'
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { LABEL_LAYOUTS, LABEL_LAYOUT_OPTIONS } from '@/config/labels'
import { formatDate } from '@/utils/format'

const STYLE_ID = 'si-label-page-size'

export default {
  name: 'LabelPrintPage',

  data () {
    return { labels: [], layout: 'thermal_50x25', copies: 1, loading: true, printing: false, error: null, qr: 'design' }
  },

  computed: {
    ...mapStores(useAuthStore),
    layoutOptions () { return LABEL_LAYOUT_OPTIONS },
    current () { return LABEL_LAYOUTS[this.layout] },
    businessName () { return this.authStore.business?.name || '' },
    printList () {
      const out = []
      this.labels.forEach(l => { for (let c = 0; c < this.copies; c++) out.push(l) })
      return out
    },
    sheets () {
      const per = this.current.perSheet
      const out = []
      for (let i = 0; i < this.printList.length; i += per) out.push(this.printList.slice(i, i + per))
      return out
    },
    labelCount () { return this.printList.length },
    designMode () { return !!this.$route.query.designs },
    hasDesign () { return this.labels.some(l => l.design_svg) },
    useDesign () { return this.designMode || (this.qr === 'design' && this.hasDesign) },
    reprintCount () { return this.labels.filter(l => l.print_count > 0).length },
    summary () {
      if (this.loading) return 'Loading…'
      const n = this.labels.length
      const sheets = this.current.perSheet > 1 ? ` · ${this.sheets.length} sheet${this.sheets.length === 1 ? '' : 's'}` : ''
      return `${n} ${this.designMode ? 'design' : 'bundle'}${n === 1 ? '' : 's'} × ${this.copies} cop${this.copies === 1 ? 'y' : 'ies'}${sheets}`
    }
  },

  watch: {
    layout: { immediate: true, handler: 'applyPageSize' }
  },

  async mounted () {
    await this.load()
  },

  beforeUnmount () {
    document.getElementById(STYLE_ID)?.remove()
  },

  methods: {
    formatDate,
    metaLine (l) {
      if (this.designMode) return l.colors.join(', ')
      if (this.useDesign && l.design_svg) return [l.supplier_name, l.color].filter(Boolean).join(' · ')
      return [l.design_no && `D ${l.design_no}`, l.color, l.sku].filter(Boolean).join(' · ')
    },
    svgOf (l) { return this.useDesign && l.design_svg ? l.design_svg : l.svg },
    codeOf (l) {
      if (this.designMode) return l.design_code
      return this.useDesign && l.design_svg ? `D ${l.design_code}` : l.code
    },
    pcsLine (l) {
      if (this.designMode) return l.supplier_name
      return this.useDesign && l.design_svg ? `${l.code} · ${l.pieces} pcs` : `${l.pieces} pcs`
    },
    applyPageSize () {
      // @page can't be bound reactively, so the size rule is (re)written into <head>.
      let el = document.getElementById(STYLE_ID)
      if (!el) {
        el = document.createElement('style')
        el.id = STYLE_ID
        document.head.appendChild(el)
      }
      el.textContent = `@page { size: ${LABEL_LAYOUTS[this.layout].page}; margin: 0; }`
    },
    async load () {
      this.loading = true
      this.error = null
      const { ids, designs, purchase_id: purchaseId, layout } = this.$route.query
      const toSvg = token => QRCode.toString(token, { type: 'svg', margin: 1, errorCorrectionLevel: 'M' })
      try {
        let data
        if (designs) {
          ({ data } = await api.get('/designs/labels', { params: { ids: designs } }))
        } else {
          ({ data } = await api.get('/bundles/labels', { params: ids ? { ids } : { purchase_id: purchaseId } }))
        }
        this.layout = LABEL_LAYOUTS[layout] ? layout : data.data.layout
        const labels = data.data.labels
        await Promise.all(labels.map(async l => {
          l.svg = await toSvg(l.token)
          if (l.design_token) l.design_svg = await toSvg(l.design_token)
        }))
        this.labels = labels
        if (!labels.length) this.error = designs ? 'Those designs were not found.' : 'There are no open bundles to label here.'
      } catch (err) {
        this.error = err.message || 'Something went wrong.'
      } finally {
        this.loading = false
      }
    },
    async print () {
      this.printing = true
      try {
        // Log first: a label that reaches the printer is always on record.
        if (this.designMode) {
          await api.post('/designs/print-log',
            { design_ids: this.labels.map(l => l.design_qr_id), layout: this.layout, copies: this.copies },
            withIdempotency())
        } else {
          await api.post('/bundles/print-log',
            { bundle_ids: this.labels.map(l => l.bundle_id), layout: this.layout, copies: this.copies,
              qr: this.useDesign ? 'design' : 'bundle' },
            withIdempotency())
        }
        this.labels.forEach(l => { l.print_count += 1 })
        await this.$nextTick()
        window.print()
      } catch (err) {
        notifyError(err, 'Could not record the print. Nothing was printed.')
      } finally {
        this.printing = false
      }
    },
    goBack () {
      if (window.history.length > 1) this.$router.back()
      else this.$router.push({ name: this.designMode ? 'designs' : 'bundles' })
    }
  }
}
</script>

<style scoped>
.si-print-root { min-height: 100vh; background: #eef1f6; }
.si-labels { display: flex; flex-wrap: wrap; gap: 16px; justify-content: center; padding: 24px; }

.si-label { box-sizing: border-box; background: #fff; color: #000; display: flex; overflow: hidden;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .08), 0 6px 18px rgba(15, 23, 42, .08); border-radius: 3px;
  font-family: Arial, Helvetica, sans-serif; break-inside: avoid; }
.si-qr { flex: none; }
.si-qr :deep(svg) { width: 100%; height: 100%; display: block; shape-rendering: crispEdges; }
.si-text { min-width: 0; display: flex; flex-direction: column; justify-content: center; }
.si-code { font-family: 'Courier New', monospace; font-weight: 700; }
.si-name { font-weight: 700; line-height: 1.15; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.si-meta, .si-date, .si-biz { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.si-pcs { font-weight: 700; }

/* 50 x 25 mm */
.si-layout-thermal_50x25 .si-label { width: 50mm; height: 25mm; padding: 1.5mm; gap: 1.5mm; align-items: center; }
.si-layout-thermal_50x25 .si-qr { width: 21mm; height: 21mm; }
.si-layout-thermal_50x25 .si-code { font-size: 9pt; }
.si-layout-thermal_50x25 .si-name { font-size: 6.5pt; }
.si-layout-thermal_50x25 .si-meta { font-size: 5.5pt; }
.si-layout-thermal_50x25 .si-pcs { font-size: 8pt; margin-top: .5mm; }

/* 75 x 50 mm */
.si-layout-thermal_75x50 .si-label { width: 75mm; height: 50mm; padding: 3mm; gap: 3mm; align-items: center; }
.si-layout-thermal_75x50 .si-qr { width: 38mm; height: 38mm; }
.si-layout-thermal_75x50 .si-biz { font-size: 6.5pt; }
.si-layout-thermal_75x50 .si-code { font-size: 13pt; }
.si-layout-thermal_75x50 .si-name { font-size: 8.5pt; margin-top: .5mm; }
.si-layout-thermal_75x50 .si-meta { font-size: 7pt; margin-top: .5mm; }
.si-layout-thermal_75x50 .si-pcs { font-size: 12pt; margin-top: 1mm; }
.si-layout-thermal_75x50 .si-date { font-size: 6.5pt; }

/* A4, 3 x 8 labels of 70 x 37.125 mm */
.si-sheet { width: 210mm; height: 297mm; background: #fff; display: grid; grid-template-columns: repeat(3, 70mm);
  grid-template-rows: repeat(8, 37.125mm); box-shadow: 0 6px 24px rgba(15, 23, 42, .12); }
.si-layout-a4_24 .si-label { width: 70mm; height: 37.125mm; padding: 3mm; gap: 2.5mm; align-items: center;
  box-shadow: none; border-radius: 0; outline: 1px dashed #e2e8f0; }
.si-layout-a4_24 .si-qr { width: 30mm; height: 30mm; }
.si-layout-a4_24 .si-code { font-size: 11pt; }
.si-layout-a4_24 .si-name { font-size: 8pt; }
.si-layout-a4_24 .si-meta { font-size: 6.5pt; }
.si-layout-a4_24 .si-pcs { font-size: 10pt; margin-top: 1mm; }

@media print {
  .si-no-print { display: none !important; }
  .si-print-root { background: none; min-height: 0; }
  .si-labels { display: block; padding: 0; }
  .si-label { box-shadow: none; border-radius: 0; }
  /* one label / sheet per page; no blank page after the last one */
  .si-layout-thermal_50x25 .si-label:not(:last-child), .si-layout-thermal_75x50 .si-label:not(:last-child) { break-after: page; }
  .si-sheet { box-shadow: none; }
  .si-sheet:not(:last-child) { break-after: page; }
  .si-layout-a4_24 .si-label { outline: none; }
}
</style>
