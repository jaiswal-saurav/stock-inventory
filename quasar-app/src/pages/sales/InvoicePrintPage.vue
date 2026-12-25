<template>
  <div class="si-print-root">
    <!-- Toolbar (not printed) -->
    <div class="si-no-print tw-sticky tw-top-0 tw-z-10 tw-bg-white/95 tw-backdrop-blur tw-border-b tw-border-slate-200 tw-shadow-sm">
      <div class="tw-max-w-[900px] tw-mx-auto tw-px-4 tw-py-3 tw-flex tw-flex-wrap tw-items-center tw-gap-3">
        <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Back" @click="goBack" />
        <div class="tw-mr-auto tw-font-semibold tw-text-slate-900">{{ inv ? inv.number : 'Bill' }}</div>
        <q-btn-toggle v-model="format" no-caps unelevated rounded toggle-color="primary" color="white" text-color="grey-8"
                      :options="[{ label: 'A4', value: 'a4' }, { label: '80 mm receipt', value: 'thermal' }]" @update:model-value="setFormat" />
        <q-btn v-if="inv" outline no-caps class="si-btn si-btn-whatsapp" icon="chat" label="WhatsApp" @click="shareWhatsApp" />
        <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print" label="Print / Save as PDF" :disable="!inv" @click="print" />
      </div>
      <div class="tw-max-w-[900px] tw-mx-auto tw-px-4 tw-pb-2 tw-text-xs si-muted">
        To send on WhatsApp: choose <b>Save as PDF</b> as the printer, then press WhatsApp and attach the saved file to the chat.
      </div>
    </div>

    <div v-if="!inv" class="si-no-print tw-flex tw-justify-center tw-py-24"><q-spinner size="40px" color="primary" /></div>

    <!-- A4 -->
    <div v-else-if="format === 'a4'" class="si-sheet">
      <div v-if="cancelled" class="si-watermark">CANCELLED</div>
      <header class="tw-flex tw-justify-between tw-gap-6 tw-pb-3 tw-border-b-2 tw-border-slate-800">
        <div>
          <div class="tw-text-xl tw-font-bold tw-text-slate-900">{{ s.legal_name || s.name }}</div>
          <div v-if="s.legal_name && s.legal_name !== s.name" class="tw-text-xs tw-text-slate-600">{{ s.name }}</div>
          <div v-if="s.address" class="tw-text-xs tw-text-slate-600 tw-mt-0.5">{{ s.address }}</div>
          <div class="tw-text-xs tw-text-slate-600">
            <span v-if="s.gstin">GSTIN <b>{{ s.gstin }}</b></span>
            <span v-if="s.state_code"> · State {{ s.state }} ({{ s.state_code }})</span>
          </div>
          <div class="tw-text-xs tw-text-slate-600">{{ [s.phone, s.email].filter(Boolean).join(' · ') }}</div>
        </div>
        <div class="tw-text-right">
          <div class="tw-text-lg tw-font-bold tw-uppercase tw-tracking-wide tw-text-slate-800">{{ estimate ? 'Estimate' : 'Tax invoice' }}</div>
          <div v-if="estimate" class="tw-text-[11px] tw-text-slate-500">Not a tax invoice</div>
          <table class="si-meta">
            <tr><td>{{ estimate ? 'Estimate' : 'Invoice' }} no.</td><td class="tw-font-mono tw-font-semibold">{{ inv.number }}</td></tr>
            <tr><td>Date</td><td>{{ formatDate(inv.invoice_date) }}</td></tr>
            <tr v-if="inv.due_date"><td>Due</td><td>{{ formatDate(inv.due_date) }}</td></tr>
            <tr v-if="inv.replaces_number"><td>Replaces</td><td class="tw-font-mono">{{ inv.replaces_number }}</td></tr>
          </table>
        </div>
      </header>

      <section class="tw-grid tw-grid-cols-2 tw-gap-6 tw-py-3">
        <div>
          <div class="si-label">Bill to</div>
          <div class="tw-font-semibold tw-text-slate-900">{{ c.name }}</div>
          <div v-if="c.address" class="tw-text-xs tw-text-slate-600">{{ c.address }}</div>
          <div v-if="c.gstin" class="tw-text-xs tw-text-slate-600">GSTIN <b>{{ c.gstin }}</b></div>
          <div v-if="c.phone" class="tw-text-xs tw-text-slate-600">Phone {{ c.phone }}</div>
          <div v-if="!estimate" class="tw-text-xs tw-text-slate-600">Place of supply: {{ inv.place_of_supply_name }} ({{ inv.place_of_supply }})</div>
        </div>
        <div v-if="inv.delivery.method">
          <div class="si-label">Dispatch</div>
          <div class="tw-text-xs tw-text-slate-700 tw-grid tw-gap-0.5">
            <div>{{ DELIVERY_METHODS[inv.delivery.method] }}<span v-if="inv.delivery.transporter"> · {{ inv.delivery.transporter }}</span></div>
            <div v-if="inv.delivery.tracking_no">LR / tracking: {{ inv.delivery.tracking_no }}</div>
            <div v-if="inv.delivery.vehicle_no">Vehicle: {{ inv.delivery.vehicle_no }}</div>
            <div v-if="inv.delivery.address">To: {{ inv.delivery.address }}</div>
          </div>
        </div>
      </section>

      <table class="si-print-table">
        <thead>
          <tr>
            <th>#</th><th>Description</th><th>HSN</th><th class="num">Qty</th><th class="num">Rate</th><th class="num">Disc.</th>
            <th class="num">Taxable</th><th v-if="!estimate" class="num">GST</th><th class="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in printLines" :key="l.id">
            <td>{{ l.line_no }}</td>
            <td>
              <div class="tw-font-medium">{{ l.product.name }}</div>
              <div class="tw-text-[10.5px] tw-text-slate-500">
                {{ [l.product.design_no && `Design ${l.product.design_no}`, l.product.color, bundleText(l)].filter(Boolean).join(' · ') }}
              </div>
            </td>
            <td class="tw-font-mono">{{ l.hsn_code || '' }}</td>
            <td class="num">
              {{ l.pieces }} pcs
              <div v-if="l.full_bundles" class="tw-text-[10.5px] tw-text-slate-500">{{ l.full_bundles }} box{{ l.full_bundles === 1 ? '' : 'es' }}</div>
            </td>
            <td class="num">{{ money(l.rate_per_piece) }}</td>
            <td class="num">{{ discount(l) }}</td>
            <td class="num">{{ money(l.taxable_amount) }}</td>
            <td v-if="!estimate" class="num">{{ money(l.tax_amount) }}<div class="tw-text-[10.5px] tw-text-slate-500">{{ Number(l.gst_rate) }}%</div></td>
            <td class="num tw-font-semibold">{{ money(l.line_total) }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <td colspan="3"><b>Total</b></td>
            <td class="num"><b>{{ inv.total_pieces }} pcs</b></td>
            <td />
            <td class="num">{{ totalDiscount ? money(totalDiscount) : '' }}</td>
            <td class="num"><b>{{ money(inv.subtotal) }}</b></td>
            <td v-if="!estimate" class="num"><b>{{ money(inv.tax_total) }}</b></td>
            <td class="num"><b>{{ money(Number(inv.subtotal) + Number(inv.tax_total)) }}</b></td>
          </tr>
        </tfoot>
      </table>

      <section class="tw-grid tw-grid-cols-[1fr_260px] tw-gap-6 tw-mt-4">
        <div>
          <table v-if="!estimate" class="si-print-table si-small">
            <thead>
              <tr>
                <th>HSN</th><th class="num">Taxable</th>
                <template v-if="inv.is_interstate"><th class="num">IGST</th></template>
                <template v-else><th class="num">CGST</th><th class="num">SGST</th></template>
                <th class="num">Total tax</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="h in inv.hsn_summary" :key="`${h.hsn_code}-${h.gst_rate}`">
                <td class="tw-font-mono">{{ h.hsn_code || '—' }} @ {{ Number(h.gst_rate) }}%</td>
                <td class="num">{{ money(h.taxable_amount) }}</td>
                <template v-if="inv.is_interstate"><td class="num">{{ money(h.igst_amount) }}</td></template>
                <template v-else><td class="num">{{ money(h.cgst_amount) }}</td><td class="num">{{ money(h.sgst_amount) }}</td></template>
                <td class="num">{{ money(h.tax_amount) }}</td>
              </tr>
            </tbody>
          </table>
          <div class="tw-mt-3 tw-text-xs"><span class="si-label">Amount in words</span><br><b>{{ inv.amount_in_words }}</b></div>
          <div v-if="inv.notes" class="tw-mt-2 tw-text-xs"><span class="si-label">Notes</span><br>{{ inv.notes }}</div>
        </div>
        <table class="si-totals">
          <tr><td>Amount</td><td>{{ money(inv.gross_total) }}</td></tr>
          <tr v-if="totalDiscount"><td>Discount</td><td>− {{ money(totalDiscount) }}</td></tr>
          <tr><td>Taxable value</td><td>{{ money(inv.subtotal) }}</td></tr>
          <template v-if="!estimate">
            <tr v-if="inv.is_interstate"><td>IGST</td><td>{{ money(inv.igst_total) }}</td></tr>
            <template v-else>
              <tr><td>CGST</td><td>{{ money(inv.cgst_total) }}</td></tr>
              <tr><td>SGST</td><td>{{ money(inv.sgst_total) }}</td></tr>
            </template>
          </template>
          <tr><td>Round off</td><td>{{ money(inv.round_off) }}</td></tr>
          <tr class="grand"><td>Total</td><td>{{ formatINR(inv.total) }}</td></tr>
        </table>
      </section>

      <footer class="tw-mt-10 tw-grid tw-grid-cols-2 tw-gap-6 tw-text-[11px] tw-text-slate-600">
        <div>
          <div class="si-label">Terms</div>
          <div>Goods once sold are taken back only as per our return policy.</div>
          <div>Subject to local jurisdiction. E. &amp; O.E.</div>
        </div>
        <div class="tw-text-right">
          <div>For <b>{{ s.legal_name || s.name }}</b></div>
          <div class="tw-h-12" />
          <div class="tw-border-t tw-border-slate-400 tw-inline-block tw-pt-1 tw-px-6">Authorised signatory</div>
        </div>
      </footer>
      <div class="tw-mt-4 tw-text-center tw-text-[10px] tw-text-slate-400">Computer-generated {{ estimate ? 'estimate' : 'invoice' }}</div>
    </div>

    <!-- 80 mm thermal -->
    <div v-else class="si-roll">
      <div v-if="cancelled" class="tw-text-center tw-font-bold tw-border tw-border-black tw-my-1">*** CANCELLED ***</div>
      <div class="tw-text-center">
        <div class="tw-font-bold tw-text-[14px]">{{ s.legal_name || s.name }}</div>
        <div v-if="s.address">{{ s.address }}</div>
        <div v-if="s.phone">{{ s.phone }}</div>
        <div v-if="s.gstin">GSTIN {{ s.gstin }}</div>
        <div class="tw-font-bold tw-mt-1">{{ estimate ? 'ESTIMATE (not a tax invoice)' : 'TAX INVOICE' }}</div>
      </div>
      <div class="si-rule" />
      <div class="tw-flex tw-justify-between"><span>{{ inv.number }}</span><span>{{ formatDate(inv.invoice_date) }}</span></div>
      <div>{{ c.name }}<span v-if="c.phone"> · {{ c.phone }}</span></div>
      <div v-if="c.gstin">GSTIN {{ c.gstin }}</div>
      <div class="si-rule" />
      <div v-for="l in printLines" :key="l.id" class="tw-mb-1">
        <div>{{ l.product.name }} <span class="tw-text-[10px]">({{ l.bundle_codes.join(', ') }})</span></div>
        <div class="tw-flex tw-justify-between">
          <span>{{ l.pieces }} x {{ money(l.rate_per_piece) }}<span v-if="discount(l)"> −{{ discount(l) }}</span></span>
          <span>{{ money(l.taxable_amount) }}</span>
        </div>
      </div>
      <div class="si-rule" />
      <div class="tw-flex tw-justify-between"><span>Taxable</span><span>{{ money(inv.subtotal) }}</span></div>
      <template v-if="!estimate">
        <div v-if="inv.is_interstate" class="tw-flex tw-justify-between"><span>IGST</span><span>{{ money(inv.igst_total) }}</span></div>
        <template v-else>
          <div class="tw-flex tw-justify-between"><span>CGST</span><span>{{ money(inv.cgst_total) }}</span></div>
          <div class="tw-flex tw-justify-between"><span>SGST</span><span>{{ money(inv.sgst_total) }}</span></div>
        </template>
      </template>
      <div class="tw-flex tw-justify-between"><span>Round off</span><span>{{ money(inv.round_off) }}</span></div>
      <div class="tw-flex tw-justify-between tw-font-bold tw-text-[14px] tw-mt-1"><span>TOTAL</span><span>{{ formatINR(inv.total) }}</span></div>
      <div class="tw-text-[10px] tw-mt-1">{{ inv.amount_in_words }}</div>
      <div class="tw-text-[10px]">{{ inv.total_pieces }} pcs · {{ inv.line_count }} bundle(s)</div>
      <div class="si-rule" />
      <div class="tw-text-center">Thank you! Visit again.</div>
    </div>
  </div>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import { DELIVERY_METHODS, whatsappLink } from './sales'

const STYLE_ID = 'si-invoice-print-style'
const PAGE = { a4: '@page { size: A4; margin: 10mm; }', thermal: '@page { size: 80mm auto; margin: 3mm; }' }

export default {
  name: 'InvoicePrintPage',
  data () {
    return { inv: null, format: this.$route.query.format === 'thermal' ? 'thermal' : 'a4', DELIVERY_METHODS }
  },
  computed: {
    ...mapStores(useAuthStore),
    s () { return this.inv.seller },
    c () { return this.inv.customer },
    estimate () { return this.inv.doc_type === 'estimate' },
    cancelled () { return this.inv.order_status === 'cancelled' },
    totalDiscount () { return Number(this.inv.line_discount_total) + Number(this.inv.bill_discount) },
    /** Lines of the same product at the same rate, discount and GST print as one line (several bundles of a design). */
    printLines () {
      const groups = []
      const byKey = {}
      for (const l of this.inv.lines) {
        const key = [l.product_id, l.rate_per_piece, l.discount_percent, l.gst_rate].join('|')
        let g = byKey[key]
        if (!g) {
          g = byKey[key] = { ...l, line_no: groups.length + 1, bundle_codes: [], full_bundles: 0, pieces: 0,
            discount_amount: 0, bill_discount_share: 0, taxable_amount: 0, tax_amount: 0, line_total: 0 }
          groups.push(g)
        }
        g.bundle_codes.push(l.bundle_code)
        if (l.is_full_bundle) g.full_bundles += 1
        g.pieces += l.pieces
        for (const f of ['discount_amount', 'bill_discount_share', 'taxable_amount', 'tax_amount', 'line_total']) {
          g[f] = Math.round((Number(g[f]) + Number(l[f])) * 100) / 100
        }
      }
      return groups
    }
  },
  created () {
    this.applyPageStyle()
    this.load()
  },
  beforeUnmount () { document.getElementById(STYLE_ID)?.remove() },
  methods: {
    formatDate,
    formatINR,
    money (v) { return Number(v).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) },
    bundleText (l) {
      return l.bundle_codes.length === 1 ? `Bundle ${l.bundle_codes[0]}` : `Bundles ${l.bundle_codes.join(', ')}`
    },
    discount (l) {
      const d = Number(l.discount_amount) + Number(l.bill_discount_share)
      return d ? this.money(d) : ''
    },
    applyPageStyle () {
      let el = document.getElementById(STYLE_ID)
      if (!el) {
        el = document.createElement('style')
        el.id = STYLE_ID
        document.head.appendChild(el)
      }
      el.textContent = PAGE[this.format]
    },
    setFormat () {
      this.applyPageStyle()
      this.$router.replace({ query: { format: this.format } }).catch(() => {})
    },
    async load () {
      try {
        const { data } = await api.get(`/invoices/${this.$route.params.id}`)
        this.inv = data.data
        // No size chosen: use the business default (Business settings → bill print size).
        if (!this.$route.query.format && data.data.print_format === 'thermal' && this.format !== 'thermal') {
          this.format = 'thermal'
          this.applyPageStyle()
        }
        // Browsers use the title as the PDF file name.
        document.title = `${this.inv.number || 'Draft'} ${this.inv.customer?.name || ''}`.trim()
      } catch (err) {
        notifyError(err)
      }
    },
    print () { window.print() },
    shareWhatsApp () {
      const i = this.inv
      const text = `Dear ${i.customer.name},\n\nYour ${i.doc_label.toLowerCase()} ${i.number} dated ${formatDate(i.invoice_date)} ` +
        `for ${formatINR(i.total)} (${i.total_pieces} pcs) is attached.\n\nThank you,\n${i.seller.name}`
      window.open(whatsappLink(i.customer.phone, text), '_blank', 'noopener')
    },
    goBack () {
      if (window.history.length > 1) this.$router.back()
      else this.$router.push({ name: 'invoice-detail', params: { id: this.$route.params.id } })
    }
  }
}
</script>

<style scoped>
.si-print-root { min-height: 100vh; background: #eef1f6; padding-bottom: 32px; }
.si-sheet { position: relative; width: 210mm; max-width: calc(100vw - 16px); min-height: 297mm; margin: 24px auto; padding: 12mm; background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .06), 0 20px 40px -12px rgba(15, 23, 42, .25); color: #0f172a; font-size: 12px; overflow: hidden; }
.si-watermark { position: absolute; top: 40%; left: 50%; transform: translate(-50%, -50%) rotate(-24deg); font-size: 96px; font-weight: 800;
  color: rgba(220, 38, 38, .12); letter-spacing: .08em; pointer-events: none; }
.si-label { font-size: 10px; text-transform: uppercase; letter-spacing: .05em; color: #64748b; }
.si-meta { margin-left: auto; margin-top: 4px; font-size: 11.5px; }
.si-meta td { padding: 1px 0 1px 12px; text-align: right; }
.si-meta td:first-child { color: #64748b; }
.si-print-table { width: 100%; border-collapse: collapse; }
.si-print-table th { text-align: left; font-size: 10px; text-transform: uppercase; letter-spacing: .03em; color: #475569;
  border-bottom: 1.5px solid #334155; border-top: 1.5px solid #334155; padding: 5px; }
.si-print-table td { border-bottom: 1px solid #e2e8f0; padding: 4px 5px; vertical-align: top; }
.si-print-table tfoot td { border-top: 1.5px solid #334155; border-bottom: 1.5px solid #334155; }
.si-print-table .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.si-small { font-size: 11px; }
.si-totals { width: 100%; border-collapse: collapse; font-size: 12px; align-self: start; }
.si-totals td { padding: 3px 4px; }
.si-totals td:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.si-totals .grand td { border-top: 2px solid #0f172a; font-size: 15px; font-weight: 700; padding-top: 6px; }
.si-roll { width: 74mm; margin: 24px auto; padding: 4mm; background: #fff; color: #000; font-family: ui-monospace, Menlo, Consolas, monospace;
  font-size: 11.5px; line-height: 1.35; box-shadow: 0 10px 30px -10px rgba(15, 23, 42, .3); }
.si-rule { border-top: 1px dashed #000; margin: 4px 0; }
.si-btn-whatsapp { color: #128c4a; }
@media print {
  .si-no-print { display: none !important; }
  .si-print-root { background: none; min-height: 0; padding: 0; }
  .si-sheet { width: auto; max-width: none; min-height: 0; margin: 0; padding: 0; box-shadow: none; }
  .si-roll { width: auto; margin: 0; padding: 0; box-shadow: none; }
  .si-print-table tr { break-inside: avoid; }
}
</style>
