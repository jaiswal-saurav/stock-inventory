<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Cash in the drawer, day by day. Count the cash at closing time and close the day; a closed day is locked.">
      <template #actions>
        <q-btn flat round dense icon="chevron_left" class="tw-text-slate-600" @click="shift(-1)"><q-tooltip>Previous day</q-tooltip></q-btn>
        <q-input v-model="day" class="si-field tw-w-[160px]" outlined dense type="date" :max="todayStr" @update:model-value="load" />
        <q-btn flat round dense icon="chevron_right" class="tw-text-slate-600" :disable="day >= todayStr" @click="shift(1)"><q-tooltip>Next day</q-tooltip></q-btn>
        <q-btn v-if="day !== todayStr" flat no-caps class="si-btn" label="Today" @click="goTo(todayStr)" />
        <template v-if="book && !locked && !book.before_start && canManage">
          <q-btn outline no-caps color="primary" class="si-btn" icon="account_balance" label="Bank deposit / withdrawal" @click="openTransfer" />
          <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="lock" label="Close day" @click="openClose" />
        </template>
        <q-btn v-if="book && book.is_closed && canReopen && book.closed_until === day" outline no-caps color="negative" class="si-btn" icon="lock_open" label="Reopen day" @click="reopen" />
      </template>
    </PageHeader>

    <div v-if="book && book.unclosed_day && book.unclosed_day !== day" class="tw-mb-5 tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-px-4 tw-py-3 tw-flex tw-items-center tw-gap-3 tw-text-sm tw-text-amber-900">
      <q-icon name="warning" size="20px" />
      <span class="tw-flex-1">{{ formatDate(book.unclosed_day) }} has not been closed yet. Count the cash and close it so the next day starts from a checked figure.</span>
      <q-btn flat dense no-caps color="primary" label="Open that day" @click="goTo(book.unclosed_day)" />
    </div>

    <div v-if="!book" class="tw-grid tw-gap-5"><q-skeleton height="110px" class="tw-rounded-card" /><q-skeleton height="300px" class="tw-rounded-card" /></div>
    <template v-else>
      <div v-if="locked && !book.is_closed" class="si-card tw-p-6 tw-mb-5 si-muted">
        The cash book is closed up to {{ formatDate(book.closed_until) }}, so this day is locked: it can't take cash entries or be closed.
        To change it, the owner reopens the closed days after it, starting with {{ formatDate(book.closed_until) }}.
      </div>
      <div v-else-if="book.is_closed && book.closed_until !== day && canReopen" class="tw-mb-5 tw-text-sm si-muted">
        Later days are closed too. To reopen this day, reopen {{ formatDate(book.closed_until) }} first and work backwards.
      </div>
      <div v-if="book.before_start" class="si-card tw-p-6 tw-mb-5 si-muted">
        The cash book starts on {{ formatDate(book.cash_start_date) }}. Change the start date and opening cash in Business settings.
      </div>

      <div class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4 tw-mb-6">
        <StatCard label="Opening cash" :value="formatINR(book.opening_cash)" :loading="loading" icon="wallet" color="#7c3aed" shade="#5b21b6"
                  hint="Closing of the day before" />
        <StatCard label="Cash in" :value="formatINR(book.cash_in)" :loading="loading" icon="south_west" color="#12b76a" shade="#027a48"
                  :hint="`${inCount} entr${inCount === 1 ? 'y' : 'ies'}`" />
        <StatCard label="Cash out" :value="formatINR(book.cash_out)" :loading="loading" icon="north_east" color="#f04438" shade="#b42318"
                  :hint="`${outCount} entr${outCount === 1 ? 'y' : 'ies'}`" />
        <StatCard :label="book.is_closed ? 'Counted at close' : 'Expected in drawer'" :value="formatINR(book.closing_cash)" :loading="loading"
                  icon="point_of_sale" color="#f79009" shade="#b54708" :hint="closingHint" />
      </div>

      <div class="tw-grid tw-gap-5 xl:tw-grid-cols-[1fr_340px]">
        <section class="si-card tw-overflow-hidden tw-min-w-0">
          <div class="tw-flex tw-items-center tw-gap-3 tw-px-5 tw-py-4 tw-border-b tw-border-slate-100">
            <div class="si-section-title">Cash entries · {{ formatDate(book.date) }}</div>
            <StatusBadge class="tw-ml-auto" :label="book.is_closed ? 'Closed' : 'Open'" :tone="book.is_closed ? 'neutral' : 'success'" />
          </div>
          <q-markup-table flat dense class="tw-bg-transparent">
            <thead>
              <tr class="tw-text-left">
                <th class="tw-text-left">Type</th><th class="tw-text-left">Reference</th><th class="tw-text-left">Party / details</th>
                <th class="tw-text-right">In</th><th class="tw-text-right">Out</th><th class="tw-text-right">Balance</th>
              </tr>
            </thead>
            <tbody>
              <tr class="tw-bg-slate-50/70">
                <td colspan="5" class="tw-font-medium">Opening cash</td>
                <td class="tw-text-right tw-font-semibold tw-tabular-nums">{{ formatINR(book.opening_cash) }}</td>
              </tr>
              <tr v-for="(e, i) in rows" :key="i">
                <td><StatusBadge v-bind="sourceBadge(e)" /></td>
                <td>
                  <router-link v-if="link(e)" :to="link(e)" class="tw-font-mono tw-text-brand-600 tw-no-underline">{{ e.reference_no }}</router-link>
                  <span v-else class="tw-font-mono">{{ e.reference_no }}</span>
                </td>
                <td class="tw-max-w-[280px]">
                  <div class="tw-truncate">{{ e.party || '—' }}</div>
                  <div v-if="e.description" class="tw-text-xs si-muted tw-truncate" :title="e.description">{{ describe(e) }}</div>
                </td>
                <td class="tw-text-right tw-tabular-nums tw-text-emerald-700">{{ Number(e.cash_in) ? formatINR(e.cash_in) : '' }}</td>
                <td class="tw-text-right tw-tabular-nums tw-text-red-600">{{ Number(e.cash_out) ? formatINR(e.cash_out) : '' }}</td>
                <td class="tw-text-right tw-tabular-nums">{{ formatINR(e.balance) }}</td>
              </tr>
              <tr v-if="!rows.length"><td colspan="6" class="tw-text-center si-muted tw-py-6">No cash moved on this day.</td></tr>
              <tr class="tw-bg-slate-50/70 tw-font-semibold">
                <td colspan="3">Expected closing cash</td>
                <td class="tw-text-right tw-tabular-nums">{{ formatINR(book.cash_in) }}</td>
                <td class="tw-text-right tw-tabular-nums">{{ formatINR(book.cash_out) }}</td>
                <td class="tw-text-right tw-tabular-nums">{{ formatINR(book.expected_cash) }}</td>
              </tr>
            </tbody>
          </q-markup-table>
        </section>

        <aside class="tw-grid tw-gap-5 tw-content-start">
          <section class="si-card tw-p-5">
            <div class="si-section-title tw-mb-3">Collections today</div>
            <div v-if="!book.collections.length" class="tw-text-sm si-muted">No receipts on this day.</div>
            <div v-for="c in book.collections" :key="c.payment_method_id" class="tw-flex tw-justify-between tw-text-sm tw-py-1">
              <span>{{ c.name }} <span class="si-muted tw-text-xs">· {{ c.count }}</span></span>
              <span class="tw-tabular-nums tw-font-medium">{{ formatINR(c.amount) }}</span>
            </div>
            <div v-if="book.collections.length" class="tw-border-t tw-border-slate-200 tw-mt-2 tw-pt-2 tw-text-sm tw-grid tw-gap-1">
              <div class="tw-flex tw-justify-between"><span class="si-muted">In cash</span><b class="tw-tabular-nums">{{ formatINR(book.collections_cash) }}</b></div>
              <div class="tw-flex tw-justify-between"><span class="si-muted">Online / bank</span><b class="tw-tabular-nums">{{ formatINR(book.collections_other) }}</b></div>
            </div>
          </section>

          <section v-if="book.history.length" class="si-card tw-p-5">
            <div class="si-section-title tw-mb-3">Day close</div>
            <div v-for="h in book.history" :key="h.id" class="tw-text-sm tw-py-2 tw-border-b last:tw-border-0 tw-border-slate-100">
              <div class="tw-flex tw-justify-between">
                <span>Counted <b>{{ formatINR(h.counted_cash) }}</b></span>
                <StatusBadge :label="h.status === 'closed' ? 'Closed' : 'Reopened'" :tone="h.status === 'closed' ? 'neutral' : 'warning'" />
              </div>
              <div class="tw-text-xs si-muted">Expected {{ formatINR(h.expected_cash) }} ·
                <span :class="Number(h.difference) ? (Number(h.difference) < 0 ? 'tw-text-red-600' : 'tw-text-emerald-700') : ''">
                  {{ Number(h.difference) ? `${Number(h.difference) < 0 ? 'short' : 'extra'} ${formatINR(Math.abs(Number(h.difference)))}` : 'matched' }}
                </span>
              </div>
              <div class="tw-text-xs si-muted">by {{ h.closed_by }} · {{ formatDateTime(h.closed_at) }}</div>
              <div v-if="h.note" class="tw-text-xs tw-text-slate-600">“{{ h.note }}”</div>
              <div v-if="h.reopened_at" class="tw-text-xs tw-text-amber-700">Reopened by {{ h.reopened_by }} · {{ formatDateTime(h.reopened_at) }}: {{ h.reopen_reason }}</div>
            </div>
          </section>

          <section v-if="transfers.length" class="si-card tw-p-5">
            <div class="si-section-title tw-mb-3">Bank transfers</div>
            <div v-for="t in transfers" :key="t.id" class="tw-flex tw-items-center tw-gap-2 tw-text-sm tw-py-1.5">
              <div class="tw-flex-1">
                <span class="tw-font-mono">{{ t.number }}</span> · {{ t.kind === 'deposit' ? 'Deposited' : 'Withdrawn' }}
                <div v-if="t.status === 'reversed'" class="tw-text-xs tw-text-red-600">Reversed: {{ t.reversal_reason }}</div>
              </div>
              <span class="tw-tabular-nums" :class="t.status === 'reversed' ? 'tw-line-through tw-text-slate-400' : ''">{{ formatINR(t.amount) }}</span>
              <q-btn v-if="canManage && t.status === 'posted' && !book.is_closed" flat dense round size="sm" icon="undo" color="negative" @click="reverseTransfer(t)">
                <q-tooltip>Reverse</q-tooltip>
              </q-btn>
            </div>
          </section>
        </aside>
      </div>
    </template>

    <!-- Close day -->
    <q-dialog v-model="closeOpen">
      <q-card class="si-dialog tw-max-w-[94vw]" style="width: 440px">
        <q-card-section>
          <div class="tw-text-lg tw-font-semibold">Close {{ book && formatDate(book.date) }}</div>
          <div class="tw-text-xs si-muted">Count the cash in the drawer and enter it. The day's cash entries are then locked.</div>
        </q-card-section>
        <q-card-section class="tw-pt-0 tw-grid tw-gap-2">
          <div class="tw-flex tw-justify-between tw-rounded-xl tw-bg-slate-50 tw-px-4 tw-py-2.5 tw-text-sm">
            <span>Expected in drawer</span><b class="tw-tabular-nums">{{ book && formatINR(book.expected_cash) }}</b>
          </div>
          <q-input v-model="closeForm.counted_cash" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Cash counted *" autofocus
                   :error="!!closeErrors.counted_cash" :error-message="closeErrors.counted_cash" />
          <div v-if="difference !== null && difference !== 0" class="tw-text-sm" :class="difference < 0 ? 'tw-text-red-600' : 'tw-text-emerald-700'">
            {{ difference < 0 ? 'Short by' : 'Extra' }} {{ formatINR(Math.abs(difference / 100).toFixed(2)) }}. Explain it below.
          </div>
          <q-input v-model="closeForm.note" class="si-field" outlined dense label="Note" :error="!!closeErrors.note" :error-message="closeErrors.note" />
        </q-card-section>
        <q-card-actions align="right" class="tw-px-4 tw-pb-4">
          <q-btn flat no-caps label="Cancel" color="grey-8" v-close-popup />
          <q-btn unelevated no-caps color="primary" icon="lock" label="Close day" class="si-btn si-btn-primary" :loading="busy" @click="closeDay" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Bank transfer -->
    <q-dialog v-model="transferOpen">
      <q-card class="si-dialog tw-max-w-[94vw]" style="width: 460px">
        <q-card-section>
          <div class="tw-text-lg tw-font-semibold">Cash and bank</div>
          <div class="tw-text-xs si-muted">Cash taken to the bank, or cash brought from the bank to the shop.</div>
        </q-card-section>
        <q-card-section class="tw-pt-0 tw-grid tw-gap-2">
          <q-btn-toggle v-model="transferForm.kind" no-caps unelevated rounded toggle-color="primary" color="grey-2" text-color="grey-8" class="tw-self-start"
                        :options="[{ label: 'Deposit to bank', value: 'deposit' }, { label: 'Withdraw from bank', value: 'withdrawal' }]" />
          <q-input v-model="transferForm.amount" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Amount *" autofocus
                   :error="!!transferErrors.amount" :error-message="transferErrors.amount" />
          <q-input v-model="transferForm.reference_no" class="si-field" outlined dense label="Slip / reference no."
                   :error="!!transferErrors.reference_no" :error-message="transferErrors.reference_no" />
          <q-input v-model="transferForm.notes" class="si-field" outlined dense label="Notes" />
        </q-card-section>
        <q-card-actions align="right" class="tw-px-4 tw-pb-4">
          <q-btn flat no-caps label="Cancel" color="grey-8" v-close-popup />
          <q-btn unelevated no-caps color="primary" label="Save" class="si-btn si-btn-primary" :loading="busy" @click="saveTransfer" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatDateTime, formatINR } from '@/utils/format'
import { toPaise } from '@/utils/money'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { badge } from '@/pages/sales/sales'
import { today } from '@/pages/receivables/receivables'
import { SOURCE } from './cash'

function addDays (iso, n) {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

export default {
  name: 'CashBookPage',
  components: { PageHeader, StatCard, StatusBadge },
  data () {
    const t = today()
    return {
      SOURCE, todayStr: t, day: this.$route.query.date || t, book: null, loading: false, transfers: [], busy: false,
      closeOpen: false, closeForm: {}, closeErrors: {}, closeKey: null,
      transferOpen: false, transferForm: {}, transferErrors: {}, transferKey: null
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('cashbook.manage') },
    canReopen () { return this.authStore.can('cashbook.reopen') },
    // The cash book is closed up to `closed_until`: no cash entries or closes on or before it.
    locked () { return !!(this.book && this.book.closed_until && this.day <= this.book.closed_until) },
    rows () {
      let bal = Number(this.book.opening_cash)
      return this.book.entries.map(e => {
        bal += Number(e.cash_in) - Number(e.cash_out)
        return { ...e, balance: bal.toFixed(2) }
      })
    },
    inCount () { return this.book.entries.filter(e => Number(e.cash_in)).length },
    outCount () { return this.book.entries.filter(e => Number(e.cash_out)).length },
    closingHint () {
      const c = this.book.close
      if (!c) return 'Opening + in − out'
      const d = Number(c.difference)
      return d ? `${d < 0 ? 'Short' : 'Extra'} ${formatINR(Math.abs(d))} vs expected` : 'Matched the expected cash'
    },
    difference () {
      const p = toPaise(this.closeForm.counted_cash)
      if (this.closeForm.counted_cash === '' || !Number.isFinite(p)) return null
      return p - toPaise(this.book.expected_cash)
    }
  },
  created () { this.load() },
  methods: {
    formatDate,
    formatDateTime,
    formatINR,
    sourceBadge (e) {
      if (e.source === 'expense') return Number(e.cash_in) ? { label: 'Other income', tone: 'success' } : { label: 'Expense', tone: 'brand' }
      return badge(SOURCE, e.source)
    },
    shift (n) { this.goTo(addDays(this.day, n)) },
    goTo (d) {
      this.day = d > this.todayStr ? this.todayStr : d
      this.load()
    },
    async load () {
      if (!this.day) return
      this.$router.replace({ query: { date: this.day } }).catch(() => {})
      this.loading = true
      try {
        const [book, transfers] = await Promise.all([
          api.get('/cash-book', { params: { date: this.day } }),
          api.get('/cash-transfers', { params: { date_from: this.day, date_to: this.day, page_size: 100 } })
        ])
        this.book = book.data.data
        this.transfers = transfers.data.items
      } catch (err) { notifyError(err) } finally { this.loading = false }
    },
    link (e) {
      if (e.reference_type === 'customer_payment') return { name: 'print-receipt', params: { id: e.reference_id } }
      return null
    },
    describe (e) {
      if (e.source === 'transfer' || e.source === 'transfer_reversal') return e.description === 'deposit' ? 'Deposited to bank' : 'Withdrawn from bank'
      return e.description
    },
    openClose () {
      this.closeErrors = {}
      this.closeKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.closeForm = { counted_cash: '', note: '' }
      this.closeOpen = true
    },
    async closeDay () {
      this.closeErrors = {}
      if (this.closeForm.counted_cash === '') { this.closeErrors.counted_cash = 'Enter the cash counted'; return }
      this.busy = true
      try {
        const { data } = await api.post('/cash-book/close', { date: this.day, counted_cash: this.closeForm.counted_cash, note: this.closeForm.note || null },
          withIdempotency({}, this.closeKey))
        this.book = { ...data.data, unclosed_day: null }
        this.closeOpen = false
        this.$q.notify({ type: 'positive', message: `${formatDate(this.day)} closed` })
        this.load()
      } catch (err) {
        this.closeErrors = err.details || {}
        if (!Object.keys(this.closeErrors).length) notifyError(err)
      } finally { this.busy = false }
    },
    reopen () {
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Reopen ${formatDate(this.day)}?`,
        message: 'Cash entries on this day can be added or reversed again until it is closed once more. The reason is recorded. Give a reason:',
        prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Reopen day', color: 'negative' }
      }).onOk(async reason => {
        try {
          await api.post('/cash-book/reopen', { date: this.day, reason: reason.trim() }, withIdempotency({}, key))
          this.$q.notify({ type: 'positive', message: `${formatDate(this.day)} reopened` })
          this.load()
        } catch (err) { notifyError(err) }
      })
    },
    openTransfer () {
      this.transferErrors = {}
      this.transferKey = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.transferForm = { kind: 'deposit', amount: '', reference_no: '', notes: '' }
      this.transferOpen = true
    },
    async saveTransfer () {
      this.transferErrors = {}
      this.busy = true
      try {
        const f = this.transferForm
        await api.post('/cash-transfers', { kind: f.kind, amount: f.amount, transfer_date: this.day, reference_no: f.reference_no || null, notes: f.notes || null },
          withIdempotency({}, this.transferKey))
        this.transferOpen = false
        this.$q.notify({ type: 'positive', message: f.kind === 'deposit' ? 'Deposit recorded' : 'Withdrawal recorded' })
        this.load()
      } catch (err) {
        this.transferErrors = err.details || {}
        notifyError(err)
      } finally { this.busy = false }
    },
    reverseTransfer (t) {
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Reverse ${t.number}?`,
        message: 'An opposite entry is made today. Give a reason:',
        prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Reverse', color: 'negative' }
      }).onOk(async reason => {
        try {
          await api.post(`/cash-transfers/${t.id}/reverse`, { reason: reason.trim() }, withIdempotency({}, key))
          this.load()
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
