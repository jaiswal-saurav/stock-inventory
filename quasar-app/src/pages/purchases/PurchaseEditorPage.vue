<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1500px] tw-mx-auto">
    <div v-if="loading" class="tw-grid tw-gap-5">
      <q-skeleton height="80px" class="tw-rounded-card" />
      <q-skeleton height="360px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="pageTitle" :subtitle="pageSubtitle">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Purchases" :to="{ name: 'purchases' }" />
          <template v-if="editable">
            <q-btn v-if="purchase" flat no-caps color="negative" class="si-btn" icon="delete_outline" label="Delete draft" @click="removeDraft" />
            <q-btn outline no-caps color="primary" class="si-btn" icon="save" label="Save draft" :loading="saving" @click="save()" />
            <q-btn v-if="canReceive" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="inventory"
                   label="Post & receive stock" :loading="posting" @click="confirmPost" />
          </template>
          <template v-else-if="purchase && purchase.status === 'draft' && canReceive">
            <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="inventory"
                   label="Post & receive stock" :loading="posting" @click="confirmPost" />
          </template>
          <q-btn v-if="isPosted && canBundles" :outline="canPrint" :unelevated="!canPrint" no-caps color="primary"
                 :class="['si-btn', { 'si-btn-primary': !canPrint }]" icon="inventory_2"
                 :label="`View ${purchase.bundle_count} bundles`" :to="{ name: 'bundles', query: { purchase_id: purchase.id } }" />
          <q-btn v-if="isPosted && canPrint" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="qr_code_2"
                 label="Print QR labels" :to="{ name: 'print-labels', query: { purchase_id: purchase.id } }" />
        </template>
      </PageHeader>

      <div v-if="isPosted" class="tw-mb-5 tw-flex tw-items-center tw-gap-3 tw-rounded-card tw-bg-emerald-50 tw-ring-1 tw-ring-emerald-600/15 tw-px-5 tw-py-3.5">
        <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-emerald-500 tw-text-white tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
          <q-icon name="verified" size="20px" />
        </div>
        <div class="tw-text-sm tw-text-emerald-900">
          Posted {{ formatDateTime(purchase.posted_at) }}<span v-if="purchase.posted_by"> by {{ purchase.posted_by }}</span>.
          {{ purchase.bundle_count }} bundles ({{ purchase.total_pieces.toLocaleString('en-IN') }} pieces) are in stock and
          {{ formatINR(purchase.total) }} was added to {{ purchase.supplier.name }}'s balance. Posted purchases can't be edited.
        </div>
      </div>

      <div class="tw-grid tw-gap-5 2xl:tw-grid-cols-[1fr_340px]">
        <div class="tw-grid tw-gap-5 tw-content-start tw-min-w-0">
          <!-- Header -->
          <section class="si-card tw-p-5">
            <div class="si-section-title tw-mb-4">Supplier bill</div>
            <div class="tw-grid sm:tw-grid-cols-2 lg:tw-grid-cols-4 tw-gap-x-4 tw-gap-y-1">
              <RemoteSelect v-model="form.supplier_id" class="lg:tw-col-span-2" endpoint="/suppliers" :params="{ is_active: true }"
                            label="Supplier *" :readonly="!editable" :initial="supplier"
                            :option-caption="s => [s.code, s.state || 'state not set', s.gstin].filter(Boolean).join(' · ')"
                            :error="!!errors.supplier_id" :error-message="errors.supplier_id" @selected="onSupplier" />
              <q-input v-model="form.supplier_invoice_no" class="si-field" outlined dense label="Supplier bill no."
                       :readonly="!editable" :error="!!errors.supplier_invoice_no" :error-message="errors.supplier_invoice_no" />
              <q-input v-model="form.supplier_invoice_date" class="si-field" outlined dense type="date" stack-label label="Bill date"
                       :readonly="!editable" :error="!!errors.supplier_invoice_date" :error-message="errors.supplier_invoice_date" />
              <q-input v-model="form.purchase_date" class="si-field" outlined dense type="date" stack-label label="Received on *"
                       :readonly="!editable" :error="!!errors.purchase_date" :error-message="errors.purchase_date" />
              <RemoteSelect v-model="form.agent_id" class="sm:tw-col-span-2" endpoint="/agents" :params="{ is_active: true }"
                            label="Bought through agent" clearable :readonly="!editable" :initial="agent"
                            :option-caption="a => `${a.code} · ${Number(a.commission_percent)}% commission`"
                            :error="!!errors.agent_id" :error-message="errors.agent_id" @selected="onAgent" />
              <q-input v-if="form.agent_id" v-model="form.commission_percent" class="si-field" outlined dense inputmode="decimal"
                       suffix="%" label="Commission" :readonly="!editable" hint="On the value before GST"
                       :error="!!errors.commission_percent" :error-message="errors.commission_percent" />
              <div v-if="form.agent_id" class="tw-flex tw-flex-col tw-justify-center tw-pb-4">
                <div class="si-eyebrow">Commission owed</div>
                <div class="tw-font-semibold tw-text-slate-900">{{ formatINR(fromPaise(commissionPaise)) }}</div>
              </div>
              <q-input v-model="form.notes" class="si-field sm:tw-col-span-2 lg:tw-col-span-4" outlined dense label="Notes"
                       :readonly="!editable" :error="!!errors.notes" :error-message="errors.notes" />
            </div>
            <div v-if="supplier" class="tw-mt-1 tw-flex tw-flex-wrap tw-gap-2">
              <StatusBadge :label="taxModeLabel" :tone="taxMode === 'unknown' ? 'warning' : 'info'" />
              <StatusBadge v-if="supplier.balance !== undefined" :label="`Current balance ${formatINR(supplier.balance)}`" tone="neutral" />
            </div>
          </section>

          <!-- Lines -->
          <section class="si-card tw-overflow-hidden">
            <div class="tw-flex tw-items-center tw-justify-between tw-px-5 tw-py-4 tw-border-b tw-border-slate-200/70">
              <div>
                <div class="si-section-title">Bundles received</div>
                <div class="tw-text-xs si-muted">Prices are per bundle, before GST. Each bundle gets its own code and QR label.</div>
              </div>
              <q-btn v-if="editable" outline no-caps color="primary" class="si-btn" icon="add" label="Add line" @click="addLine" />
            </div>
            <div v-if="errors.lines" class="tw-px-5 tw-pt-3 tw-text-sm tw-text-red-600">{{ errors.lines }}</div>

            <div class="tw-overflow-x-auto">
              <table class="tw-w-full tw-text-sm tw-border-collapse">
                <thead>
                  <tr class="tw-bg-slate-50 tw-text-left tw-text-xs tw-uppercase tw-tracking-wide tw-text-slate-500">
                    <th class="tw-px-3 tw-py-2.5 tw-w-8">#</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[220px]">Product</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[84px] tw-w-[84px]">Bundles</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[92px] tw-w-[92px]">Pcs / bundle</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[136px] tw-w-[136px]">Cost / bundle</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[136px] tw-w-[136px]">Sell / bundle</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[92px] tw-w-[92px]">GST %</th>
                    <th class="tw-px-3 tw-py-2.5 tw-text-right tw-min-w-[120px]">Amount</th>
                    <th v-if="editable" class="tw-w-10" />
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(line, i) in form.lines" :key="line.key" class="tw-border-t tw-border-slate-100 tw-align-top">
                    <td class="tw-px-3 tw-py-3 tw-text-slate-400">{{ i + 1 }}</td>
                    <td class="tw-px-2 tw-py-2">
                      <RemoteSelect v-if="editable" v-model="line.product_id" endpoint="/products" :params="{ is_active: true }"
                                    :initial="line.product" :option-caption="productCaption"
                                    :option-label="p => `${p.name} (${p.sku})`"
                                    :error="!!lineError(i, 'product_id')" :error-message="lineError(i, 'product_id')"
                                    @selected="p => onProduct(line, p)" />
                      <div v-else class="tw-py-1">
                        <div class="tw-font-medium tw-text-slate-900">{{ line.product.name }}</div>
                        <div class="tw-text-xs si-muted tw-font-mono">{{ line.product.sku }}<span v-if="line.hsn_code"> · HSN {{ line.hsn_code }}</span></div>
                      </div>
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model.number="line.bundle_count" class="si-field" outlined dense type="number" min="1" :readonly="!editable"
                               :error="!!lineError(i, 'bundle_count')" :error-message="lineError(i, 'bundle_count')" />
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model.number="line.pieces_per_bundle" class="si-field" outlined dense type="number" min="1" :readonly="!editable"
                               :error="!!lineError(i, 'pieces_per_bundle')" :error-message="lineError(i, 'pieces_per_bundle')" />
                      <div class="tw-text-[11px] si-muted tw-mt-0.5 tw-pl-1">{{ (line.bundle_count || 0) * (line.pieces_per_bundle || 0) }} pcs total</div>
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model="line.purchase_price_per_bundle" class="si-field" outlined dense inputmode="decimal" prefix="₹" :readonly="!editable"
                               :error="!!lineError(i, 'purchase_price_per_bundle')" :error-message="lineError(i, 'purchase_price_per_bundle')" />
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model="line.selling_price_per_bundle" class="si-field" outlined dense inputmode="decimal" prefix="₹" :readonly="!editable"
                               :error="!!lineError(i, 'selling_price_per_bundle')" :error-message="lineError(i, 'selling_price_per_bundle')" />
                      <div v-if="margin(line) !== null" class="tw-text-[11px] tw-mt-0.5 tw-pl-1" :class="margin(line) < 0 ? 'tw-text-red-600' : 'tw-text-emerald-700'">
                        {{ margin(line) }}% margin
                      </div>
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model="line.gst_rate" class="si-field" outlined dense inputmode="decimal" suffix="%" :readonly="!editable"
                               :error="!!lineError(i, 'gst_rate')" :error-message="lineError(i, 'gst_rate')" />
                    </td>
                    <td class="tw-px-3 tw-py-3 tw-text-right tw-whitespace-nowrap">
                      <div class="tw-font-semibold tw-text-slate-900">{{ formatINR(fromPaise(preview.lines[i].total)) }}</div>
                      <div class="tw-text-[11px] si-muted">{{ formatINR(fromPaise(preview.lines[i].taxable)) }} + GST</div>
                    </td>
                    <td v-if="editable" class="tw-pr-2 tw-py-2">
                      <q-btn flat round dense icon="close" size="sm" class="tw-text-slate-400" @click="form.lines.splice(i, 1)" />
                    </td>
                  </tr>
                  <tr v-if="!form.lines.length">
                    <td :colspan="editable ? 9 : 8" class="tw-px-5 tw-py-10 tw-text-center si-muted">
                      No lines yet. <a v-if="editable" class="tw-text-brand-600 tw-cursor-pointer" @click="addLine">Add the first product</a>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <!-- Summary -->
        <aside class="tw-content-start">
          <div class="si-card tw-p-5 2xl:tw-sticky 2xl:tw-top-20">
            <div class="si-section-title tw-mb-4">Summary</div>
            <div class="tw-grid tw-grid-cols-2 tw-gap-3 tw-mb-5">
              <div class="tw-rounded-xl tw-bg-brand-50/70 tw-ring-1 tw-ring-brand-600/10 tw-p-3">
                <div class="tw-text-2xl tw-font-bold tw-text-brand-700">{{ preview.bundles }}</div>
                <div class="tw-text-xs tw-text-brand-700/80">bundles</div>
              </div>
              <div class="tw-rounded-xl tw-bg-slate-50 tw-ring-1 tw-ring-slate-200 tw-p-3">
                <div class="tw-text-2xl tw-font-bold tw-text-slate-800">{{ preview.pieces.toLocaleString('en-IN') }}</div>
                <div class="tw-text-xs si-muted">pieces</div>
              </div>
            </div>
            <dl class="tw-m-0 tw-grid tw-gap-2 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Taxable value</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.subtotal)) }}</dd></div>
              <template v-if="interstate">
                <div class="tw-flex tw-justify-between"><dt class="si-muted">IGST</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.igst)) }}</dd></div>
              </template>
              <template v-else>
                <div class="tw-flex tw-justify-between"><dt class="si-muted">CGST</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.cgst)) }}</dd></div>
                <div class="tw-flex tw-justify-between"><dt class="si-muted">SGST</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.sgst)) }}</dd></div>
              </template>
              <div class="tw-flex tw-justify-between tw-items-center">
                <dt class="si-muted">Round off</dt>
                <dd class="tw-m-0">
                  <q-input v-if="editable" v-model="form.round_off" class="si-field tw-w-[110px]" outlined dense inputmode="decimal"
                           input-class="tw-text-right" :error="!!errors.round_off" :error-message="errors.round_off" hide-bottom-space />
                  <span v-else>{{ formatINR(form.round_off || 0) }}</span>
                </dd>
              </div>
              <div class="tw-flex tw-justify-between tw-items-baseline tw-pt-3 tw-mt-1 tw-border-t tw-border-dashed tw-border-slate-200">
                <dt class="tw-font-semibold tw-text-slate-800">Bill total</dt>
                <dd class="tw-m-0 tw-text-xl tw-font-bold tw-text-slate-900">{{ formatINR(fromPaise(preview.total)) }}</dd>
              </div>
            </dl>
            <div v-if="editable" class="tw-mt-4 tw-text-xs si-muted">
              Match the total to the supplier's bill using round off (±0.99). The server recalculates on save.
            </div>
          </div>

          <!-- Payment status (posted bills, users who may see supplier balances) -->
          <div v-if="purchase && purchase.payment" class="si-card tw-p-5 tw-mt-5">
            <div class="tw-flex tw-items-center tw-justify-between tw-mb-3">
              <div class="si-section-title">Payment</div>
              <StatusBadge v-bind="billBadge" />
            </div>
            <div class="tw-h-2 tw-rounded-full tw-bg-slate-100 tw-overflow-hidden">
              <div class="tw-h-full tw-rounded-full tw-bg-emerald-500" :style="{ width: `${paidPct}%` }" />
            </div>
            <dl class="tw-m-0 tw-mt-3 tw-grid tw-gap-1.5 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Paid</dt><dd class="tw-m-0 tw-text-emerald-700 tw-font-medium">{{ formatINR(purchase.payment.paid) }}</dd></div>
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Still owed</dt><dd class="tw-m-0 tw-font-semibold">{{ formatINR(purchase.payment.outstanding) }}</dd></div>
            </dl>
            <div v-if="purchase.payment.allocations.length" class="tw-mt-3 tw-pt-3 tw-border-t tw-border-dashed tw-border-slate-200 tw-grid tw-gap-1 tw-text-xs">
              <div v-for="a in purchase.payment.allocations" :key="a.id" class="tw-flex tw-justify-between" :class="a.voided ? 'tw-line-through tw-text-slate-400' : 'tw-text-slate-600'">
                <span><span class="tw-font-mono">{{ a.reference_no }}</span> · {{ a.entry_type === 'supplier_return' ? 'goods returned' : formatDate(a.entry_date) }}</span>
                <span class="tw-tabular-nums">{{ formatINR(a.amount) }}</span>
              </div>
            </div>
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
import { formatDate, formatDateTime, formatINR } from '@/utils/format'
import { fromPaise, lineAmounts, toPaise } from '@/utils/money'
import PageHeader from '@/components/PageHeader.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'
import StatusBadge from '@/components/StatusBadge.vue'

let keySeq = 0
const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
const newLine = () => ({
  key: ++keySeq, product_id: null, product: null, bundle_count: 1, pieces_per_bundle: null,
  purchase_price_per_bundle: '', selling_price_per_bundle: '', gst_rate: '', hsn_code: null
})

export default {
  name: 'PurchaseEditorPage',
  components: { PageHeader, RemoteSelect, StatusBadge },

  data () {
    return {
      loading: true,
      saving: false,
      posting: false,
      purchase: null,
      supplier: null,
      agent: null,
      errors: {},
      form: this.emptyForm()
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    id () { return this.$route.params.id ? Number(this.$route.params.id) : null },
    canManage () { return this.authStore.can('purchases.manage') },
    canReceive () { return this.authStore.can('purchases.receive') },
    canBundles () { return this.authStore.can('bundles.view') },
    canPrint () { return this.authStore.can('qr.print') },
    isPosted () { return this.purchase?.status === 'posted' },
    paidPct () { const p = this.purchase.payment; return Math.min(100, (Number(p.paid) / Number(p.amount)) * 100) },
    billBadge () {
      const s = this.purchase.payment.status
      return { label: { unpaid: 'Unpaid', partly_paid: 'Partly paid', paid: 'Paid' }[s], tone: { unpaid: 'danger', partly_paid: 'warning', paid: 'success' }[s] }
    },
    editable () { return this.canManage && (!this.purchase || this.purchase.status === 'draft') },
    pageTitle () {
      if (!this.purchase) return 'New purchase'
      return this.purchase.number || `Draft purchase #${this.purchase.id}`
    },
    pageSubtitle () {
      if (!this.purchase) return 'Enter the supplier bill. Nothing changes in stock until you post it.'
      return this.isPosted ? `${this.purchase.supplier.name}` : 'Draft: not yet in stock. Post it when the goods are checked.'
    },
    businessState () { return this.authStore.business?.state_code || null },
    taxMode () {
      const s = this.supplier?.state_code
      if (!s || !this.businessState) return 'unknown'
      return s === this.businessState ? 'intra' : 'inter'
    },
    interstate () {
      if (this.purchase && !this.editable) return this.purchase.is_interstate
      return this.taxMode === 'inter'
    },
    taxModeLabel () {
      if (this.taxMode === 'unknown') {
        return !this.businessState ? 'Set your business state in Business settings' : 'Supplier state not set: needed to post taxed lines'
      }
      return this.taxMode === 'inter' ? 'Other state · IGST' : 'Same state · CGST + SGST'
    },
    commissionPaise () {
      const pct = Number(this.form.commission_percent)
      if (!this.form.agent_id || !Number.isFinite(pct)) return 0
      return Math.round(this.preview.subtotal * pct / 100)
    },
    preview () {
      const lines = this.form.lines.map(l => lineAmounts({
        bundles: l.bundle_count, price: l.purchase_price_per_bundle, rate: l.gst_rate, interstate: this.interstate
      }))
      const sum = k => lines.reduce((acc, l) => acc + (Number.isNaN(l[k]) ? 0 : l[k]), 0)
      const roundOff = toPaise(this.form.round_off)
      return {
        lines: lines.map(l => ({ taxable: l.taxable || 0, total: l.total || 0 })),
        subtotal: sum('taxable'), cgst: sum('cgst'), sgst: sum('sgst'), igst: sum('igst'),
        total: sum('total') + (Number.isNaN(roundOff) ? 0 : roundOff),
        bundles: this.form.lines.reduce((a, l) => a + (Number(l.bundle_count) || 0), 0),
        pieces: this.form.lines.reduce((a, l) => a + (Number(l.bundle_count) || 0) * (Number(l.pieces_per_bundle) || 0), 0)
      }
    }
  },

  watch: {
    '$route.params.id' () {
      if (['purchase-detail', 'purchase-new'].includes(this.$route.name)) this.load()
    }
  },

  created () {
    this.load()
  },

  methods: {
    formatINR,
    formatDateTime,
    formatDate,
    fromPaise,

    emptyForm () {
      return { supplier_id: null, supplier_invoice_no: '', supplier_invoice_date: '', purchase_date: today(),
               agent_id: null, commission_percent: '', notes: '', round_off: '0.00', lines: [newLine()] }
    },

    async load () {
      this.errors = {}
      if (!this.id) {
        this.purchase = null
        this.supplier = null
        this.agent = null
        this.form = this.emptyForm()
        this.loading = false
        return
      }
      this.loading = true
      try {
        const { data } = await api.get(`/purchases/${this.id}`)
        this.setPurchase(data.data)
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'purchases' })
      } finally {
        this.loading = false
      }
    },

    setPurchase (p) {
      this.purchase = p
      this.supplier = p.supplier
      this.agent = p.agent
      this.form = {
        supplier_id: p.supplier_id,
        agent_id: p.agent_id,
        commission_percent: p.agent_id ? p.commission_percent : '',
        supplier_invoice_no: p.supplier_invoice_no || '',
        supplier_invoice_date: p.supplier_invoice_date || '',
        purchase_date: p.purchase_date,
        notes: p.notes || '',
        round_off: p.round_off,
        lines: p.lines.map(l => ({
          key: ++keySeq, product_id: l.product_id, product: l.product, bundle_count: l.bundle_count,
          pieces_per_bundle: l.pieces_per_bundle, purchase_price_per_bundle: l.purchase_price_per_bundle,
          selling_price_per_bundle: l.selling_price_per_bundle, gst_rate: l.gst_rate, hsn_code: l.hsn_code
        }))
      }
    },

    onSupplier (s) { this.supplier = s },

    onAgent (a) {
      this.agent = a
      // The agent's rate is the default; it can be changed for this purchase.
      this.form.commission_percent = a ? a.commission_percent : ''
    },

    addLine () { this.form.lines.push(newLine()) },

    onProduct (line, p) {
      line.product = p
      if (!p) return
      // Fill from the product's defaults; the user can change any value for this bill.
      if (!line.pieces_per_bundle && p.default_pieces_per_bundle) line.pieces_per_bundle = p.default_pieces_per_bundle
      if (!line.purchase_price_per_bundle && p.purchase_price_per_bundle) line.purchase_price_per_bundle = p.purchase_price_per_bundle
      if (!line.selling_price_per_bundle && p.selling_price_per_bundle) line.selling_price_per_bundle = p.selling_price_per_bundle
      line.gst_rate = p.gst_rate
      line.hsn_code = p.hsn_code
    },

    productCaption (p) {
      return [p.sku, p.design_no && `Design ${p.design_no}`, `GST ${Number(p.gst_rate)}%`,
        p.default_pieces_per_bundle && `${p.default_pieces_per_bundle} pcs/bundle`].filter(Boolean).join(' · ')
    },

    margin (line) {
      const cost = toPaise(line.purchase_price_per_bundle)
      const sell = toPaise(line.selling_price_per_bundle)
      if (!cost || Number.isNaN(cost) || Number.isNaN(sell) || !sell) return null
      return Math.round(((sell - cost) / cost) * 1000) / 10
    },

    lineError (i, field) { return this.errors[`lines.${i}.${field}`] },

    payload () {
      const f = this.form
      return {
        supplier_id: f.supplier_id,
        supplier_invoice_no: f.supplier_invoice_no || null,
        supplier_invoice_date: f.supplier_invoice_date || null,
        purchase_date: f.purchase_date || null,
        notes: f.notes || null,
        agent_id: f.agent_id || null,
        commission_percent: f.agent_id && f.commission_percent !== '' ? f.commission_percent : null,
        round_off: f.round_off === '' ? '0' : f.round_off,
        lines: f.lines.map(l => ({
          product_id: l.product_id, bundle_count: l.bundle_count === '' ? null : l.bundle_count,
          pieces_per_bundle: l.pieces_per_bundle === '' ? null : l.pieces_per_bundle,
          purchase_price_per_bundle: l.purchase_price_per_bundle === '' ? null : l.purchase_price_per_bundle,
          selling_price_per_bundle: l.selling_price_per_bundle === '' ? null : l.selling_price_per_bundle,
          gst_rate: l.gst_rate === '' ? null : l.gst_rate,
          hsn_code: l.hsn_code || null
        }))
      }
    },

    /** Save the draft. Returns the saved purchase, or null on error. */
    async save ({ quiet = false } = {}) {
      this.saving = true
      this.errors = {}
      try {
        const { data } = this.purchase
          ? await api.patch(`/purchases/${this.purchase.id}`, this.payload())
          : await api.post('/purchases', this.payload())
        const created = !this.purchase
        this.setPurchase(data.data)
        if (!quiet) this.$q.notify({ type: 'positive', message: 'Draft saved' })
        if (created) this.$router.replace({ name: 'purchase-detail', params: { id: data.data.id } })
        return data.data
      } catch (err) {
        if ((err.status === 400 || err.status === 409) && Object.keys(err.details || {}).length) {
          this.errors = err.details
        }
        notifyError(err)
        return null
      } finally {
        this.saving = false
      }
    },

    async confirmPost () {
      const saved = this.editable ? await this.save({ quiet: true }) : this.purchase
      if (!saved) return
      this.$q.dialog({
        title: 'Post purchase and receive stock?',
        message: `This creates <b>${saved.bundle_count} bundles</b> (${saved.total_pieces.toLocaleString('en-IN')} pieces) ` +
          `and adds <b>${formatINR(saved.total)}</b> to ${saved.supplier.name}'s balance. A posted purchase can't be edited.`,
        html: true,
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Not yet', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Post purchase', color: 'primary' }
      }).onOk(() => this.post(saved))
    },

    async post (saved) {
      this.posting = true
      try {
        const { data } = await api.post(`/purchases/${saved.id}/post`, {}, withIdempotency({}, `purchase-post-${saved.id}-${saved.total}`))
        this.setPurchase(data.data)
        this.$q.notify({
          type: 'positive',
          message: `${data.data.number} posted: ${data.data.bundle_count} bundles in stock`,
          actions: this.canPrint
            ? [{ label: 'Print QR labels', color: 'white', noCaps: true, handler: () => this.$router.push({ name: 'print-labels', query: { purchase_id: data.data.id } }) }]
            : []
        })
      } catch (err) {
        notifyError(err)
        if (err.status === 409) this.load()
      } finally {
        this.posting = false
      }
    },

    removeDraft () {
      this.$q.dialog({
        title: 'Delete this draft?', message: 'The draft and its lines are removed. Stock is not affected.', class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Delete draft', color: 'negative' }
      }).onOk(async () => {
        try {
          await api.delete(`/purchases/${this.purchase.id}`)
          this.$q.notify({ type: 'positive', message: 'Draft deleted' })
          this.$router.replace({ name: 'purchases' })
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
