<template>
  <q-page class="tw-p-4 lg:tw-p-6 tw-max-w-[1500px] tw-mx-auto">
    <div v-if="loading" class="tw-grid tw-gap-5">
      <q-skeleton height="90px" class="tw-rounded-card" />
      <q-skeleton height="360px" class="tw-rounded-card" />
    </div>

    <template v-else>
      <PageHeader :title="pageTitle" :subtitle="pageSubtitle">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Bills" :to="{ name: 'invoices' }" />
          <q-btn v-if="invoice" flat no-caps color="negative" class="si-btn" icon="delete_outline"
                 :label="editing ? 'Discard changes' : 'Delete draft'" @click="removeDraft" />
          <q-btn outline no-caps color="primary" class="si-btn" icon="save" label="Save draft" :loading="saving" @click="save()">
            <q-tooltip>Ctrl + S</q-tooltip>
          </q-btn>
          <q-btn v-if="canConfirm" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="task_alt"
                 :label="editing ? `Save changes to ${editing.number}` : form.doc_type === 'estimate' ? 'Confirm estimate' : 'Confirm bill'"
                 :loading="confirming" @click="askConfirm">
            <q-tooltip>F9</q-tooltip>
          </q-btn>
        </template>
      </PageHeader>

      <div v-if="editing" class="tw-mb-4 tw-grid tw-gap-2">
        <div class="tw-flex tw-items-start tw-gap-3 tw-rounded-card tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-px-5 tw-py-3 tw-text-sm tw-text-amber-900">
          <q-icon name="edit_note" size="22px" />
          <span>Editing <b class="tw-font-mono">{{ editing.number }}</b> (version {{ editing.revision_no }}, {{ formatINR(editing.total) }}).
            Saving keeps the number and keeps this version in the bill's history. Stock and the customer's account change by
            the difference. Until you save, {{ editing.number }} stays as it is.
            <template v-if="editing.dispatched"> The goods have left: added pieces leave stock now, removed pieces come back into stock.</template>
          </span>
        </div>
        <div v-if="pastMonth" class="tw-flex tw-items-start tw-gap-3 tw-rounded-card tw-bg-red-50 tw-ring-1 tw-ring-red-600/20 tw-px-5 tw-py-3 tw-text-sm tw-text-red-900">
          <q-icon name="warning" size="22px" />
          <span>This bill is from <b>{{ billMonth }}</b>. If that month's GST return is already filed, the change also has to be
            reported in the next return. Check with your accountant.</span>
        </div>
      </div>

      <!-- Scan bar -->
      <section class="si-card tw-p-4 tw-mb-4 si-scan-card">
        <form class="tw-flex tw-gap-3" @submit.prevent="scan">
          <q-input ref="scan" v-model="query" class="si-field si-scan-input tw-flex-1" outlined autofocus
                   placeholder="Scan a design or bundle QR, or type a bundle code (B-00012)…" :loading="scanning"
                   input-class="tw-font-mono tw-text-lg" @blur="refocusSoon">
            <template #prepend><q-icon name="qr_code_scanner" size="30px" class="tw-text-brand-600" /></template>
          </q-input>
          <q-btn type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary tw-px-6" icon="add_shopping_cart" label="Add" />
        </form>
        <div class="tw-text-xs si-muted tw-mt-2">
          A design QR asks for the colour and pieces and takes them from the oldest bundles first.
          A bundle QR adds the whole bundle; change pieces on the line to sell part of it.
          <b>F2</b> scan · <b>Ctrl+S</b> save · <b>F9</b> confirm.
        </div>
        <div v-if="scanProblem" class="tw-mt-3 tw-flex tw-items-center tw-gap-2 tw-rounded-xl tw-bg-red-50 tw-ring-1 tw-ring-red-600/20 tw-px-3 tw-py-2 tw-text-sm tw-text-red-800">
          <q-icon name="error_outline" size="18px" /> <span>{{ scanProblem }}</span>
        </div>
      </section>

      <div class="tw-grid tw-gap-4 2xl:tw-grid-cols-[1fr_360px]">
        <div class="tw-grid tw-gap-4 tw-content-start tw-min-w-0">
          <!-- Customer and bill -->
          <section class="si-card tw-p-5">
            <div class="tw-flex tw-flex-wrap tw-items-center tw-justify-between tw-gap-3 tw-mb-3">
              <div class="si-section-title">Customer &amp; bill</div>
              <q-btn-toggle v-model="form.doc_type" no-caps unelevated rounded toggle-color="primary" color="white" text-color="grey-8"
                            :disable="!!editing"
                            class="si-toggle" :options="[{ label: 'Tax invoice', value: 'tax_invoice' }, { label: 'Estimate (no GST)', value: 'estimate' }]" />
            </div>
            <div class="tw-grid sm:tw-grid-cols-2 lg:tw-grid-cols-4 tw-gap-x-4 tw-gap-y-1">
              <RemoteSelect v-model="form.customer_id" class="lg:tw-col-span-2" endpoint="/customers" :params="{ is_active: true }"
                            label="Customer *" :initial="customer" clearable
                            :option-caption="c => [c.code, c.phone, c.city, c.gstin].filter(Boolean).join(' · ')"
                            :error="!!errors.customer_id" :error-message="errors.customer_id" @selected="c => (customer = c)" />
              <q-input v-model="form.invoice_date" class="si-field" outlined dense type="date" stack-label label="Bill date *"
                       :error="!!errors.invoice_date" :error-message="errors.invoice_date" />
              <q-input v-model="form.due_date" class="si-field" outlined dense type="date" stack-label label="Due date"
                       hint="Blank = business default" :error="!!errors.due_date" :error-message="errors.due_date" />
              <q-input v-model="form.notes" class="si-field sm:tw-col-span-2 lg:tw-col-span-4" outlined dense label="Notes (printed on the bill)"
                       :error="!!errors.notes" :error-message="errors.notes" />
            </div>
            <div class="tw-mt-1 tw-flex tw-flex-wrap tw-gap-2">
              <StatusBadge v-if="form.doc_type === 'estimate'" label="Estimate · not a tax invoice · no GST" tone="warning" />
              <StatusBadge v-else :label="taxModeLabel" :tone="taxMode === 'unknown' ? 'warning' : 'info'" />
              <StatusBadge v-if="customer && customer.credit_limit" :label="`Credit limit ${formatINR(customer.credit_limit)}`" tone="neutral" />
            </div>
          </section>

          <!-- Lines -->
          <section class="si-card tw-overflow-hidden">
            <div class="tw-flex tw-items-center tw-justify-between tw-px-5 tw-py-3.5 tw-border-b tw-border-slate-200/70">
              <div>
                <div class="si-section-title">Bundles on this bill</div>
                <div class="tw-text-xs si-muted">Rates are per piece, before GST. Part of a bundle is priced in proportion.</div>
              </div>
              <div class="tw-text-sm tw-text-slate-600">{{ lines.length }} {{ lines.length === 1 ? 'line' : 'lines' }} · {{ preview.pieces }} pcs</div>
            </div>
            <div v-if="errors.lines" class="tw-px-5 tw-pt-3 tw-text-sm tw-text-red-600">{{ errors.lines }}</div>
            <div class="tw-overflow-x-auto">
              <table class="tw-w-full tw-text-sm tw-border-collapse">
                <thead>
                  <tr class="tw-bg-slate-50 tw-text-left tw-text-xs tw-uppercase tw-tracking-wide tw-text-slate-500">
                    <th class="tw-px-3 tw-py-2.5 tw-w-8">#</th>
                    <th class="tw-px-2 tw-py-2.5 tw-min-w-[220px]">Bundle / design</th>
                    <th class="tw-px-2 tw-py-2.5 tw-w-[110px] tw-min-w-[110px]">Pieces</th>
                    <th class="tw-px-2 tw-py-2.5 tw-w-[130px] tw-min-w-[130px]">Rate / pc</th>
                    <th class="tw-px-2 tw-py-2.5 tw-w-[92px] tw-min-w-[92px]">Disc %</th>
                    <th class="tw-px-3 tw-py-2.5 tw-text-right tw-min-w-[120px]">Amount</th>
                    <th class="tw-w-10" />
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(line, i) in lines" :key="line.key" :ref="`row-${line.bundle_id}`"
                      :class="['tw-border-t tw-border-slate-100 tw-align-top', { 'si-flash': line.flash }]">
                    <td class="tw-px-3 tw-py-3 tw-text-slate-400">{{ i + 1 }}</td>
                    <td class="tw-px-2 tw-py-2.5">
                      <div class="tw-flex tw-items-center tw-gap-2">
                        <span class="tw-font-mono tw-font-semibold tw-text-brand-700">{{ line.code }}</span>
                        <span class="tw-text-xs si-muted">{{ quantityLabel({ pieces: Number(line.pieces) || 0, bundle_pieces_total: line.pieces_total }) }}</span>
                      </div>
                      <div class="tw-font-medium tw-text-slate-900">{{ line.product.name }}</div>
                      <div class="tw-text-xs si-muted">{{ [line.product.sku, line.product.design_no && `Design ${line.product.design_no}`, line.product.color].filter(Boolean).join(' · ') }}</div>
                      <div v-if="lowStock(line)" class="tw-mt-1 tw-inline-flex tw-items-center tw-gap-1 tw-rounded-md tw-bg-amber-50 tw-px-2 tw-py-0.5 tw-text-[11px] tw-text-amber-800 tw-ring-1 tw-ring-amber-600/20">
                        <q-icon name="notifications_active" size="13px" /> Low stock: {{ lowStock(line) }} pcs of this design left after this bill
                      </div>
                      <div v-if="lineError(i, 'bundle_id')" class="tw-text-xs tw-text-red-600 tw-mt-1">{{ lineError(i, 'bundle_id') }}</div>
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model.number="line.pieces" class="si-field" outlined dense type="number" min="1" :max="line.can_sell"
                               :error="!!lineError(i, 'pieces')" :error-message="lineError(i, 'pieces')" />
                      <div class="tw-text-[11px] si-muted tw-mt-0.5 tw-pl-1">of {{ line.can_sell }} available</div>
                      <div v-if="returnedOf(line)" class="tw-text-[11px] tw-text-amber-700 tw-mt-0.5 tw-pl-1">{{ returnedOf(line) }} returned: keep at least {{ returnedOf(line) }}</div>
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model="line.rate" class="si-field" outlined dense inputmode="decimal" prefix="₹"
                               :readonly="!canOverride" :placeholder="fromPaise(preview.rows[i].listRate)"
                               :error="!!lineError(i, 'rate_per_piece')" :error-message="lineError(i, 'rate_per_piece')">
                        <q-tooltip v-if="!canOverride">Changing the rate needs a price override (Owner)</q-tooltip>
                      </q-input>
                      <div class="tw-text-[11px] tw-mt-0.5 tw-pl-1" :class="preview.rows[i].overridden ? 'tw-text-amber-700 tw-font-medium' : 'si-muted'">
                        {{ preview.rows[i].overridden ? `Changed · list ₹${fromPaise(preview.rows[i].listRate)}` : 'List rate' }}
                      </div>
                    </td>
                    <td class="tw-px-2 tw-py-2">
                      <q-input v-model="line.discount" class="si-field" outlined dense inputmode="decimal" suffix="%"
                               :error="!!lineError(i, 'discount_percent')" :error-message="lineError(i, 'discount_percent')" />
                    </td>
                    <td class="tw-px-3 tw-py-3 tw-text-right tw-whitespace-nowrap">
                      <div class="tw-font-semibold tw-text-slate-900">{{ formatINR(fromPaise(preview.rows[i].amount - preview.rows[i].discount)) }}</div>
                      <div v-if="preview.rows[i].discount" class="tw-text-[11px] si-muted tw-line-through">{{ formatINR(fromPaise(preview.rows[i].amount)) }}</div>
                      <div v-if="form.doc_type !== 'estimate'" class="tw-text-[11px] si-muted">+ GST {{ Number(line.product.gst_rate) }}%</div>
                    </td>
                    <td class="tw-pr-2 tw-py-2">
                      <q-btn flat round dense icon="close" size="sm" class="tw-text-slate-400" :disable="!!returnedOf(line)" @click="removeLine(i)" />
                    </td>
                  </tr>
                  <tr v-if="!lines.length">
                    <td colspan="7" class="tw-px-5 tw-py-12 tw-text-center si-muted">
                      <q-icon name="qr_code_scanner" size="40px" class="tw-text-slate-300" />
                      <div class="tw-mt-2">Scan the first bundle to start the bill.</div>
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
            <div class="si-section-title tw-mb-4">Bill summary</div>
            <dl class="tw-m-0 tw-grid tw-gap-2 tw-text-sm">
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Amount</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.gross)) }}</dd></div>
              <div v-if="preview.lineDiscount" class="tw-flex tw-justify-between"><dt class="si-muted">Line discounts</dt><dd class="tw-m-0 tw-text-emerald-700">− {{ formatINR(fromPaise(preview.lineDiscount)) }}</dd></div>
              <div class="tw-flex tw-justify-between tw-items-center">
                <dt class="si-muted">Bill discount</dt>
                <dd class="tw-m-0">
                  <q-input v-model="form.bill_discount" class="si-field tw-w-[120px]" outlined dense inputmode="decimal" prefix="₹"
                           input-class="tw-text-right" hide-bottom-space :error="!!errors.bill_discount || preview.billTooBig"
                           :error-message="errors.bill_discount || 'More than the bill'" />
                </dd>
              </div>
              <div class="tw-flex tw-justify-between tw-pt-2 tw-border-t tw-border-slate-100"><dt class="si-muted">Taxable value</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.taxable)) }}</dd></div>
              <template v-if="form.doc_type !== 'estimate'">
                <div v-if="interstate" class="tw-flex tw-justify-between"><dt class="si-muted">IGST</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.igst)) }}</dd></div>
                <template v-else>
                  <div class="tw-flex tw-justify-between"><dt class="si-muted">CGST</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.cgst)) }}</dd></div>
                  <div class="tw-flex tw-justify-between"><dt class="si-muted">SGST</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.sgst)) }}</dd></div>
                </template>
              </template>
              <div class="tw-flex tw-justify-between"><dt class="si-muted">Round off</dt><dd class="tw-m-0">{{ formatINR(fromPaise(preview.roundOff)) }}</dd></div>
              <div class="tw-flex tw-justify-between tw-items-baseline tw-pt-3 tw-mt-1 tw-border-t tw-border-dashed tw-border-slate-200">
                <dt class="tw-font-semibold tw-text-slate-800">Total</dt>
                <dd class="tw-m-0 tw-text-3xl tw-font-bold tw-text-slate-900 tw-tabular-nums">{{ formatINR(fromPaise(preview.total)) }}</dd>
              </div>
            </dl>

            <div class="tw-mt-4 tw-text-xs" :class="overrideReasons.length ? 'tw-text-amber-800' : 'si-muted'">
              Discount {{ preview.discountPct }}% · staff limit {{ limit }}%
            </div>
            <div v-if="overrideReasons.length" class="tw-mt-3 tw-rounded-xl tw-bg-amber-50 tw-ring-1 tw-ring-amber-600/20 tw-p-3">
              <div class="tw-flex tw-items-center tw-gap-2 tw-text-sm tw-font-medium tw-text-amber-900">
                <q-icon name="admin_panel_settings" size="18px" /> Price override needed
              </div>
              <ul class="tw-m-0 tw-mt-1 tw-pl-5 tw-text-xs tw-text-amber-900">
                <li v-for="r in overrideReasons" :key="r">{{ r }}</li>
              </ul>
              <q-input v-if="canOverride" v-model="form.override_reason" class="si-field tw-mt-2" outlined dense bg-color="white"
                       label="Reason (recorded on the bill) *" :error="!!errors.override_reason" :error-message="errors.override_reason" />
              <div v-else-if="invoice && invoice.override_by" class="tw-text-xs tw-text-amber-900 tw-mt-1">
                Approved by <b>{{ invoice.override_by }}</b>: {{ invoice.override_reason }}. You can change pieces or add bundles;
                a lower rate or a bigger discount than approved needs the owner again.
              </div>
              <div v-else class="tw-text-xs tw-text-amber-900 tw-mt-1">Ask the owner to approve, or reduce the discount to {{ limit }}%.</div>
            </div>
          </div>
        </aside>
      </div>
    </template>

    <!-- Confirm: money received now, credit limit -->
    <q-dialog v-model="confirmOpen">
      <q-card v-if="pending" class="si-dialog tw-max-w-[94vw]" style="width: 520px">
        <q-card-section>
          <div v-if="editing" class="tw-text-lg tw-font-semibold">Save changes to {{ editing.number }}?</div>
          <div v-if="editing" class="tw-text-sm tw-text-slate-600 tw-mt-1">
            <b>{{ pending.customer.name }}</b> · {{ pending.total_pieces }} pieces · {{ formatINR(editing.total) }} →
            <b>{{ formatINR(pending.total) }}</b>. The bill keeps its number; version {{ editing.revision_no }} is kept in its history.
            Money already received stays on the bill; anything more than the new total becomes the customer's advance.
          </div>
          <div v-if="!editing" class="tw-text-lg tw-font-semibold">Confirm {{ pending.doc_type === 'estimate' ? 'estimate' : 'tax invoice' }}?</div>
          <div v-if="!editing" class="tw-text-sm tw-text-slate-600 tw-mt-1">
            <b>{{ pending.customer.name }}</b> · {{ pending.total_pieces }} pieces · <b>{{ formatINR(pending.total) }}</b>.
            The pieces are reserved for this customer and the bill gets its number. After this only the owner or a manager can change it.
          </div>
        </q-card-section>
        <q-card-section v-if="editing" class="tw-pt-0">
          <q-input v-model="editReason" class="si-field" outlined dense autofocus label="Reason for the change *"
                   hint="Kept with the old version, e.g. wrong pieces, wrong rate, wrong customer"
                   :error="!!confirmErrors.edit_reason" :error-message="confirmErrors.edit_reason" />
        </q-card-section>
        <q-card-section v-if="canTakePayment && !editing" class="tw-pt-0">
          <div class="si-eyebrow tw-mb-2">Received now (optional)</div>
          <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-3">
            <q-input v-model="pay.amount" class="si-field" outlined dense inputmode="decimal" prefix="₹" label="Amount"
                     :error="!!confirmErrors['payment.amount']" :error-message="confirmErrors['payment.amount']">
              <template #append><q-btn flat dense no-caps size="sm" color="primary" label="Full" @click="pay.amount = pending.total" /></template>
            </q-input>
            <q-select v-model="pay.payment_method_id" class="si-field" outlined dense label="Method" emit-value map-options :options="methodOptions" />
            <q-input v-if="Number(pay.amount)" v-model="pay.reference_no" class="si-field sm:tw-col-span-2" outlined dense label="Reference (UPI / cheque no.)" />
          </div>
          <div class="tw-text-xs si-muted">Leave empty for a credit sale. A receipt is made automatically.</div>
        </q-card-section>
        <q-card-section v-if="creditBlock" class="tw-pt-0">
          <div class="tw-rounded-xl tw-bg-red-50 tw-ring-1 tw-ring-red-600/20 tw-p-3 tw-text-sm tw-text-red-900">
            <div class="tw-font-semibold tw-mb-1">Over the credit limit</div>
            Limit {{ formatINR(creditBlock.credit_limit) }} · owes now {{ formatINR(creditBlock.balance) }} ·
            after this bill {{ formatINR(creditBlock.after) }} (over by <b>{{ formatINR(creditBlock.over_by) }}</b>).
            <div v-if="!canCreditOverride" class="tw-mt-1">Take a payment now, or ask the owner or a manager to confirm this bill.</div>
          </div>
          <q-input v-if="canCreditOverride" v-model="creditReason" class="si-field tw-mt-3" outlined dense autofocus
                   label="Reason for allowing it *" :error="!!confirmErrors.credit_override_reason" :error-message="confirmErrors.credit_override_reason" />
        </q-card-section>
        <q-card-actions align="right" class="tw-px-4 tw-pb-4">
          <q-btn flat no-caps label="Back" color="grey-8" v-close-popup />
          <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" :loading="confirming"
                 :label="creditBlock && canCreditOverride ? 'Allow and confirm' : editing ? 'Save changes' : 'Confirm'" @click="confirm(pending)" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Design QR scanned: choose the colour and pieces; the oldest bundles are used first -->
    <q-dialog v-model="designOpen" @hide="$refs.scan?.focus()">
      <q-card v-if="design" class="si-dialog tw-max-w-[94vw]" style="width: 560px">
        <q-card-section>
          <div class="tw-text-lg tw-font-semibold">Design {{ design.design_code }}</div>
          <div class="tw-text-sm si-muted">{{ design.supplier.name }} · oldest bundles are sold first</div>
        </q-card-section>
        <q-card-section class="tw-pt-0">
          <div v-if="!design.colours.length" class="tw-text-sm si-muted">No open bundles of this design.</div>
          <div v-else-if="design.colours.length > 1" class="tw-mb-3">
            <div class="si-eyebrow tw-mb-2">Colour</div>
            <div class="tw-flex tw-flex-wrap tw-gap-2">
              <q-btn v-for="c in design.colours" :key="c.product.id" no-caps unelevated rounded
                     :color="pick.product_id === c.product.id ? 'primary' : 'grey-2'"
                     :text-color="pick.product_id === c.product.id ? 'white' : 'grey-9'"
                     :label="`${c.product.color || c.product.name} · ${freeOf(c)} pcs`" :disable="!freeOf(c)"
                     @click="choose(c)" />
            </div>
          </div>
          <template v-if="pickColour">
            <q-input ref="pickPieces" v-model.number="pick.pieces" class="si-field" outlined dense type="number" min="1"
                     :max="freeOf(pickColour)" :label="`Pieces of ${pickColour.product.color || pickColour.product.name} *`"
                     :hint="`${freeOf(pickColour)} available`" :error="!!pickError" :error-message="pickError"
                     @keyup.enter="addFromDesign" />
            <div class="tw-mt-2 tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100">
              <div v-for="row in pickPlan" :key="row.id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2 tw-text-sm">
                <span class="tw-font-mono tw-font-semibold">{{ row.code }}</span>
                <span class="si-muted tw-text-xs">{{ formatINR(row.selling_rate_per_piece) }}/pc · {{ row.free }} free</span>
                <span class="tw-ml-auto tw-font-semibold tw-tabular-nums" :class="row.take ? 'tw-text-emerald-700' : 'tw-text-slate-300'">
                  {{ row.take ? `${row.take} pcs` : '—' }}
                </span>
              </div>
            </div>
          </template>
        </q-card-section>
        <q-card-actions align="right" class="tw-px-4 tw-pb-4">
          <q-btn flat no-caps label="Cancel" color="grey-8" v-close-popup />
          <q-btn unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="add_shopping_cart" label="Add to bill"
                 :loading="picking" :disable="!pickColour" @click="addFromDesign" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatINR } from '@/utils/format'
import { useLookupsStore } from '@/stores/lookups'
import { billAmounts, fromPaise } from '@/utils/money'
import PageHeader from '@/components/PageHeader.vue'
import RemoteSelect from '@/components/RemoteSelect.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { quantityLabel } from './sales'

const CODE_RE = /^B-\d{1,10}$/i
let keySeq = 0
const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())

export default {
  name: 'BillEditorPage',
  components: { PageHeader, RemoteSelect, StatusBadge },

  data () {
    return {
      loading: true,
      saving: false,
      confirming: false,
      confirmOpen: false,
      pending: null,
      pay: {},
      creditBlock: null,
      creditReason: '',
      editReason: '',
      confirmErrors: {},
      designOpen: false,
      design: null,
      pick: { product_id: null, pieces: '' },
      pickError: '',
      picking: false,
      scanning: false,
      invoice: null,
      customer: null,
      query: '',
      scanProblem: '',
      refocusTimer: null,
      errors: {},
      form: this.emptyForm(),
      lines: []
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    id () { return this.$route.params.id ? Number(this.$route.params.id) : null },
    canConfirm () { return this.authStore.can('invoices.confirm') },
    canTakePayment () { return this.authStore.can('payments.create') },
    canCreditOverride () { return this.authStore.can('credit.override') },
    methodOptions () { return useLookupsStore().activePaymentMethods.map(m => ({ label: m.name, value: m.id })) },
    canOverride () { return this.authStore.can('prices.override') },
    limit () { return Number(this.authStore.business?.max_staff_discount_percent ?? 5) },
    editing () { return this.invoice?.editing || null },
    pageTitle () {
      if (this.editing) return `Editing bill ${this.editing.number}`
      return this.invoice ? `Draft bill #${this.invoice.id}` : 'New bill'
    },
    pageSubtitle () {
      if (this.editing) return 'Change pieces, bundles, rates or the customer, then save the changes with a reason.'
      return 'Draft: stock is reserved only when you confirm.'
    },
    billMonth () {
      if (!this.editing) return ''
      return new Date(`${this.editing.invoice_date}T00:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })
    },
    pastMonth () { return !!this.editing && this.editing.invoice_date.slice(0, 7) < today().slice(0, 7) },
    pickColour () { return this.design?.colours.find(c => c.product.id === this.pick.product_id) || null },
    /** Same rule as the server: oldest bundle first, skipping pieces already on this bill. */
    pickPlan () {
      if (!this.pickColour) return []
      let left = Number(this.pick.pieces) || 0
      return this.pickColour.bundles.map(b => {
        const free = Math.max(0, b.pieces_available - this.onBill(b.id))
        const take = Math.min(free, Math.max(left, 0))
        left -= take
        return { ...b, free, take }
      })
    },
    businessState () { return this.authStore.business?.state_code || null },
    taxMode () {
      const s = this.customer?.state_code
      if (!this.businessState) return 'unknown'
      if (!s) return 'intra'
      return s === this.businessState ? 'intra' : 'inter'
    },
    interstate () { return this.taxMode === 'inter' },
    taxModeLabel () {
      if (!this.businessState) return 'Set your business state in Business settings'
      if (this.customer && !this.customer.state_code) return 'Customer state not set · billed as same state'
      return this.interstate ? 'Other state · IGST' : 'Same state · CGST + SGST'
    },
    preview () {
      const p = billAmounts({
        lines: this.lines.map(l => ({ price: l.price, piecesTotal: l.pieces_total, pieces: l.pieces, rate: l.rate, discount: l.discount, gst: l.product.gst_rate })),
        billDiscount: this.form.bill_discount,
        interstate: this.interstate,
        estimate: this.form.doc_type === 'estimate'
      })
      p.pieces = this.lines.reduce((s, l) => s + (Number(l.pieces) || 0), 0)
      return p
    },
    overrideReasons () {
      const r = []
      const changed = this.preview.rows.map((row, i) => (row.overridden ? i + 1 : null)).filter(Boolean)
      if (changed.length) r.push(`Rate changed on line ${changed.join(', ')}`)
      const over = this.lines.map((l, i) => (Number(l.discount || 0) > this.limit ? i + 1 : null)).filter(Boolean)
      if (over.length) r.push(`Discount above ${this.limit}% on line ${over.join(', ')}`)
      if (this.preview.discountPct > this.limit) r.push(`Total discount ${this.preview.discountPct}% is above ${this.limit}%`)
      return r
    }
  },

  watch: {
    '$route.params.id' (id) {
      if (!['bill-new', 'bill-edit'].includes(this.$route.name)) return
      if (id && this.invoice && this.invoice.id === Number(id)) return // just saved: already on screen
      this.load()
    }
  },

  created () { this.load() },
  mounted () { window.addEventListener('keydown', this.onKey) },
  beforeUnmount () {
    window.removeEventListener('keydown', this.onKey)
    clearTimeout(this.refocusTimer)
  },

  methods: {
    formatINR,
    fromPaise,
    quantityLabel,

    emptyForm () {
      return { doc_type: 'tax_invoice', customer_id: null, invoice_date: today(), due_date: '', notes: '', bill_discount: '', override_reason: '' }
    },

    onKey (e) {
      if (e.key === 'F2') { e.preventDefault(); this.$refs.scan?.focus() }
      if (e.key === 'F9') { e.preventDefault(); if (this.canConfirm) this.askConfirm() }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); this.save() }
    },

    refocusSoon () {
      clearTimeout(this.refocusTimer)
      this.refocusTimer = setTimeout(() => {
        const active = document.activeElement
        if (!document.querySelector('.q-dialog') && (!active || active === document.body)) this.$refs.scan?.focus()
      }, 300)
    },

    async load () {
      this.errors = {}
      this.scanProblem = ''
      if (!this.id) {
        this.invoice = null
        this.customer = null
        this.form = this.emptyForm()
        this.lines = []
        this.loading = false
        return
      }
      this.loading = true
      try {
        const { data } = await api.get(`/invoices/${this.id}`)
        if (data.data.order_status !== 'draft') {
          this.$router.replace({ name: 'invoice-detail', params: { id: this.id } })
          return
        }
        await this.setInvoice(data.data)
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'invoices' })
      } finally {
        this.loading = false
      }
    },

    async setInvoice (inv) {
      this.invoice = inv
      this.customer = inv.customer
      this.form = {
        doc_type: inv.doc_type, customer_id: inv.customer_id, invoice_date: inv.invoice_date, due_date: inv.due_date || '',
        notes: inv.notes || '', bill_discount: Number(inv.bill_discount) ? inv.bill_discount : '', override_reason: inv.override_reason || ''
      }
      // Current stock for each bundle, so the line shows what can still be sold.
      const stock = {}
      await Promise.all(inv.lines.map(async l => {
        try {
          const { data } = await api.get(`/bundles/${l.bundle_id}`)
          stock[l.bundle_id] = data.data
        } catch (e) { /* shown by the server on save */ }
      }))
      const held = inv.replaces_invoice_id ? await this.heldByOriginal(inv.replaces_invoice_id) : {}
      this.lines = inv.lines.map(l => {
        const b = stock[l.bundle_id]
        return {
          key: ++keySeq, bundle_id: l.bundle_id, code: l.bundle_code, product: l.product,
          pieces: l.pieces, pieces_total: l.bundle_pieces_total, price: l.list_price_per_bundle,
          rate: l.rate_overridden ? l.rate_per_piece : '', discount: Number(l.discount_percent) ? l.discount_percent : '',
          can_sell: b ? b.pieces_available + (held[l.bundle_id] || 0) : l.pieces,
          product_stock: b?.product_stock || null
        }
      })
    },

    async heldByOriginal (id) {
      try {
        const { data } = await api.get(`/invoices/${id}`)
        return Object.fromEntries(data.data.lines.map(l => [l.bundle_id, l.pieces]))
      } catch (e) { return {} }
    },

    async scan () {
      const raw = this.query.trim()
      if (!raw) return
      this.scanning = true
      this.scanProblem = ''
      try {
        const found = CODE_RE.test(raw) ? await this.byCode(raw.toUpperCase()) : (await api.get(`/scan/${encodeURIComponent(raw)}`)).data.data
        if (found.kind === 'design') this.openDesign(found)
        else this.addBundle(found)
      } catch (err) {
        if (err.status === 410) this.scanProblem = err.message
        else if (err.status === 404) this.scanProblem = `No bundle found for "${raw}". Check the label belongs to this shop.`
        else this.scanProblem = err.message
      } finally {
        this.scanning = false
        this.query = ''
        if (!this.designOpen) this.$refs.scan?.focus()
      }
    },

    async byCode (code) {
      const { data } = await api.get('/bundles', { params: { q: code, page_size: 5 } })
      const match = data.items.find(b => b.code.toUpperCase() === code)
      if (!match) throw Object.assign(new Error('not found'), { status: 404 })
      const { data: full } = await api.get(`/bundles/${match.id}`)
      return full.data
    },

    addBundle (b) {
      const existing = this.lines.find(l => l.bundle_id === b.id)
      if (existing) {
        this.scanProblem = `${b.code} is already on this bill (line ${this.lines.indexOf(existing) + 1}). Change its pieces there.`
        this.flash(existing)
        return
      }
      if (b.pieces_available <= 0) {
        this.scanProblem = `${b.code} has no pieces available (${b.pieces_reserved} reserved, ${b.pieces_sold} sold).`
        return
      }
      const line = {
        key: ++keySeq, bundle_id: b.id, code: b.code, product: b.product, pieces: b.pieces_available,
        pieces_total: b.pieces_total, price: b.selling_price_per_bundle, rate: '', discount: '',
        can_sell: b.pieces_available, product_stock: b.product_stock || null, flash: false
      }
      this.lines.push(line)
      this.flash(line)
      this.$q.notify({ type: 'positive', message: `${b.code} added: ${b.product.name}, ${b.pieces_available} pcs`, timeout: 1200, position: 'top' })
    },

    flash (line) {
      line.flash = true
      setTimeout(() => { line.flash = false }, 900)
    },

    removeLine (i) {
      this.lines.splice(i, 1)
      this.errors = {}
      this.$refs.scan?.focus()
    },

    /** Pieces of this design left in the shop after this bill, if that's at or below the reorder level. */
    lowStock (line) {
      const s = line.product_stock
      if (!s || !s.reorder_level) return null
      const onBill = this.lines.filter(l => l.product.id === line.product.id).reduce((a, l) => a + (Number(l.pieces) || 0), 0)
      const left = s.available_pieces - onBill
      return left <= s.reorder_level ? String(Math.max(left, 0)) : null
    },

    lineError (i, field) { return this.errors[`lines.${i}.${field}`] },

    returnedOf (line) { return this.editing ? (this.editing.returned_pieces[String(line.bundle_id)] || 0) : 0 },

    onBill (bundleId) {
      const line = this.lines.find(l => l.bundle_id === bundleId)
      return line ? Number(line.pieces) || 0 : 0
    },
    freeOf (colour) { return colour.bundles.reduce((s, b) => s + Math.max(0, b.pieces_available - this.onBill(b.id)), 0) },

    openDesign (design) {
      this.design = design
      this.pickError = ''
      const usable = design.colours.filter(c => this.freeOf(c) > 0)
      this.pick = { product_id: usable.length === 1 ? usable[0].product.id : null, pieces: '' }
      if (!usable.length) {
        this.scanProblem = `Design ${design.design_code} (${design.supplier.name}) has no pieces left to sell.`
        return
      }
      this.designOpen = true
      this.$nextTick(() => this.$refs.pickPieces?.focus())
    },

    choose (colour) {
      this.pick.product_id = colour.product.id
      this.pickError = ''
      this.$nextTick(() => this.$refs.pickPieces?.focus())
    },

    async addFromDesign () {
      const pieces = Number(this.pick.pieces)
      if (!this.pickColour) return
      if (!Number.isInteger(pieces) || pieces < 1) { this.pickError = 'Enter the pieces'; return }
      this.picking = true
      this.pickError = ''
      try {
        const taken = this.lines.map(l => ({ bundle_id: l.bundle_id, pieces: Number(l.pieces) || 0 }))
        const { data } = await api.post(`/designs/${this.design.id}/pick`, { product_id: this.pick.product_id, pieces, taken })
        for (const b of data.data.bundles) {
          const existing = this.lines.find(l => l.bundle_id === b.id)
          if (existing) {
            existing.pieces = (Number(existing.pieces) || 0) + b.pieces
            this.flash(existing)
          } else {
            const line = {
              key: ++keySeq, bundle_id: b.id, code: b.code, product: b.product, pieces: b.pieces,
              pieces_total: b.pieces_total, price: b.selling_price_per_bundle, rate: '', discount: '',
              can_sell: b.pieces_available, product_stock: b.product_stock || null, flash: false
            }
            this.lines.push(line)
            this.flash(line)
          }
        }
        const n = data.data.bundles.length
        this.$q.notify({ type: 'positive', position: 'top', timeout: 1500,
          message: `${pieces} pcs of design ${this.design.design_code} ${this.pickColour.product.color || ''} added from ${n} bundle${n === 1 ? '' : 's'}` })
        this.designOpen = false
      } catch (err) {
        this.pickError = err.details?.pieces || err.message
      } finally {
        this.picking = false
      }
    },

    payload () {
      const f = this.form
      return {
        doc_type: f.doc_type,
        customer_id: f.customer_id || null,
        invoice_date: f.invoice_date || null,
        due_date: f.due_date || null,
        notes: f.notes || null,
        bill_discount: f.bill_discount === '' ? '0' : f.bill_discount,
        override_reason: f.override_reason || null,
        lines: this.lines.map(l => ({
          bundle_id: l.bundle_id,
          pieces: l.pieces === '' ? null : l.pieces,
          rate_per_piece: l.rate === '' || l.rate === null ? null : l.rate,
          discount_percent: l.discount === '' ? null : l.discount
        }))
      }
    },

    async save ({ quiet = false } = {}) {
      if (!this.lines.length && !this.invoice) {
        this.scanProblem = 'Scan at least one bundle first.'
        return null
      }
      this.saving = true
      this.errors = {}
      try {
        const { data } = this.invoice
          ? await api.patch(`/invoices/${this.invoice.id}`, this.payload())
          : await api.post('/invoices', this.payload())
        const created = !this.invoice
        this.invoice = data.data
        if (!quiet) this.$q.notify({ type: 'positive', message: 'Draft saved' })
        // Wait for the URL change: Quasar closes open dialogs when the route changes.
        if (created) await this.$router.replace({ name: 'bill-edit', params: { id: data.data.id } })
        return data.data
      } catch (err) {
        if (Object.keys(err.details || {}).length) this.errors = err.details
        notifyError(err)
        return null
      } finally {
        this.saving = false
      }
    },

    async askConfirm () {
      if (this.editing) this.editReason = ''
      if (!this.form.customer_id) {
        this.errors = { ...this.errors, customer_id: 'Choose the customer' }
        return
      }
      const saved = await this.save({ quiet: true })
      if (!saved) return
      this.pending = saved
      this.creditBlock = null
      this.creditReason = ''
      this.confirmErrors = {}
      this.pay = { amount: '', payment_method_id: null, reference_no: '' }
      this.confirmOpen = true
      if (this.canTakePayment) {
        try {
          const lookups = useLookupsStore()
          await lookups.fetchPaymentMethods()
          const cash = lookups.activePaymentMethods.find(m => m.kind === 'cash')
          this.pay.payment_method_id = cash ? cash.id : (this.methodOptions[0]?.value ?? null)
        } catch (err) { notifyError(err) }
      }
    },

    async confirm (saved) {
      this.confirmErrors = {}
      const body = {}
      if (Number(this.pay.amount) > 0) {
        if (!this.pay.payment_method_id) { this.confirmErrors['payment.amount'] = 'Choose how it was paid'; return }
        body.payment = { amount: this.pay.amount, payment_method_id: this.pay.payment_method_id, reference_no: this.pay.reference_no || null }
      }
      if (this.creditBlock && this.canCreditOverride) {
        if (!this.creditReason.trim()) { this.confirmErrors.credit_override_reason = 'Give a reason'; return }
        body.credit_override_reason = this.creditReason.trim()
      }
      if (this.editing) {
        if (!this.editReason.trim()) { this.confirmErrors.edit_reason = 'Say why the bill is changed'; return }
        body.edit_reason = this.editReason.trim()
      }
      this.confirming = true
      try {
        const { data } = await api.post(`/invoices/${saved.id}/confirm`, body,
          withIdempotency({}, `invoice-confirm-${saved.id}-${saved.total}-${saved.updated_at || saved.created_at}`))
        this.confirmOpen = false
        this.$q.notify({ type: 'positive', message: this.editing
          ? `${data.data.number} updated (version ${data.data.revision_no}) · ${formatINR(data.data.total)}`
          : `${data.data.number} confirmed · ${formatINR(data.data.total)}` + (body.payment ? ` · ${formatINR(body.payment.amount)} received` : '') })
        this.$router.replace({ name: 'invoice-detail', params: { id: data.data.id } })
      } catch (err) {
        if (err.code === 'credit_limit_exceeded') {
          this.creditBlock = err.details
          if (!this.canCreditOverride) notifyError(err)
        } else if (err.details && (err.details.credit_override_reason || err.details['payment.amount'] || err.details.edit_reason)) {
          this.confirmErrors = err.details
        } else {
          if (Object.keys(err.details || {}).length) this.errors = err.details
          this.confirmOpen = false
          notifyError(err)
        }
      } finally {
        this.confirming = false
      }
    },

    removeDraft () {
      this.$q.dialog({
        title: this.editing ? 'Discard these changes?' : 'Delete this draft?',
        message: this.editing ? `${this.editing.number} stays as it was.` : 'The draft is removed. Stock is not affected.', class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Back', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Delete draft', color: 'negative' }
      }).onOk(async () => {
        try {
          await api.delete(`/invoices/${this.invoice.id}`)
          this.$q.notify({ type: 'positive', message: this.editing ? 'Changes discarded' : 'Draft deleted' })
          if (this.editing) this.$router.replace({ name: 'invoice-detail', params: { id: this.editing.id } })
          else this.$router.replace({ name: 'invoices' })
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>

<style scoped>
.si-scan-input :deep(.q-field__control) { height: 62px; }
.si-scan-card { background: linear-gradient(180deg, #fff, #f8fafc); }
.si-flash { animation: si-flash .9s ease-out; }
@keyframes si-flash { from { background: rgba(99, 102, 241, .14); } to { background: transparent; } }
</style>
