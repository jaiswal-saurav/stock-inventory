<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1500px] tw-mx-auto">
    <div v-if="!inv" class="tw-grid tw-gap-5">
      <q-skeleton height="80px" class="tw-rounded-card" />
      <q-skeleton height="360px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="inv.number" :subtitle="`${inv.doc_label} · ${inv.customer.name} · ${formatDate(inv.invoice_date)}`">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Bills" :to="{ name: 'invoices' }" />
          <q-btn-dropdown outline no-caps color="primary" class="si-btn" icon="print" label="Print / PDF">
            <q-list dense class="tw-min-w-[220px]">
              <q-item v-close-popup clickable :to="printRoute('a4')">
                <q-item-section avatar><q-icon name="description" /></q-item-section>
                <q-item-section>A4 bill</q-item-section>
              </q-item>
              <q-item v-close-popup clickable :to="printRoute('thermal')">
                <q-item-section avatar><q-icon name="receipt" /></q-item-section>
                <q-item-section>80 mm thermal receipt</q-item-section>
              </q-item>
            </q-list>
          </q-btn-dropdown>
          <q-btn v-if="!cancelled" outline no-caps class="si-btn si-btn-whatsapp" icon="chat" label="WhatsApp" @click="shareWhatsApp" />
          <q-btn v-if="canUpdateDelivery" outline no-caps color="primary" class="si-btn" icon="route" label="Update delivery"
                 @click="openDelivery('update')" />
          <q-btn v-if="canReturn" outline no-caps color="primary" class="si-btn" icon="assignment_return" label="Return goods"
                 @click="returnOpen = true" />
          <q-btn v-if="canReceive" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="payments" label="Receive payment"
                 @click="payOpen = true" />
          <q-btn v-if="canDispatch" :unelevated="!canReceive" :outline="canReceive" no-caps color="primary" class="si-btn" :class="canReceive ? '' : 'si-btn-primary'" icon="local_shipping" label="Dispatch"
                 @click="openDelivery('dispatch')" />
          <q-btn v-if="canAmend || canCancel" flat round dense icon="more_vert" class="tw-text-slate-500" aria-label="More actions">
            <q-menu>
              <q-list dense class="tw-min-w-[220px]">
                <q-item v-if="canAmend" v-close-popup clickable @click="amend">
                  <q-item-section avatar><q-icon name="edit_note" /></q-item-section>
                  <q-item-section>Amend (cancel &amp; reissue)</q-item-section>
                </q-item>
                <q-item v-if="canCancel" v-close-popup clickable class="tw-text-red-600" @click="cancelOpen = true">
                  <q-item-section avatar><q-icon name="block" color="negative" /></q-item-section>
                  <q-item-section>Cancel bill</q-item-section>
                </q-item>
              </q-list>
            </q-menu>
          </q-btn>
        </template>
      </PageHeader>

      <!-- Banners -->
      <div v-if="cancelled" class="tw-mb-5 tw-flex tw-items-center tw-gap-3 tw-rounded-card tw-bg-slate-100 tw-ring-1 tw-ring-slate-300 tw-px-5 tw-py-3.5 tw-text-sm tw-text-slate-700">
        <q-icon name="block" size="22px" />
        <span>Cancelled {{ formatDateTime(inv.cancelled_at) }}<span v-if="inv.cancelled_by"> by {{ inv.cancelled_by }}</span>:
          {{ inv.cancel_reason }}. Its pieces went back to stock.</span>
        <q-btn v-if="inv.replaced_by" class="tw-ml-auto si-btn" outline no-caps color="primary" :label="`Open ${inv.replaced_by.number || 'amendment'}`"
               :to="inv.replaced_by.number ? { name: 'invoice-detail', params: { id: inv.replaced_by.id } } : { name: 'bill-edit', params: { id: inv.replaced_by.id } }" />
      </div>
      <div v-else-if="inv.replaced_by" class="tw-mb-5 tw-flex tw-items-center tw-gap-3 tw-rounded-card tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-px-5 tw-py-3.5 tw-text-sm tw-text-amber-900">
        <q-icon name="edit_note" size="22px" />
        <span>An amendment of this bill is being prepared. This bill stays valid until the amendment is confirmed.</span>
        <q-btn class="tw-ml-auto si-btn" outline no-caps color="primary" label="Open amendment" :to="{ name: 'bill-edit', params: { id: inv.replaced_by.id } }" />
      </div>
      <div v-if="inv.replaces_number" class="tw-mb-5 tw-text-sm tw-text-slate-600">
        <q-icon name="history" /> Replaces
        <router-link :to="{ name: 'invoice-detail', params: { id: inv.replaces_invoice_id } }" class="tw-font-mono tw-text-brand-700">{{ inv.replaces_number }}</router-link>
      </div>

      <!-- Status strip -->
      <div class="tw-grid sm:tw-grid-cols-3 tw-gap-4 tw-mb-5">
        <div v-for="s in statusCards" :key="s.title" class="si-card tw-p-4 tw-flex tw-items-center tw-gap-3">
          <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
            <q-icon :name="s.icon" size="22px" />
          </div>
          <div class="tw-min-w-0">
            <div class="tw-text-xs si-muted tw-uppercase tw-tracking-wide">{{ s.title }}</div>
            <StatusBadge v-bind="s.badge" />
            <div v-if="s.note" class="tw-text-xs si-muted tw-mt-0.5 tw-truncate">{{ s.note }}</div>
          </div>
        </div>
      </div>

      <div class="tw-grid tw-gap-5 2xl:tw-grid-cols-[1fr_380px]">
        <div class="tw-grid tw-gap-5 tw-content-start tw-min-w-0">
          <!-- Lines -->
          <section class="si-card tw-overflow-hidden">
            <div class="tw-px-5 tw-py-4 tw-border-b tw-border-slate-200/70 tw-flex tw-items-center tw-justify-between">
              <div class="si-section-title">Items</div>
              <div class="tw-text-sm tw-text-slate-600">{{ inv.line_count }} {{ inv.line_count === 1 ? 'bundle' : 'bundles' }} · {{ inv.total_pieces }} pcs</div>
            </div>
            <div class="tw-overflow-x-auto">
              <table class="tw-w-full tw-text-sm tw-border-collapse">
                <thead>
                  <tr class="tw-bg-slate-50 tw-text-left tw-text-xs tw-uppercase tw-tracking-wide tw-text-slate-500">
                    <th class="tw-px-3 tw-py-2.5">#</th>
                    <th class="tw-px-2 tw-py-2.5">Item</th>
                    <th class="tw-px-2 tw-py-2.5">HSN</th>
                    <th class="tw-px-2 tw-py-2.5">Qty</th>
                    <th class="tw-px-2 tw-py-2.5 tw-text-right">Rate / pc</th>
                    <th class="tw-px-2 tw-py-2.5 tw-text-right">Discount</th>
                    <th class="tw-px-2 tw-py-2.5 tw-text-right">Taxable</th>
                    <th class="tw-px-2 tw-py-2.5 tw-text-right">GST</th>
                    <th v-if="showCost" class="tw-px-2 tw-py-2.5 tw-text-right">Margin</th>
                    <th class="tw-px-3 tw-py-2.5 tw-text-right">Total</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="l in inv.lines" :key="l.id" class="tw-border-t tw-border-slate-100 tw-align-top">
                    <td class="tw-px-3 tw-py-3 tw-text-slate-400">{{ l.line_no }}</td>
                    <td class="tw-px-2 tw-py-2.5">
                      <div class="tw-font-medium tw-text-slate-900">{{ l.product.name }}</div>
                      <div class="tw-text-xs si-muted">
                        <router-link v-if="canBundles" :to="{ name: 'bundle-detail', params: { id: l.bundle_id } }" class="tw-font-mono tw-text-brand-700">{{ l.bundle_code }}</router-link>
                        <span v-else class="tw-font-mono">{{ l.bundle_code }}</span>
                        <span v-if="l.product.design_no"> · Design {{ l.product.design_no }}</span>
                      </div>
                    </td>
                    <td class="tw-px-2 tw-py-2.5 tw-font-mono tw-text-xs">{{ l.hsn_code || '—' }}</td>
                    <td class="tw-px-2 tw-py-2.5 tw-whitespace-nowrap">
                      {{ quantityLabel(l) }}
                      <div v-if="l.returned_pieces" class="tw-text-[11px] tw-text-violet-700">{{ l.returned_pieces }} pcs returned</div>
                    </td>
                    <td class="tw-px-2 tw-py-2.5 tw-text-right tw-whitespace-nowrap">
                      {{ formatINR(l.rate_per_piece) }}
                      <div v-if="l.rate_overridden" class="tw-text-[11px] tw-text-amber-700">list {{ formatINR(l.list_rate_per_piece) }}</div>
                    </td>
                    <td class="tw-px-2 tw-py-2.5 tw-text-right tw-whitespace-nowrap">
                      <span v-if="Number(l.discount_amount) || Number(l.bill_discount_share)">
                        {{ formatINR(Number(l.discount_amount) + Number(l.bill_discount_share)) }}
                        <div v-if="Number(l.discount_percent)" class="tw-text-[11px] si-muted">{{ Number(l.discount_percent) }}%</div>
                      </span>
                      <span v-else class="si-muted">—</span>
                    </td>
                    <td class="tw-px-2 tw-py-2.5 tw-text-right">{{ formatINR(l.taxable_amount) }}</td>
                    <td class="tw-px-2 tw-py-2.5 tw-text-right tw-whitespace-nowrap">
                      {{ formatINR(l.tax_amount) }}<div class="tw-text-[11px] si-muted">{{ Number(l.gst_rate) }}%</div>
                    </td>
                    <td v-if="showCost" class="tw-px-2 tw-py-2.5 tw-text-right" :class="Number(l.margin) < 0 ? 'tw-text-red-600' : 'tw-text-emerald-700'">
                      {{ formatINR(l.margin) }}
                    </td>
                    <td class="tw-px-3 tw-py-2.5 tw-text-right tw-font-semibold">{{ formatINR(l.line_total) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <!-- HSN summary -->
          <section v-if="inv.doc_type === 'tax_invoice'" class="si-card tw-overflow-hidden">
            <div class="tw-px-5 tw-py-4 tw-border-b tw-border-slate-200/70 si-section-title">HSN-wise tax summary</div>
            <div class="tw-overflow-x-auto">
              <table class="tw-w-full tw-text-sm tw-border-collapse">
                <thead>
                  <tr class="tw-bg-slate-50 tw-text-left tw-text-xs tw-uppercase tw-tracking-wide tw-text-slate-500">
                    <th class="tw-px-4 tw-py-2">HSN</th><th class="tw-px-2 tw-py-2">GST %</th><th class="tw-px-2 tw-py-2 tw-text-right">Taxable</th>
                    <template v-if="inv.is_interstate"><th class="tw-px-2 tw-py-2 tw-text-right">IGST</th></template>
                    <template v-else><th class="tw-px-2 tw-py-2 tw-text-right">CGST</th><th class="tw-px-2 tw-py-2 tw-text-right">SGST</th></template>
                    <th class="tw-px-4 tw-py-2 tw-text-right">Total tax</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="h in inv.hsn_summary" :key="`${h.hsn_code}-${h.gst_rate}`" class="tw-border-t tw-border-slate-100">
                    <td class="tw-px-4 tw-py-2 tw-font-mono">{{ h.hsn_code || '—' }}</td><td class="tw-px-2 tw-py-2">{{ Number(h.gst_rate) }}%</td>
                    <td class="tw-px-2 tw-py-2 tw-text-right">{{ formatINR(h.taxable_amount) }}</td>
                    <template v-if="inv.is_interstate"><td class="tw-px-2 tw-py-2 tw-text-right">{{ formatINR(h.igst_amount) }}</td></template>
                    <template v-else>
                      <td class="tw-px-2 tw-py-2 tw-text-right">{{ formatINR(h.cgst_amount) }}</td>
                      <td class="tw-px-2 tw-py-2 tw-text-right">{{ formatINR(h.sgst_amount) }}</td>
                    </template>
                    <td class="tw-px-4 tw-py-2 tw-text-right tw-font-medium">{{ formatINR(h.tax_amount) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <!-- Returns -->
          <section v-if="inv.returns && inv.returns.length" class="si-card tw-overflow-hidden">
            <div class="tw-px-5 tw-py-4 tw-border-b tw-border-slate-200/70 si-section-title">Goods returned</div>
            <div class="tw-divide-y tw-divide-slate-100">
              <router-link v-for="r in inv.returns" :key="r.id" :to="{ name: 'goods-return-detail', params: { id: r.id } }"
                           class="tw-flex tw-items-center tw-gap-3 tw-px-5 tw-py-3 tw-no-underline tw-text-slate-800 hover:tw-bg-slate-50">
                <span class="tw-font-mono tw-font-medium tw-text-brand-600">{{ r.number }}</span>
                <span v-if="r.credit_note_no" class="tw-font-mono tw-text-xs si-muted">{{ r.credit_note_no }}</span>
                <span class="tw-text-sm si-muted tw-flex-1 tw-truncate">{{ formatDate(r.return_date) }} · {{ r.pieces }} pcs · {{ r.reason }}</span>
                <StatusBadge v-bind="badge(RETURN_STATUS, r.status)" />
                <span class="tw-font-semibold tw-tabular-nums">{{ formatINR(r.total) }}</span>
              </router-link>
            </div>
          </section>

          <!-- History -->
          <section class="si-card tw-p-5">
            <div class="si-section-title tw-mb-4">History</div>
            <q-timeline color="primary" layout="dense" class="tw-m-0">
              <q-timeline-entry v-for="e in [...inv.events].reverse()" :key="e.id" :icon="e.kind === 'order' ? 'receipt_long' : 'local_shipping'"
                                :color="eventColor(e)" :subtitle="`${formatDateTime(e.created_at)}${e.created_by ? ' · ' + e.created_by : ''}`">
                <template #title>
                  <span class="tw-text-sm tw-font-semibold">{{ eventTitle(e) }}</span>
                </template>
                <div class="tw-text-sm tw-text-slate-600">
                  <div v-if="e.note">{{ e.note }}</div>
                  <div v-if="detailText(e)" class="tw-text-xs si-muted">{{ detailText(e) }}</div>
                </div>
              </q-timeline-entry>
              <q-timeline-entry :subtitle="`${formatDateTime(inv.created_at)}${inv.created_by ? ' · ' + inv.created_by : ''}`" icon="edit" color="grey-5">
                <template #title><span class="tw-text-sm tw-font-semibold">Draft created</span></template>
              </q-timeline-entry>
            </q-timeline>
          </section>
        </div>

        <!-- Right column -->
        <aside class="tw-grid tw-gap-5 tw-content-start">
          <div class="si-card tw-p-5">
            <div class="si-section-title tw-mb-4">Amount</div>
            <dl class="tw-m-0 tw-grid tw-gap-2 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Amount</dt><dd class="tw-m-0">{{ formatINR(inv.gross_total) }}</dd></div>
              <div v-if="Number(inv.line_discount_total)" class="tw-flex tw-justify-between"><dt class="si-muted">Line discounts</dt><dd class="tw-m-0 tw-text-emerald-700">− {{ formatINR(inv.line_discount_total) }}</dd></div>
              <div v-if="Number(inv.bill_discount)" class="tw-flex tw-justify-between"><dt class="si-muted">Bill discount</dt><dd class="tw-m-0 tw-text-emerald-700">− {{ formatINR(inv.bill_discount) }}</dd></div>
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Taxable value</dt><dd class="tw-m-0">{{ formatINR(inv.subtotal) }}</dd></div>
              <template v-if="inv.doc_type === 'tax_invoice'">
                <div v-if="inv.is_interstate" class="tw-flex tw-justify-between"><dt class="si-muted">IGST</dt><dd class="tw-m-0">{{ formatINR(inv.igst_total) }}</dd></div>
                <template v-else>
                  <div class="tw-flex tw-justify-between"><dt class="si-muted">CGST</dt><dd class="tw-m-0">{{ formatINR(inv.cgst_total) }}</dd></div>
                  <div class="tw-flex tw-justify-between"><dt class="si-muted">SGST</dt><dd class="tw-m-0">{{ formatINR(inv.sgst_total) }}</dd></div>
                </template>
              </template>
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Round off</dt><dd class="tw-m-0">{{ formatINR(inv.round_off) }}</dd></div>
              <div class="tw-flex tw-justify-between tw-items-baseline tw-pt-3 tw-mt-1 tw-border-t tw-border-dashed tw-border-slate-200">
                <dt class="tw-font-semibold tw-text-slate-800">Total</dt>
                <dd class="tw-m-0 tw-text-2xl tw-font-bold tw-text-slate-900">{{ formatINR(inv.total) }}</dd>
              </div>
              <div class="tw-text-xs si-muted">{{ inv.amount_in_words }}</div>
              <div v-if="showCost" class="tw-flex tw-justify-between tw-pt-2 tw-border-t tw-border-slate-100">
                <dt class="si-muted">Cost · margin</dt>
                <dd class="tw-m-0">{{ formatINR(inv.cost_total) }} · <b :class="marginTotal < 0 ? 'tw-text-red-600' : 'tw-text-emerald-700'">{{ formatINR(marginTotal) }}</b></dd>
              </div>
            </dl>
            <div v-if="inv.override_by" class="tw-mt-3 tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-p-3 tw-text-xs tw-text-amber-900">
              <b>Price override</b> by {{ inv.override_by }}: {{ inv.override_reason }}
            </div>
          </div>

          <div v-if="!cancelled" class="si-card tw-p-5">
            <div class="tw-flex tw-items-center tw-justify-between tw-mb-3">
              <div class="si-section-title">Payment</div>
              <StatusBadge v-bind="badge(PAYMENT_STATUS, inv.payment_status)" />
            </div>
            <div class="tw-h-2 tw-rounded-full tw-bg-slate-100 tw-overflow-hidden tw-mb-3">
              <div class="tw-h-full tw-bg-emerald-500 tw-transition-all" :style="{ width: `${paidPercent}%` }" />
            </div>
            <dl class="tw-m-0 tw-grid tw-gap-1.5 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Settled</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(inv.amount_paid) }}</dd></div>
              <div class="tw-flex tw-justify-between tw-font-semibold"><dt>Still due</dt><dd class="tw-m-0 tw-tabular-nums">{{ formatINR(inv.balance_due) }}</dd></div>
            </dl>
            <div v-if="inv.settlements && inv.settlements.length" class="tw-mt-3 tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100">
              <div v-for="a in inv.settlements" :key="a.id" class="tw-flex tw-items-center tw-gap-2 tw-px-3 tw-py-2 tw-text-sm">
                <q-icon :name="settleIcon(a)" size="16px" class="tw-text-emerald-600" />
                <div class="tw-flex-1 tw-min-w-0">
                  <router-link v-if="settleLink(a)" :to="settleLink(a)" class="tw-font-mono tw-text-brand-600 tw-no-underline">{{ a.reference_no }}</router-link>
                  <span v-else class="tw-font-mono">{{ a.reference_no }}</span>
                  <div class="tw-text-[11px] si-muted">{{ settleLabel(a) }} · {{ formatDate(a.entry_date) }}</div>
                </div>
                <span class="tw-tabular-nums tw-font-medium">{{ formatINR(a.amount) }}</span>
              </div>
            </div>
            <div v-if="inv.credit_override_by" class="tw-mt-3 tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-p-3 tw-text-xs tw-text-amber-900">
              <b>Over credit limit</b>, allowed by {{ inv.credit_override_by }}: {{ inv.credit_override_reason }}
            </div>
          </div>

          <div class="si-card tw-p-5">
            <div class="si-section-title tw-mb-3">Customer</div>
            <div class="tw-font-semibold tw-text-slate-900">{{ inv.customer.name }}</div>
            <div class="tw-text-sm tw-text-slate-600 tw-mt-1 tw-grid tw-gap-0.5">
              <div v-if="inv.customer.phone"><q-icon name="call" size="14px" /> {{ inv.customer.phone }}</div>
              <div v-if="inv.customer.gstin" class="tw-font-mono tw-text-xs">GSTIN {{ inv.customer.gstin }}</div>
              <div v-if="inv.customer.address" class="tw-text-xs">{{ inv.customer.address }}</div>
              <div class="tw-text-xs si-muted">Place of supply: {{ inv.place_of_supply_name || '—' }} ({{ inv.place_of_supply || '—' }})</div>
              <div class="tw-text-xs si-muted">Due {{ formatDate(inv.due_date) }}</div>
            </div>
            <q-btn v-if="canCustomers" flat dense no-caps color="primary" class="si-btn tw-mt-2 tw--ml-2" icon="history" label="Purchase history"
                   :to="{ name: 'customer-detail', params: { id: inv.customer_id } }" />
          </div>

          <div v-if="inv.delivery.method" class="si-card tw-p-5">
            <div class="si-section-title tw-mb-3">Delivery</div>
            <dl class="tw-m-0 tw-grid tw-gap-1.5 tw-text-sm">
              <div v-for="row in deliveryRows" :key="row.label" class="tw-flex tw-justify-between tw-gap-3">
                <dt class="si-muted">{{ row.label }}</dt><dd class="tw-m-0 tw-text-right">{{ row.value }}</dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>

      <CustomerPaymentDialog v-model="payOpen" :customer="payCustomer" :invoice-id="inv.id" :amount="inv.balance_due" @saved="load" />
      <ReturnFormDialog v-model="returnOpen" :invoice="inv" @saved="r => $router.push({ name: 'goods-return-detail', params: { id: r.id } })" />
      <DeliveryDialog v-model="deliveryOpen" :invoice="inv" :mode="deliveryMode" @done="onDelivery" />

      <FormDialog v-model="cancelOpen" title="Cancel this bill?" :subtitle="`${inv.number} · ${formatINR(inv.total)}`" icon="block"
                  submit-label="Cancel bill" :saving="cancelling" @open="cancelReason = ''" @submit="cancelBill">
        <p class="tw-text-sm tw-text-slate-600 tw-mt-0">
          The {{ inv.total_pieces }} reserved pieces go back to stock. The number {{ inv.number }} stays on record as cancelled.
        </p>
        <q-input v-model="cancelReason" class="si-field" outlined dense autofocus label="Reason *" :rules="[v => !!(v && v.trim()) || 'Give a reason']" />
      </FormDialog>
    </template>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatDateTime, formatINR } from '@/utils/format'
import FormDialog from '@/components/FormDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import DeliveryDialog from './DeliveryDialog.vue'
import CustomerPaymentDialog from '@/pages/receivables/CustomerPaymentDialog.vue'
import ReturnFormDialog from '@/pages/returns/ReturnFormDialog.vue'
import { RETURN_STATUS } from '@/pages/receivables/receivables'
import { DELIVERY_METHODS, DELIVERY_STATUS, ORDER_STATUS, PAYMENT_STATUS, badge, quantityLabel, whatsappLink } from './sales'

const BEFORE_DISPATCH = ['in_shop', 'ready_for_dispatch']

export default {
  name: 'InvoiceDetailPage',
  components: { CustomerPaymentDialog, DeliveryDialog, FormDialog, PageHeader, ReturnFormDialog, StatusBadge },
  data () {
    return { RETURN_STATUS, PAYMENT_STATUS, payOpen: false, returnOpen: false, inv: null, deliveryOpen: false, deliveryMode: 'dispatch', cancelOpen: false, cancelReason: '', cancelling: false, cancelKey: null }
  },
  computed: {
    ...mapStores(useAuthStore),
    id () { return Number(this.$route.params.id) },
    cancelled () { return this.inv.order_status === 'cancelled' },
    open () { return ['confirmed', 'processing'].includes(this.inv.order_status) },
    beforeDispatch () { return BEFORE_DISPATCH.includes(this.inv.delivery_status) },
    canDispatch () { return this.open && this.beforeDispatch && this.authStore.can('invoices.dispatch') },
    canCancel () { return this.open && this.beforeDispatch && this.authStore.can('invoices.cancel') },
    canAmend () { return this.canCancel && this.authStore.can('invoices.create') && !this.inv.replaced_by },
    canUpdateDelivery () {
      return this.authStore.can('orders.manage') && !this.cancelled &&
        !['delivered', 'failed_returned'].includes(this.inv.delivery_status)
    },
    canReceive () { return !this.cancelled && Number(this.inv.balance_due) > 0 && this.authStore.can('payments.create') },
    canReturn () { return !!this.inv.returnable && this.authStore.can('returns.create') },
    payCustomer () { return { id: this.inv.customer_id, name: this.inv.customer.name } },
    paidPercent () { return Number(this.inv.total) ? Math.min(100, (Number(this.inv.amount_paid) / Number(this.inv.total)) * 100) : 0 },
    canBundles () { return this.authStore.can('bundles.view') },
    canCustomers () { return this.authStore.can('customers.view') && this.authStore.can('invoices.view') },
    showCost () { return this.inv.cost_total !== undefined },
    marginTotal () { return (Number(this.inv.subtotal) - Number(this.inv.cost_total)).toFixed(2) },
    statusCards () {
      const i = this.inv
      return [
        { title: 'Order', icon: 'receipt_long', badge: badge(ORDER_STATUS, i.order_status), note: i.confirmed_by ? `Confirmed by ${i.confirmed_by}` : '' },
        { title: 'Delivery', icon: 'local_shipping', badge: badge(DELIVERY_STATUS, i.delivery_status), note: i.delivery.method ? DELIVERY_METHODS[i.delivery.method] : 'Not dispatched yet' },
        { title: 'Payment', icon: 'payments', badge: badge(PAYMENT_STATUS, i.payment_status), note: i.order_status === 'cancelled' ? 'Bill cancelled' : `Paid ${formatINR(i.amount_paid)} · due ${formatINR(i.balance_due)}` }
      ]
    },
    deliveryRows () {
      const d = this.inv.delivery
      return [
        { label: 'Method', value: DELIVERY_METHODS[d.method] },
        { label: 'Transporter', value: d.transporter },
        { label: 'LR / tracking', value: d.tracking_no },
        { label: 'Vehicle', value: d.vehicle_no },
        { label: 'Dispatched', value: d.dispatch_date && formatDate(d.dispatch_date) },
        { label: 'Expected', value: d.expected_delivery_date && formatDate(d.expected_delivery_date) },
        { label: 'Delivered', value: d.delivered_at && formatDateTime(d.delivered_at) },
        { label: 'Address', value: d.address }
      ].filter(r => r.value)
    }
  },
  watch: {
    '$route.params.id' () { if (this.$route.name === 'invoice-detail') this.load() }
  },
  created () { this.load() },
  methods: {
    formatDate,
    formatDateTime,
    formatINR,
    quantityLabel,
    badge,
    settleLabel (a) {
      return { payment: 'Receipt', credit_note: 'Credit note (goods returned)', opening: 'Opening advance', invoice_cancel: 'Cancelled bill' }[a.entry_type] || a.entry_type
    },
    settleIcon (a) { return a.entry_type === 'credit_note' ? 'assignment_return' : 'payments' },
    settleLink (a) {
      if (a.reference_type === 'customer_payment') return { name: 'print-receipt', params: { id: a.reference_id } }
      if (a.reference_type === 'goods_return') return { name: 'goods-return-detail', params: { id: a.reference_id } }
      if (a.reference_type === 'invoice') return { name: 'invoice-detail', params: { id: a.reference_id } }
      return null
    },
    async load () {
      try {
        const { data } = await api.get(`/invoices/${this.id}`)
        if (data.data.order_status === 'draft') {
          this.$router.replace({ name: 'bill-edit', params: { id: this.id } })
          return
        }
        this.inv = data.data
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'invoices' })
      }
    },
    printRoute (format) { return { name: 'print-invoice', params: { id: this.inv.id }, query: { format } } },
    openDelivery (mode) {
      this.deliveryMode = mode
      this.deliveryOpen = true
    },
    onDelivery (inv) {
      this.inv = inv
      this.$q.notify({ type: 'positive', message: `${inv.number}: ${DELIVERY_STATUS[inv.delivery_status][0]}` })
    },
    eventTitle (e) {
      const map = e.kind === 'order' ? ORDER_STATUS : DELIVERY_STATUS
      return `${e.kind === 'order' ? 'Order' : 'Delivery'}: ${(map[e.to_status] || [e.to_status])[0]}`
    },
    eventColor (e) {
      const tone = (e.kind === 'order' ? ORDER_STATUS : DELIVERY_STATUS)[e.to_status]?.[1]
      return { success: 'positive', danger: 'negative', neutral: 'grey-6', warning: 'warning', info: 'info' }[tone] || 'primary'
    },
    detailText (e) {
      const d = e.details || {}
      return [d.method && DELIVERY_METHODS[d.method], d.transporter, d.tracking_no && `LR ${d.tracking_no}`, d.vehicle_no,
        d.expected_delivery_date && `expected ${formatDate(d.expected_delivery_date)}`].filter(Boolean).join(' · ')
    },
    shareWhatsApp () {
      const i = this.inv
      const text = `Dear ${i.customer.name},\n\nYour ${i.doc_label.toLowerCase()} ${i.number} dated ${formatDate(i.invoice_date)} ` +
        `for ${formatINR(i.total)} (${i.total_pieces} pcs) is attached.` +
        (i.delivery.tracking_no ? `\nDispatched via ${i.delivery.transporter || 'transport'}, LR ${i.delivery.tracking_no}.` : '') +
        `\n\nThank you,\n${this.authStore.business?.name || ''}`
      if (!i.customer.phone) this.$q.notify({ type: 'warning', message: 'This customer has no phone number: choose the chat in WhatsApp.' })
      this.$q.notify({ type: 'info', message: 'Attach the PDF: Print / PDF → Save as PDF, then add it to the chat.', timeout: 5000 })
      window.open(whatsappLink(i.customer.phone, text), '_blank', 'noopener')
    },
    amend () {
      this.$q.dialog({
        title: `Amend ${this.inv.number}?`,
        message: 'A copy opens as a draft for you to correct. When you confirm it, it gets a new number and ' +
          `${this.inv.number} is cancelled in the same step. Until then ${this.inv.number} stays valid.`,
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Back', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Start amendment', color: 'primary' }
      }).onOk(async () => {
        try {
          const { data } = await api.post(`/invoices/${this.inv.id}/amend`, {}, withIdempotency())
          this.$router.push({ name: 'bill-edit', params: { id: data.data.id } })
        } catch (err) {
          notifyError(err)
          if (err.code === 'amendment_open' && err.details?.invoice_id) {
            this.$router.push({ name: 'bill-edit', params: { id: err.details.invoice_id } })
          }
        }
      })
    },
    async cancelBill () {
      this.cancelling = true
      try {
        const { data } = await api.post(`/invoices/${this.inv.id}/cancel`, { reason: this.cancelReason.trim() }, withIdempotency())
        this.inv = data.data
        this.cancelOpen = false
        this.$q.notify({ type: 'positive', message: `${data.data.number} cancelled; pieces are back in stock` })
      } catch (err) {
        notifyError(err)
      } finally {
        this.cancelling = false
      }
    }
  }
}
</script>

<style scoped>
.si-btn-whatsapp { color: #128c4a; }
</style>
