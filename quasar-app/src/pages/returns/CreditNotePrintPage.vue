<template>
  <div class="si-print-root">
    <div class="si-no-print tw-sticky tw-top-0 tw-z-10 tw-bg-white/95 tw-backdrop-blur tw-border-b tw-border-slate-200 tw-shadow-sm">
      <div class="tw-max-w-[900px] tw-mx-auto tw-px-4 tw-py-3 tw-flex tw-flex-wrap tw-items-center tw-gap-3">
        <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Back" @click="goBack" />
        <div class="tw-mr-auto tw-font-semibold tw-text-slate-900">{{ gr ? (gr.credit_note_no || gr.number) : 'Credit note' }}</div>
        <q-btn v-if="gr && gr.credit_note_no" outline no-caps class="si-btn si-btn-whatsapp" icon="chat" label="WhatsApp" @click="shareWhatsApp" />
        <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print" label="Print / Save as PDF" :disable="!gr" @click="print" />
      </div>
    </div>

    <div v-if="!gr" class="si-no-print tw-flex tw-justify-center tw-py-24"><q-spinner size="40px" color="primary" /></div>

    <div v-else class="si-sheet">
      <div v-if="!gr.credit_note_no" class="si-watermark">{{ gr.status === 'cancelled' ? 'CANCELLED' : 'DRAFT' }}</div>
      <header class="tw-flex tw-justify-between tw-gap-6 tw-pb-3 tw-border-b-2 tw-border-slate-800">
        <div>
          <div class="tw-text-xl tw-font-bold tw-text-slate-900">{{ s.legal_name || s.name }}</div>
          <div v-if="s.address" class="tw-text-xs tw-text-slate-600 tw-mt-0.5">{{ s.address }}</div>
          <div class="tw-text-xs tw-text-slate-600">
            <span v-if="s.gstin">GSTIN <b>{{ s.gstin }}</b></span>
            <span v-if="s.state_code"> · State {{ s.state }} ({{ s.state_code }})</span>
          </div>
          <div class="tw-text-xs tw-text-slate-600">{{ [s.phone, s.email].filter(Boolean).join(' · ') }}</div>
        </div>
        <div class="tw-text-right">
          <div class="tw-text-lg tw-font-bold tw-uppercase tw-tracking-wide tw-text-slate-800">{{ estimate ? 'Credit memo' : 'Credit note' }}</div>
          <div v-if="estimate" class="tw-text-[11px] tw-text-slate-500">Against an estimate; no GST</div>
          <table class="si-meta">
            <tr><td>Credit note no.</td><td class="tw-font-mono tw-font-semibold">{{ gr.credit_note_no || '—' }}</td></tr>
            <tr><td>Date</td><td>{{ formatDate(gr.credit_note_date || gr.return_date) }}</td></tr>
            <tr><td>Return no.</td><td class="tw-font-mono">{{ gr.number }}</td></tr>
            <tr><td>Original {{ estimate ? 'estimate' : 'invoice' }}</td><td class="tw-font-mono">{{ gr.invoice.number }}</td></tr>
            <tr><td>Invoice date</td><td>{{ formatDate(gr.invoice.invoice_date) }}</td></tr>
          </table>
        </div>
      </header>

      <section class="tw-py-3">
        <div class="si-label">Issued to</div>
        <div class="tw-font-semibold tw-text-slate-900">{{ c.name }}</div>
        <div v-if="c.address" class="tw-text-xs tw-text-slate-600">{{ c.address }}</div>
        <div v-if="c.gstin" class="tw-text-xs tw-text-slate-600">GSTIN <b>{{ c.gstin }}</b></div>
        <div v-if="!estimate && c.place_of_supply" class="tw-text-xs tw-text-slate-600">Place of supply: {{ c.place_of_supply }}</div>
        <div class="tw-text-xs tw-text-slate-600 tw-mt-1">Reason: {{ gr.reason }}</div>
      </section>

      <table class="si-print-table">
        <thead>
          <tr>
            <th>#</th><th>Description</th><th>HSN</th><th class="num">Qty</th><th class="num">Rate</th>
            <th class="num">Taxable</th><th v-if="!estimate" class="num">GST</th><th class="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(l, i) in gr.lines" :key="l.id">
            <td>{{ i + 1 }}</td>
            <td>
              <div class="tw-font-medium">{{ l.product_name }}</div>
              <div class="tw-text-[10.5px] tw-text-slate-500">{{ [l.design_no && `Design ${l.design_no}`, `Bundle ${l.bundle_code}`].filter(Boolean).join(' · ') }}</div>
            </td>
            <td class="tw-font-mono">{{ l.hsn_code || '' }}</td>
            <td class="num">{{ l.pieces }} pcs</td>
            <td class="num">{{ money(l.rate_per_piece) }}</td>
            <td class="num">{{ money(l.taxable_amount) }}</td>
            <td v-if="!estimate" class="num">{{ money(l.tax_amount) }}<div class="tw-text-[10.5px] tw-text-slate-500">{{ Number(l.gst_rate) }}%</div></td>
            <td class="num tw-font-semibold">{{ money(l.line_total) }}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr>
            <td colspan="3"><b>Total</b></td>
            <td class="num"><b>{{ gr.pieces }} pcs</b></td>
            <td />
            <td class="num"><b>{{ money(gr.taxable_amount) }}</b></td>
            <td v-if="!estimate" class="num"><b>{{ money(gr.tax_amount) }}</b></td>
            <td class="num"><b>{{ money(Number(gr.taxable_amount) + Number(gr.tax_amount)) }}</b></td>
          </tr>
        </tfoot>
      </table>

      <section class="tw-grid tw-grid-cols-[1fr_260px] tw-gap-6 tw-mt-4">
        <div>
          <div class="tw-text-xs"><span class="si-label">Amount in words</span><br><b>{{ gr.amount_in_words }}</b></div>
          <div v-if="gr.settlement" class="tw-mt-3 tw-text-xs tw-text-slate-700">
            Adjusted against {{ gr.invoice.number }}: {{ formatINR(gr.settlement.applied_to_bill) }}
            <span v-if="Number(gr.settlement.applied_to_other_bills)"> · other bills: {{ formatINR(gr.settlement.applied_to_other_bills) }}</span>
            <span v-if="Number(gr.settlement.refunded)"> · refunded: {{ formatINR(gr.settlement.refunded) }}</span>
            <span v-if="Number(gr.settlement.credit_left)"> · credit carried forward: {{ formatINR(gr.settlement.credit_left) }}</span>
          </div>
        </div>
        <table class="si-totals">
          <tr><td>Taxable value</td><td>{{ money(gr.taxable_amount) }}</td></tr>
          <template v-if="!estimate">
            <tr v-if="gr.invoice.is_interstate"><td>IGST</td><td>{{ money(gr.igst_amount) }}</td></tr>
            <template v-else>
              <tr><td>CGST</td><td>{{ money(gr.cgst_amount) }}</td></tr>
              <tr><td>SGST</td><td>{{ money(gr.sgst_amount) }}</td></tr>
            </template>
          </template>
          <tr><td>Round off</td><td>{{ money(gr.round_off) }}</td></tr>
          <tr class="grand"><td>Credit total</td><td>{{ formatINR(gr.total) }}</td></tr>
        </table>
      </section>

      <footer class="tw-mt-10 tw-grid tw-grid-cols-2 tw-gap-6 tw-text-[11px] tw-text-slate-600">
        <div>Issued for goods returned against the original {{ estimate ? 'estimate' : 'tax invoice' }} shown above.</div>
        <div class="tw-text-right">
          <div>For <b>{{ s.legal_name || s.name }}</b></div>
          <div class="tw-h-12" />
          <div class="tw-border-t tw-border-slate-400 tw-inline-block tw-pt-1 tw-px-6">Authorised signatory</div>
        </div>
      </footer>
    </div>
  </div>
</template>

<script>
import { api, notifyError } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import { whatsappLink } from '@/pages/receivables/receivables'

const STYLE_ID = 'si-credit-note-style'

export default {
  name: 'CreditNotePrintPage',
  data () { return { gr: null } },
  computed: {
    s () { return this.gr.seller },
    c () { return this.gr.customer },
    estimate () { return this.gr.invoice.doc_type === 'estimate' }
  },
  created () {
    let el = document.getElementById(STYLE_ID)
    if (!el) {
      el = document.createElement('style')
      el.id = STYLE_ID
      document.head.appendChild(el)
    }
    el.textContent = '@page { size: A4; margin: 10mm; }'
    this.load()
  },
  beforeUnmount () { document.getElementById(STYLE_ID)?.remove() },
  methods: {
    formatDate,
    formatINR,
    money (v) { return Number(v).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) },
    async load () {
      try {
        this.gr = (await api.get(`/goods-returns/${this.$route.params.id}`)).data.data
        document.title = `${this.gr.credit_note_no || this.gr.number} ${this.gr.customer.name}`
      } catch (err) { notifyError(err) }
    },
    print () { window.print() },
    shareWhatsApp () {
      const g = this.gr
      const text = `Dear ${g.customer.name},\n\nCredit note ${g.credit_note_no} dated ${formatDate(g.credit_note_date)} for ` +
        `${formatINR(g.total)} (${g.pieces} pcs returned against ${g.invoice.number}) is attached.\n\nThank you,\n${g.seller.name}`
      window.open(whatsappLink(g.customer.phone, text), '_blank', 'noopener')
    },
    goBack () {
      if (window.history.length > 1) this.$router.back()
      else this.$router.push({ name: 'goods-return-detail', params: { id: this.$route.params.id } })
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
.si-totals { width: 100%; border-collapse: collapse; font-size: 12px; align-self: start; }
.si-totals td { padding: 3px 4px; }
.si-totals td:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.si-totals .grand td { border-top: 2px solid #0f172a; font-size: 15px; font-weight: 700; padding-top: 6px; }
.si-btn-whatsapp { color: #128c4a; }
@media print {
  .si-no-print { display: none !important; }
  .si-print-root { background: none; min-height: 0; padding: 0; }
  .si-sheet { width: auto; max-width: none; min-height: 0; margin: 0; padding: 0; box-shadow: none; }
  .si-print-table tr { break-inside: avoid; }
}
</style>
