<template>
  <div class="si-print-root">
    <div class="si-no-print tw-sticky tw-top-0 tw-z-10 tw-bg-white/95 tw-backdrop-blur tw-border-b tw-border-slate-200 tw-shadow-sm">
      <div class="tw-max-w-[900px] tw-mx-auto tw-px-4 tw-py-3 tw-flex tw-flex-wrap tw-items-center tw-gap-3">
        <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Back" @click="goBack" />
        <div class="tw-mr-auto tw-font-semibold tw-text-slate-900">{{ p ? `Receipt ${p.number}` : 'Receipt' }}</div>
        <q-btn-toggle v-model="format" no-caps unelevated rounded toggle-color="primary" color="white" text-color="grey-8"
                      :options="[{ label: 'A4', value: 'a4' }, { label: '80 mm receipt', value: 'thermal' }]" @update:model-value="setFormat" />
        <q-btn v-if="p" outline no-caps class="si-btn si-btn-whatsapp" icon="chat" label="WhatsApp" @click="shareWhatsApp" />
        <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print" label="Print / Save as PDF" :disable="!p" @click="print" />
      </div>
    </div>

    <div v-if="!p" class="si-no-print tw-flex tw-justify-center tw-py-24"><q-spinner size="40px" color="primary" /></div>

    <div v-else-if="format === 'a4'" class="si-sheet">
      <div v-if="reversed" class="si-watermark">REVERSED</div>
      <header class="tw-flex tw-justify-between tw-gap-6 tw-pb-3 tw-border-b-2 tw-border-slate-800">
        <div>
          <div class="tw-text-xl tw-font-bold tw-text-slate-900">{{ s.legal_name || s.name }}</div>
          <div v-if="s.address" class="tw-text-xs tw-text-slate-600 tw-mt-0.5">{{ s.address }}</div>
          <div class="tw-text-xs tw-text-slate-600">
            <span v-if="s.gstin">GSTIN {{ s.gstin }}</span><span v-if="s.phone"> · {{ s.phone }}</span>
          </div>
        </div>
        <div class="tw-text-right">
          <div class="tw-text-lg tw-font-bold tw-uppercase tw-tracking-wide tw-text-slate-800">Payment receipt</div>
          <div class="tw-text-xs tw-text-slate-600">No. <b class="tw-font-mono">{{ p.number }}</b></div>
          <div class="tw-text-xs tw-text-slate-600">Date {{ formatDate(p.payment_date) }}</div>
        </div>
      </header>

      <section class="tw-py-6 tw-text-[13px] tw-leading-7">
        Received with thanks from <b>{{ p.customer.name }}</b> ({{ p.customer.code }})
        the sum of <b>{{ formatINR(p.amount) }}</b> <span class="tw-text-slate-600">({{ words }})</span>
        by <b>{{ p.payment_method.name }}</b><span v-if="p.reference_no">, reference <b>{{ p.reference_no }}</b></span>.
        <div v-if="p.notes" class="tw-text-slate-600">Note: {{ p.notes }}</div>
      </section>

      <table class="si-print-table">
        <thead><tr><th>Against</th><th>Date</th><th class="num">Amount applied</th></tr></thead>
        <tbody>
          <tr v-for="a in applied" :key="a.id">
            <td class="tw-font-mono">{{ a.reference_no }}</td><td>{{ formatDate(a.entry_date) }}</td><td class="num">{{ formatINR(a.amount) }}</td>
          </tr>
          <tr v-if="Number(p.unallocated)">
            <td colspan="2">Kept as advance for future bills</td><td class="num">{{ formatINR(p.unallocated) }}</td>
          </tr>
        </tbody>
        <tfoot><tr><td colspan="2"><b>Total received</b></td><td class="num"><b>{{ formatINR(p.amount) }}</b></td></tr></tfoot>
      </table>

      <div class="tw-mt-4 tw-text-sm">
        Balance after this receipt:
        <b>{{ Number(p.balance_after) < 0 ? `${formatINR(-Number(p.balance_after))} advance` : formatINR(p.balance_after) }}</b>
        <span class="tw-text-slate-500 tw-text-xs"> (as of today)</span>
      </div>
      <div v-if="reversed" class="tw-mt-3 tw-text-sm tw-text-red-700">This receipt was reversed on {{ formatDate(p.reversal_date) }}: {{ p.reversal_reason }}</div>

      <footer class="tw-mt-16 tw-flex tw-justify-between tw-items-end tw-text-xs tw-text-slate-600">
        <span>Computer-generated receipt · received by {{ p.created_by || '—' }}</span>
        <span class="tw-text-center">For {{ s.legal_name || s.name }}<br><br><br>Authorised signatory</span>
      </footer>
    </div>

    <div v-else class="si-roll">
      <div class="tw-text-center tw-font-bold">{{ s.legal_name || s.name }}</div>
      <div v-if="s.address" class="tw-text-center">{{ s.address }}</div>
      <div v-if="s.phone" class="tw-text-center">{{ s.phone }}</div>
      <div class="si-rule" />
      <div class="tw-text-center tw-font-bold">PAYMENT RECEIPT{{ reversed ? ' (REVERSED)' : '' }}</div>
      <div>No: {{ p.number }}</div>
      <div>Date: {{ formatDate(p.payment_date) }}</div>
      <div>From: {{ p.customer.name }}</div>
      <div class="si-rule" />
      <div class="tw-flex tw-justify-between"><span>Amount</span><b>{{ formatINR(p.amount) }}</b></div>
      <div class="tw-flex tw-justify-between"><span>Mode</span><span>{{ p.payment_method.name }}</span></div>
      <div v-if="p.reference_no" class="tw-flex tw-justify-between"><span>Ref</span><span>{{ p.reference_no }}</span></div>
      <div class="si-rule" />
      <div v-for="a in applied" :key="a.id" class="tw-flex tw-justify-between"><span>{{ a.reference_no }}</span><span>{{ formatINR(a.amount) }}</span></div>
      <div v-if="Number(p.unallocated)" class="tw-flex tw-justify-between"><span>Advance</span><span>{{ formatINR(p.unallocated) }}</span></div>
      <div class="si-rule" />
      <div class="tw-flex tw-justify-between"><span>Balance now</span><b>{{ formatINR(p.balance_after) }}</b></div>
      <div class="tw-text-center tw-mt-2">Thank you!</div>
    </div>
  </div>
</template>

<script>
import { api, notifyError } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import { whatsappLink } from './receivables'

const STYLE_ID = 'si-receipt-print-style'
const PAGE = { a4: '@page { size: A4; margin: 12mm; }', thermal: '@page { size: 80mm auto; margin: 3mm; }' }

export default {
  name: 'ReceiptPrintPage',
  data () {
    return { p: null, format: this.$route.query.format === 'thermal' ? 'thermal' : 'a4' }
  },
  computed: {
    s () { return this.p.seller },
    reversed () { return this.p.status === 'reversed' },
    applied () { return this.p.allocations.filter(a => !a.voided || this.reversed) },
    words () { return this.p.amount_in_words }
  },
  created () {
    this.applyPageStyle()
    this.load()
  },
  beforeUnmount () { document.getElementById(STYLE_ID)?.remove() },
  methods: {
    formatDate,
    formatINR,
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
        const { data } = await api.get(`/payments/${this.$route.params.id}`)
        this.p = data.data
        // No size chosen: use the business default (Business settings → bill print size).
        if (!this.$route.query.format && data.data.print_format === 'thermal' && this.format !== 'thermal') {
          this.format = 'thermal'
          this.applyPageStyle()
        }
        document.title = `Receipt ${this.p.number} ${this.p.customer.name}`
      } catch (err) { notifyError(err) }
    },
    print () { window.print() },
    shareWhatsApp () {
      const p = this.p
      const bills = this.applied.filter(a => !a.voided).map(a => a.reference_no).join(', ')
      const text = `Dear ${p.customer.name},\n\nWe have received ${formatINR(p.amount)} by ${p.payment_method.name} on ` +
        `${formatDate(p.payment_date)} (receipt ${p.number})` + (bills ? ` against ${bills}` : '') + '.\n' +
        `Your balance now is ${formatINR(p.balance_after)}.\n\nThank you,\n${p.seller.name}`
      window.open(whatsappLink(p.customer.phone, text), '_blank', 'noopener')
    },
    goBack () {
      if (window.history.length > 1) this.$router.back()
      else this.$router.push({ name: 'receipts' })
    }
  }
}
</script>

<style scoped>
.si-print-root { min-height: 100vh; background: #eef1f6; padding-bottom: 32px; }
.si-sheet { position: relative; width: 210mm; max-width: calc(100vw - 16px); min-height: 148mm; margin: 24px auto; padding: 12mm; background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .06), 0 20px 40px -12px rgba(15, 23, 42, .25); color: #0f172a; font-size: 12px; overflow: hidden; }
.si-watermark { position: absolute; top: 45%; left: 50%; transform: translate(-50%, -50%) rotate(-24deg); font-size: 90px; font-weight: 800;
  color: rgba(220, 38, 38, .12); letter-spacing: .08em; pointer-events: none; }
.si-print-table { width: 100%; border-collapse: collapse; }
.si-print-table th { text-align: left; font-size: 10px; text-transform: uppercase; letter-spacing: .03em; color: #475569;
  border-bottom: 1.5px solid #334155; border-top: 1.5px solid #334155; padding: 5px; }
.si-print-table td { border-bottom: 1px solid #e2e8f0; padding: 4px 5px; }
.si-print-table tfoot td { border-top: 1.5px solid #334155; border-bottom: 1.5px solid #334155; }
.si-print-table .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.si-roll { width: 74mm; margin: 24px auto; padding: 4mm; background: #fff; color: #000; font-family: ui-monospace, Menlo, Consolas, monospace;
  font-size: 11.5px; line-height: 1.35; box-shadow: 0 10px 30px -10px rgba(15, 23, 42, .3); }
.si-rule { border-top: 1px dashed #000; margin: 4px 0; }
.si-btn-whatsapp { color: #128c4a; }
@media print {
  .si-no-print { display: none !important; }
  .si-print-root { background: none; min-height: 0; padding: 0; }
  .si-sheet { width: auto; max-width: none; min-height: 0; margin: 0; padding: 0; box-shadow: none; }
  .si-roll { width: auto; margin: 0; padding: 0; box-shadow: none; }
}
</style>
