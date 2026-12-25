<template>
  <div class="si-print-root">
    <!-- Toolbar (not printed) -->
    <div class="si-no-print tw-sticky tw-top-0 tw-z-10 tw-bg-white/95 tw-backdrop-blur tw-border-b tw-border-slate-200 tw-shadow-sm">
      <div class="tw-max-w-[900px] tw-mx-auto tw-px-4 tw-py-3 tw-flex tw-flex-wrap tw-items-center tw-gap-3">
        <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Back" @click="goBack" />
        <div class="tw-mr-auto tw-font-semibold tw-text-slate-900">Customer statement</div>
        <q-btn v-if="st" outline no-caps class="si-btn si-btn-whatsapp" icon="chat" label="WhatsApp" @click="shareWhatsApp" />
        <q-input v-model="from" class="si-field tw-w-[150px]" outlined dense type="date" stack-label label="From" @update:model-value="load" />
        <q-input v-model="to" class="si-field tw-w-[150px]" outlined dense type="date" stack-label label="To" @update:model-value="load" />
        <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print" label="Print / Save as PDF"
               :disable="!st" @click="print" />
      </div>
      <div class="tw-max-w-[900px] tw-mx-auto tw-px-4 tw-pb-2 tw-text-xs si-muted">
        To save a PDF, choose <b>Save as PDF</b> as the printer. Then attach it to WhatsApp or email.
      </div>
    </div>

    <div v-if="loading && !st" class="si-no-print tw-flex tw-justify-center tw-py-24"><q-spinner size="40px" color="primary" /></div>

    <!-- A4 sheet -->
    <div v-if="st" class="si-sheet">
      <header class="tw-flex tw-justify-between tw-gap-6 tw-pb-4 tw-border-b-2 tw-border-slate-800">
        <div>
          <div class="tw-text-xl tw-font-bold tw-text-slate-900">{{ st.business.name }}</div>
          <div v-if="st.business.address" class="tw-text-xs tw-text-slate-600 tw-mt-0.5">{{ st.business.address }}</div>
          <div class="tw-text-xs tw-text-slate-600">
            <span v-if="st.business.gstin">GSTIN {{ st.business.gstin }}</span>
            <span v-if="st.business.phone"> · {{ st.business.phone }}</span>
          </div>
        </div>
        <div class="tw-text-right">
          <div class="tw-text-lg tw-font-bold tw-uppercase tw-tracking-wide tw-text-slate-800">Statement of account</div>
          <div class="tw-text-xs tw-text-slate-600">{{ formatDate(st.date_from) }} to {{ formatDate(st.date_to) }}</div>
          <div class="tw-text-xs tw-text-slate-500">Printed {{ formatDate(st.generated_on) }}</div>
        </div>
      </header>

      <section class="tw-flex tw-justify-between tw-gap-6 tw-py-4">
        <div>
          <div class="tw-text-[11px] tw-uppercase tw-tracking-wide tw-text-slate-500">Customer</div>
          <div class="tw-font-semibold tw-text-slate-900">{{ st.customer.name }} <span class="tw-font-normal tw-text-slate-500">({{ st.customer.code }})</span></div>
          <div class="tw-text-xs tw-text-slate-600">{{ customerAddress }}</div>
          <div class="tw-text-xs tw-text-slate-600">
            <span v-if="st.customer.gstin">GSTIN {{ st.customer.gstin }}</span><span v-if="st.customer.phone"> · {{ st.customer.phone }}</span>
          </div>
        </div>
        <div class="si-box">
          <div class="tw-text-[11px] tw-uppercase tw-tracking-wide tw-text-slate-500">{{ closingLabel }}</div>
          <div class="tw-text-2xl tw-font-bold tw-tabular-nums">{{ formatINR(Math.abs(Number(st.closing_balance))) }}</div>
          <div class="tw-text-xs tw-text-slate-500">as on {{ formatDate(st.date_to) }}</div>
        </div>
      </section>

      <table class="si-print-table">
        <thead>
          <tr><th>Date</th><th>Particulars</th><th>Reference</th><th class="num">Debit (+)</th><th class="num">Credit (−)</th><th class="num">Balance</th></tr>
        </thead>
        <tbody>
          <tr class="tw-bg-slate-50">
            <td class="nowrap">{{ formatDate(st.date_from) }}</td><td colspan="4"><b>Balance brought forward</b></td>
            <td class="num"><b>{{ formatINR(st.opening_balance) }}</b></td>
          </tr>
          <tr v-for="(e, i) in st.entries" :key="i">
            <td class="nowrap">{{ formatDate(e.entry_date) }}</td>
            <td>{{ e.narration || ENTRY[e.entry_type] || e.entry_type }}</td>
            <td class="tw-font-mono nowrap">{{ e.reference_no || '' }}</td>
            <td class="num">{{ Number(e.debit) ? formatINR(e.debit) : '' }}</td>
            <td class="num">{{ Number(e.credit) ? formatINR(e.credit) : '' }}</td>
            <td class="num">{{ formatINR(e.balance) }}</td>
          </tr>
          <tr v-if="!st.entries.length"><td colspan="6" class="tw-text-center tw-text-slate-500 tw-py-4">No transactions in this period.</td></tr>
        </tbody>
        <tfoot>
          <tr>
            <td colspan="3"><b>Total for the period / closing balance</b></td>
            <td class="num"><b>{{ formatINR(st.total_debit) }}</b></td>
            <td class="num"><b>{{ formatINR(st.total_credit) }}</b></td>
            <td class="num"><b>{{ formatINR(st.closing_balance) }}</b></td>
          </tr>
        </tfoot>
      </table>

      <template v-if="st.open_bills.length">
        <div class="tw-mt-6 tw-mb-2 tw-font-semibold tw-text-slate-800">Bills still to be paid (as of today)</div>
        <table class="si-print-table">
          <thead><tr><th>Bill</th><th>Date</th><th>Due</th><th class="num">Overdue (days)</th><th class="num">Bill amount</th><th class="num">Paid</th><th class="num">Outstanding</th></tr></thead>
          <tbody>
            <tr v-for="b in st.open_bills" :key="b.id">
              <td class="tw-font-mono nowrap">{{ b.number }}</td><td class="nowrap">{{ formatDate(b.entry_date) }}</td><td class="nowrap">{{ formatDate(b.due_date) }}</td>
              <td class="num">{{ b.overdue_days || '' }}</td><td class="num">{{ formatINR(b.amount) }}</td><td class="num">{{ formatINR(b.paid) }}</td>
              <td class="num"><b>{{ formatINR(b.outstanding) }}</b></td>
            </tr>
          </tbody>
          <tfoot><tr><td colspan="6"><b>Total outstanding</b></td><td class="num"><b>{{ formatINR(openTotal) }}</b></td></tr></tfoot>
        </table>
      </template>
      <div v-if="Number(st.advance)" class="tw-mt-4 tw-text-sm">Advance received, not yet used against a bill: <b>{{ formatINR(st.advance) }}</b></div>

      <footer class="tw-mt-10 tw-pt-3 tw-border-t tw-border-slate-300 tw-text-[11px] tw-text-slate-500 tw-flex tw-justify-between">
        <span>Please report any difference within 15 days. Kindly pay the outstanding by the due dates.</span>
        <span>Computer-generated statement · {{ st.business.name }}</span>
      </footer>
    </div>
  </div>
</template>

<script>
import { api, notifyError } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'

import { whatsappLink } from './receivables'

const STYLE_ID = 'si-customer-statement-style'

export default {
  name: 'CustomerStatementPage',
  data () {
    return {
      st: null,
      loading: false,
      from: this.$route.query.from || '',
      to: this.$route.query.to || '',
      ENTRY: { opening: 'Opening balance', invoice: 'Bill', invoice_cancel: 'Bill cancelled', payment: 'Receipt', payment_reversal: 'Receipt reversed', credit_note: 'Credit note (goods returned)', refund: 'Refund' }
    }
  },
  computed: {
    customerAddress () {
      const s = this.st.customer
      return [s.address_line1, s.address_line2, s.city, s.state, s.pincode].filter(Boolean).join(', ')
    },
    closingLabel () { return Number(this.st.closing_balance) < 0 ? 'Advance with us' : 'Balance due from you' },
    openTotal () { return this.st.open_bills.reduce((s, b) => s + Number(b.outstanding), 0).toFixed(2) }
  },
  created () {
    let el = document.getElementById(STYLE_ID)
    if (!el) {
      el = document.createElement('style')
      el.id = STYLE_ID
      document.head.appendChild(el)
    }
    el.textContent = '@page { size: A4; margin: 12mm; }'
    this.load()
  },
  beforeUnmount () { document.getElementById(STYLE_ID)?.remove() },
  methods: {
    formatDate,
    formatINR,
    async load () {
      this.loading = true
      try {
        const params = {}
        if (this.from) params.date_from = this.from
        if (this.to) params.date_to = this.to
        const { data } = await api.get(`/customers/${this.$route.params.id}/statement`, { params })
        this.st = data.data
        this.from = this.st.date_from
        this.to = this.st.date_to
        document.title = `Statement ${this.st.customer.name} ${this.st.date_from} to ${this.st.date_to}`
        this.$router.replace({ query: { from: this.from, to: this.to } }).catch(() => {})
      } catch (err) {
        notifyError(err)
      } finally {
        this.loading = false
      }
    },
    print () { window.print() },
    shareWhatsApp () {
      const st = this.st
      const text = `Dear ${st.customer.name},\n\nPlease find your statement of account from ${formatDate(st.date_from)} to ` +
        `${formatDate(st.date_to)} attached. Balance as on ${formatDate(st.date_to)}: ${formatINR(st.closing_balance)}` +
        (Number(st.overdue) ? ` (of which ${formatINR(st.overdue)} is overdue)` : '') + `.\n\nThank you,\n${st.business.name}`
      window.open(whatsappLink(st.customer.phone, text), '_blank', 'noopener')
    },
    goBack () {
      if (window.history.length > 1) this.$router.back()
      else this.$router.push({ name: 'customer-detail', params: { id: this.$route.params.id } })
    }
  }
}
</script>

<style scoped>
.si-print-root { min-height: 100vh; background: #eef1f6; padding-bottom: 32px; }
.si-sheet { width: 210mm; max-width: calc(100vw - 16px); min-height: 297mm; margin: 24px auto; padding: 14mm; background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .06), 0 20px 40px -12px rgba(15, 23, 42, .25); color: #0f172a; font-size: 12px; }
.si-btn-whatsapp { color: #128c4a; }
.si-box { border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px 14px; text-align: right; min-width: 200px; }
.si-print-table { width: 100%; border-collapse: collapse; }
.si-print-table th { text-align: left; font-size: 10.5px; text-transform: uppercase; letter-spacing: .03em; color: #475569;
  border-bottom: 1.5px solid #334155; padding: 6px 6px; }
.si-print-table td { border-bottom: 1px solid #e2e8f0; padding: 5px 6px; vertical-align: top; }
.si-print-table tfoot td { border-top: 1.5px solid #334155; border-bottom: none; }
.si-print-table .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.si-print-table .nowrap { white-space: nowrap; }
@media (max-width: 640px) { .si-sheet { padding: 12px; min-height: 0; overflow-x: auto; } }
@media print {
  .si-no-print { display: none !important; }
  .si-print-root { background: none; min-height: 0; padding: 0; }
  .si-sheet { width: auto; max-width: none; min-height: 0; margin: 0; padding: 0; box-shadow: none; }
  .si-print-table tr { break-inside: avoid; }
}
</style>
