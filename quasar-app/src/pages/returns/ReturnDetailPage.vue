<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1300px] tw-mx-auto">
    <div v-if="!gr" class="tw-grid tw-gap-5">
      <q-skeleton height="80px" class="tw-rounded-card" />
      <q-skeleton height="320px" class="tw-rounded-card" />
    </div>
    <template v-else>
      <PageHeader :title="`Return ${gr.number}`" :subtitle="subtitle">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Returns" :to="{ name: 'goods-returns' }" />
          <q-btn v-if="draft && canCreate" flat no-caps color="negative" class="si-btn" icon="block" label="Cancel return" @click="cancelReturn" />
          <q-btn v-if="draft && canCreate" outline no-caps color="primary" class="si-btn" icon="edit" label="Edit items" @click="editOpen = true" />
          <q-btn v-if="approved" outline no-caps color="primary" class="si-btn" icon="print" label="Credit note"
                 :to="{ name: 'print-credit-note', params: { id: gr.id } }" />
          <q-btn v-if="approved && canRefund && creditLeft > 0" outline no-caps color="primary" class="si-btn" icon="currency_exchange"
                 label="Refund" @click="refundOpen = true" />
          <q-btn v-if="draft && canApprove" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="task_alt"
                 label="Approve" :disable="gr.pending_inspection > 0" @click="approve">
            <q-tooltip v-if="gr.pending_inspection">Inspect every item first</q-tooltip>
          </q-btn>
        </template>
      </PageHeader>

      <!-- Progress -->
      <div class="si-card tw-p-5 tw-mb-5">
        <div class="tw-grid tw-grid-cols-3 tw-gap-3">
          <div v-for="(s, i) in steps" :key="s.label" class="tw-flex tw-items-center tw-gap-3">
            <div class="tw-h-9 tw-w-9 tw-rounded-full tw-flex tw-items-center tw-justify-center tw-shrink-0 tw-shadow-bevel"
                 :class="s.done ? 'tw-bg-emerald-500 tw-text-white' : (s.current ? 'tw-bg-brand-600 tw-text-white' : 'tw-bg-slate-100 tw-text-slate-400')">
              <q-icon :name="s.done ? 'check' : s.icon" size="18px" />
            </div>
            <div class="tw-min-w-0">
              <div class="tw-text-sm tw-font-semibold tw-text-slate-800">{{ i + 1 }}. {{ s.label }}</div>
              <div class="tw-text-xs si-muted tw-truncate">{{ s.note }}</div>
            </div>
          </div>
        </div>
        <div v-if="gr.status === 'cancelled'" class="tw-mt-4 tw-rounded-xl tw-bg-slate-50 tw-ring-1 tw-ring-slate-200 tw-px-4 tw-py-2.5 tw-text-sm">
          Cancelled {{ formatDateTime(gr.cancelled_at) }} by {{ gr.cancelled_by }}: {{ gr.cancel_reason }}
        </div>
      </div>

      <div class="tw-grid tw-gap-5 xl:tw-grid-cols-[1fr_340px]">
        <section class="si-card tw-overflow-hidden tw-min-w-0">
          <div class="tw-flex tw-items-center tw-gap-3 tw-px-5 tw-py-4 tw-border-b tw-border-slate-100">
            <div class="si-section-title">Items</div>
            <div class="tw-ml-auto tw-flex tw-gap-2">
              <template v-if="draft && canInspect">
                <q-btn v-if="!inspecting" outline no-caps color="primary" class="si-btn" icon="fact_check"
                       :label="gr.pending_inspection ? 'Inspect items' : 'Change inspection'" @click="startInspect" />
                <template v-else>
                  <q-btn flat no-caps class="si-btn" label="Cancel" @click="inspecting = false" />
                  <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="save" label="Save inspection"
                         :loading="busy" @click="saveInspection" />
                </template>
              </template>
            </div>
          </div>
          <div class="tw-divide-y tw-divide-slate-100">
            <div v-for="l in gr.lines" :key="l.id" class="tw-px-5 tw-py-3">
              <div class="tw-flex tw-flex-wrap tw-items-start tw-gap-3">
                <div class="tw-flex-1 tw-min-w-[200px]">
                  <div class="tw-font-medium tw-text-slate-800">{{ l.product_name }}
                    <span v-if="l.design_no" class="si-muted tw-text-xs">· {{ l.design_no }}</span></div>
                  <div class="tw-text-xs si-muted">
                    <router-link :to="{ name: 'bundle-detail', params: { id: l.bundle_id } }" class="tw-font-mono tw-text-brand-600 tw-no-underline">{{ l.bundle_code }}</router-link>
                    · {{ l.pieces }} of {{ l.sold_pieces }} pcs · {{ formatINR(l.rate_per_piece) }}/pc · GST {{ Number(l.gst_rate) }}%
                  </div>
                </div>
                <div class="tw-text-right">
                  <div class="tw-font-semibold tw-tabular-nums">{{ formatINR(l.line_total) }}</div>
                  <div class="tw-text-xs si-muted">taxable {{ formatINR(l.taxable_amount) }}</div>
                </div>
              </div>
              <div v-if="inspecting" class="tw-mt-2 tw-grid sm:tw-grid-cols-[auto_1fr] tw-gap-3 tw-items-center">
                <q-btn-toggle v-model="inspection[l.id].condition" dense no-caps unelevated rounded toggle-color="primary" color="grey-2" text-color="grey-8"
                              :options="conditionOptions" />
                <q-input v-model="inspection[l.id].note" class="si-field" outlined dense placeholder="Note (optional)" hide-bottom-space />
              </div>
              <div v-else class="tw-mt-1.5 tw-flex tw-flex-wrap tw-items-center tw-gap-2 tw-text-xs">
                <StatusBadge v-bind="badge(RETURN_CONDITION, l.condition)" />
                <span v-if="l.inspected_by" class="si-muted">by {{ l.inspected_by }} · {{ formatDateTime(l.inspected_at) }}</span>
                <span v-if="l.inspection_note" class="tw-text-slate-600">“{{ l.inspection_note }}”</span>
              </div>
            </div>
          </div>
          <div v-if="draft" class="tw-px-5 tw-py-3 tw-bg-slate-50/70 tw-text-xs si-muted">
            Good items go back to available stock; damaged items to damaged stock; supplier-return items are kept aside (quarantined).
            Stock moves only when the return is approved.
          </div>
        </section>

        <aside class="tw-grid tw-gap-5 tw-content-start">
          <section class="si-card tw-p-5">
            <div class="si-section-title tw-mb-3">Value</div>
            <dl class="tw-m-0 tw-grid tw-gap-1.5 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Taxable</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.taxable_amount) }}</dd></div>
              <div v-if="Number(gr.cgst_amount)" class="tw-flex tw-justify-between"><dt class="si-muted">CGST</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.cgst_amount) }}</dd></div>
              <div v-if="Number(gr.sgst_amount)" class="tw-flex tw-justify-between"><dt class="si-muted">SGST</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.sgst_amount) }}</dd></div>
              <div v-if="Number(gr.igst_amount)" class="tw-flex tw-justify-between"><dt class="si-muted">IGST</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.igst_amount) }}</dd></div>
              <div v-if="Number(gr.round_off)" class="tw-flex tw-justify-between"><dt class="si-muted">Round off</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.round_off) }}</dd></div>
              <div class="tw-flex tw-justify-between tw-border-t tw-border-slate-200 tw-pt-2 tw-mt-1 tw-text-base tw-font-bold">
                <dt>Total</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.total) }}</dd>
              </div>
            </dl>
            <div class="tw-text-xs si-muted tw-mt-2">{{ gr.pieces }} pcs in {{ gr.line_count }} item{{ gr.line_count === 1 ? '' : 's' }}</div>
          </section>

          <section v-if="gr.settlement" class="si-card tw-p-5">
            <div class="si-section-title tw-mb-1">Credit note {{ gr.credit_note_no }}</div>
            <div class="tw-text-xs si-muted tw-mb-3">{{ formatDate(gr.credit_note_date) }} · approved by {{ gr.approved_by }}</div>
            <dl class="tw-m-0 tw-grid tw-gap-1.5 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Taken off {{ gr.invoice.number }}</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.settlement.applied_to_bill) }}</dd></div>
              <div v-if="Number(gr.settlement.applied_to_other_bills)" class="tw-flex tw-justify-between"><dt class="si-muted">Taken off other bills</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.settlement.applied_to_other_bills) }}</dd></div>
              <div v-if="Number(gr.settlement.refunded)" class="tw-flex tw-justify-between"><dt class="si-muted">Refunded</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.settlement.refunded) }}</dd></div>
              <div class="tw-flex tw-justify-between tw-font-semibold"><dt>Credit left with customer</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(gr.settlement.credit_left) }}</dd></div>
            </dl>
            <div v-if="creditLeft > 0" class="tw-text-xs si-muted tw-mt-2">The credit left settles this customer's next bill automatically, or can be refunded.</div>
          </section>

          <section class="si-card tw-p-5 tw-text-sm">
            <div class="si-section-title tw-mb-3">Details</div>
            <dl class="tw-m-0 tw-grid tw-gap-2">
              <div><dt class="tw-text-xs si-muted">Bill</dt><dd class="tw-m-0">
                <router-link :to="{ name: 'invoice-detail', params: { id: gr.invoice.id } }" class="tw-font-mono tw-text-brand-600 tw-no-underline">{{ gr.invoice.number }}</router-link>
                · {{ formatDate(gr.invoice.invoice_date) }} · {{ formatINR(gr.invoice.total) }}</dd></div>
              <div><dt class="tw-text-xs si-muted">Customer</dt><dd class="tw-m-0">
                <router-link :to="{ name: 'customer-detail', params: { id: gr.customer.id } }" class="tw-text-slate-800 tw-no-underline tw-font-medium">{{ gr.customer.name }}</router-link></dd></div>
              <div><dt class="tw-text-xs si-muted">Reason</dt><dd class="tw-m-0">{{ gr.reason }}</dd></div>
              <div v-if="gr.notes"><dt class="tw-text-xs si-muted">Notes</dt><dd class="tw-m-0">{{ gr.notes }}</dd></div>
              <div><dt class="tw-text-xs si-muted">Recorded</dt><dd class="tw-m-0">{{ formatDateTime(gr.created_at) }} by {{ gr.created_by }}</dd></div>
            </dl>
          </section>
        </aside>
      </div>

      <ReturnFormDialog v-model="editOpen" :goods-return="gr" @saved="load" />
      <RefundDialog v-model="refundOpen" :goods-return="refundTarget" @saved="load" />
    </template>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatDateTime, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { badge } from '@/pages/sales/sales'
import { RETURN_CONDITION } from '@/pages/receivables/receivables'
import RefundDialog from '@/pages/receivables/RefundDialog.vue'
import ReturnFormDialog from './ReturnFormDialog.vue'

export default {
  name: 'ReturnDetailPage',
  components: { PageHeader, StatusBadge, RefundDialog, ReturnFormDialog },
  data () {
    return {
      gr: null, busy: false, inspecting: false, inspection: {}, editOpen: false, refundOpen: false, RETURN_CONDITION,
      conditionOptions: [
        { label: 'Good', value: 'good', icon: 'check_circle' },
        { label: 'Damaged', value: 'damaged', icon: 'broken_image' },
        { label: 'Return to supplier', value: 'supplier_return', icon: 'local_shipping' }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canCreate () { return this.authStore.can('returns.create') },
    canInspect () { return this.authStore.can('returns.inspect') },
    canApprove () { return this.authStore.can('returns.approve') },
    canRefund () { return this.authStore.can('returns.settle') },
    draft () { return this.gr.status === 'draft' },
    approved () { return this.gr.status === 'approved' },
    creditLeft () { return Number(this.gr.settlement?.credit_left || 0) },
    refundTarget () {
      return { id: this.gr.id, customer_id: this.gr.customer.id, credit_note_no: this.gr.credit_note_no, credit_left: this.gr.settlement?.credit_left }
    },
    subtitle () {
      return [this.gr.customer.name, `bill ${this.gr.invoice.number}`, formatDate(this.gr.return_date)].join(' · ')
    },
    steps () {
      const g = this.gr
      const inspected = g.line_count - g.pending_inspection
      return [
        { label: 'Recorded', icon: 'assignment_return', done: true, note: `${g.pieces} pcs by ${g.created_by}` },
        { label: 'Inspected', icon: 'fact_check', done: g.status === 'approved' || (g.status === 'draft' && !g.pending_inspection),
          current: g.status === 'draft' && g.pending_inspection > 0, note: `${inspected} of ${g.line_count} items checked` },
        { label: 'Approved', icon: 'task_alt', done: g.status === 'approved', current: g.status === 'draft' && !g.pending_inspection,
          note: g.status === 'approved' ? `${g.credit_note_no} by ${g.approved_by}` : 'Owner or Manager' }
      ]
    }
  },
  watch: {
    '$route.params.id' () { if (this.$route.name === 'goods-return-detail') this.load() }
  },
  created () { this.load() },
  methods: {
    formatDate,
    formatDateTime,
    formatINR,
    badge,
    async load () {
      try {
        this.gr = (await api.get(`/goods-returns/${this.$route.params.id}`)).data.data
        this.inspecting = false
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'goods-returns' })
      }
    },
    startInspect () {
      const map = {}
      this.gr.lines.forEach(l => { map[l.id] = { condition: l.condition === 'pending' ? 'good' : l.condition, note: l.inspection_note || '' } })
      this.inspection = map
      this.inspecting = true
    },
    async saveInspection () {
      this.busy = true
      try {
        const lines = Object.entries(this.inspection).map(([id, v]) => ({ line_id: Number(id), condition: v.condition, note: v.note || null }))
        this.gr = (await api.post(`/goods-returns/${this.gr.id}/inspect`, { lines }, withIdempotency())).data.data
        this.inspecting = false
        this.$q.notify({ type: 'positive', message: 'Inspection saved' })
      } catch (err) { notifyError(err) } finally { this.busy = false }
    },
    approve () {
      const g = this.gr
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Approve ${g.number}?`,
        message: `Stock goes back as inspected and credit note for ${formatINR(g.total)} is issued to ${g.customer.name}. ` +
          `The value first reduces what is unpaid on ${g.invoice.number}; the rest becomes credit. This can't be undone.`,
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Not yet', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Approve and issue credit note', color: 'primary' }
      }).onOk(async () => {
        try {
          this.gr = (await api.post(`/goods-returns/${g.id}/approve`, {}, withIdempotency({}, key))).data.data
          this.$q.notify({ type: 'positive', message: `Approved. Credit note ${this.gr.credit_note_no} issued.` })
        } catch (err) { notifyError(err) }
      })
    },
    cancelReturn () {
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Cancel ${this.gr.number}?`,
        message: 'Nothing has moved yet. The pieces become returnable again. Give a reason:',
        prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Keep it', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Cancel return', color: 'negative' }
      }).onOk(async reason => {
        try {
          this.gr = (await api.post(`/goods-returns/${this.gr.id}/cancel`, { reason: reason.trim() }, withIdempotency({}, key))).data.data
          this.$q.notify({ type: 'positive', message: 'Return cancelled' })
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
