<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader :title="greeting" :subtitle="subtitle" />

    <!-- KPI tiles -->
    <div v-if="tiles.length" class="tw-grid tw-gap-5 sm:tw-grid-cols-2 xl:tw-grid-cols-4">
      <StatCard v-for="t in tiles" :key="t.label" v-bind="t" :loading="loading" />
    </div>

    <div class="tw-grid tw-gap-5 lg:tw-grid-cols-3 tw-mt-6">
      <!-- Rollout -->
      <div class="si-card tw-p-6 lg:tw-col-span-2">
        <div class="tw-flex tw-items-center tw-justify-between">
          <div>
            <div class="si-section-title">Rollout plan</div>
            <div class="tw-text-sm si-muted tw-mt-0.5">Modules switch on here as each phase is delivered.</div>
          </div>
          <StatusBadge label="Phase 6 live" tone="success" />
        </div>
        <div class="tw-mt-5 tw-grid sm:tw-grid-cols-2 tw-gap-3">
          <div v-for="m in live" :key="m.phase"
               class="tw-flex tw-items-center tw-gap-3 tw-p-3 tw-rounded-xl tw-bg-emerald-50/60 tw-ring-1 tw-ring-emerald-600/10">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-emerald-500 tw-text-white tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
              <q-icon name="check" size="20px" />
            </div>
            <div class="tw-min-w-0">
              <div class="tw-text-sm tw-font-medium tw-text-slate-800">{{ m.label }}</div>
              <div class="tw-text-xs tw-text-emerald-700">Phase {{ m.phase }} · Live</div>
            </div>
          </div>
          <div v-for="m in upcoming" :key="m.phase"
               class="tw-flex tw-items-center tw-gap-3 tw-p-3 tw-rounded-xl tw-bg-slate-50 tw-ring-1 tw-ring-slate-200/80">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-white tw-text-slate-500 tw-flex tw-items-center tw-justify-center tw-shadow-card">
              <q-icon :name="m.icon" size="20px" />
            </div>
            <div class="tw-min-w-0">
              <div class="tw-text-sm tw-font-medium tw-text-slate-700">{{ m.label }}</div>
              <div class="tw-text-xs si-muted">Phase {{ m.phase }} · Planned</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Quick actions -->
      <div class="si-card tw-p-6">
        <div class="si-section-title">Quick actions</div>
        <div class="tw-mt-4 tw-flex tw-flex-col tw-gap-2">
          <router-link v-for="a in quickActions" :key="a.label" :to="a.to"
                       class="si-card-hover tw-flex tw-items-center tw-gap-3 tw-p-3 tw-rounded-xl tw-ring-1 tw-ring-slate-200/80 tw-no-underline tw-text-slate-800 tw-bg-white">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center">
              <q-icon :name="a.icon" size="20px" />
            </div>
            <div class="tw-flex-1 tw-text-sm tw-font-medium">{{ a.label }}</div>
            <q-icon name="arrow_forward" size="18px" class="tw-text-slate-400" />
          </router-link>
          <div v-if="!quickActions.length" class="tw-text-sm si-muted">No actions available for your role yet.</div>
        </div>
      </div>
    </div>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { UPCOMING_MODULES } from '@/config/navigation'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'

export default {
  name: 'DashboardPage',
  components: { PageHeader, StatCard, StatusBadge },

  data () {
    return {
      loading: false,
      summary: {},
      upcoming: UPCOMING_MODULES,
      live: [
        { phase: 1, label: 'Users, roles & settings' },
        { phase: 2, label: 'Products, suppliers & purchases' },
        { phase: 3, label: 'Bundles, QR labels & scanning' },
        { phase: 4, label: 'Inventory, adjustments & stock counts' },
        { phase: 5, label: 'Billing, orders & delivery' },
        { phase: 6, label: 'Payments, ledger, returns & cash' }
      ]
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    greeting () {
      const hour = Number(new Intl.DateTimeFormat('en-IN', { hour: 'numeric', hour12: false, timeZone: 'Asia/Kolkata' }).format(new Date()))
      const part = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
      const first = this.authStore.user?.first_name
      return first ? `${part}, ${first}` : part
    },
    subtitle () {
      return this.authStore.business ? `Here's what's happening at ${this.authStore.business.name}.` : ''
    },
    tiles () {
      const s = this.summary
      const can = (...c) => this.authStore.can(...c)
      const num = v => (v === undefined ? '—' : Number(v).toLocaleString('en-IN'))
      return [
        can('invoices.view') && { label: 'Sales today', value: s.sales === undefined ? '—' : formatINR(s.sales.today_total), icon: 'point_of_sale',
          color: '#12b76a', shade: '#027a48',
          hint: `${num(s.sales?.today_bills)} bills` + (s.orders?.to_dispatch ? ` · ${num(s.orders.to_dispatch)} to dispatch` : ''),
          to: { name: 'invoices' } },
        can('ledger.view') && { label: 'To collect', value: s.receivables === undefined ? '—' : formatINR(s.receivables.total),
          icon: 'account_balance_wallet', color: '#f79009', shade: '#b54708',
          hint: Number(s.receivables?.overdue) ? `${formatINR(s.receivables.overdue)} overdue · ${num(s.receivables.overdue_customers)} customers` : 'Nothing overdue',
          to: { name: 'receivables' } },
        can('payments.view') && { label: 'Collected today', value: s.collections === undefined ? '—' : formatINR(s.collections.today),
          icon: 'payments', color: '#0ea5e9', shade: '#0369a1',
          hint: s.collections ? `Cash ${formatINR(s.collections.cash)} · online ${formatINR(s.collections.online)}` : '',
          to: { name: 'receipts' } },
        can('cashbook.view') && { label: 'Cash in hand', value: s.cash === undefined ? '—' : formatINR(s.cash.in_hand),
          icon: 'point_of_sale', color: '#7c3aed', shade: '#5b21b6',
          hint: s.cash?.unclosed_day ? `${formatDate(s.cash.unclosed_day)} not closed` : 'All days closed',
          to: s.cash?.unclosed_day ? { name: 'cash-book', query: { date: s.cash.unclosed_day } } : { name: 'cash-book' } },
        can('products.view', 'bundles.view') && { label: 'Pieces in stock', value: num(s.stock?.pieces), icon: 'inventory_2',
          hint: `${num(s.stock?.bundles)} bundles` + (s.stock?.unlabelled ? ` · ${num(s.stock.unlabelled)} need labels` : '') +
            (s.stock?.low_stock ? ` · ${num(s.stock.low_stock)} low` : ''),
          to: can('bundles.view') ? { name: 'bundles', query: { status: 'available' } } : null },
        can('products.view') && { label: 'Active products', value: num(s.stock?.products), icon: 'checkroom',
          color: '#7c3aed', shade: '#5b21b6', hint: 'Designs you buy and sell', to: { name: 'products' } },
        can('inventory.view') && { label: 'Stock adjustments', value: num(s.inventory?.pending_adjustments), icon: 'fact_check',
          color: '#0ea5e9', shade: '#0369a1',
          hint: `waiting for approval · ${num(s.inventory?.set_aside)} pcs set aside · ${num(s.inventory?.reserved)} reserved`,
          to: { name: 'stock-adjustments', query: { status: 'pending' } } },
        can('purchases.view') && { label: 'Draft purchases', value: num(s.purchases?.drafts), icon: 'pending_actions',
          color: '#f79009', shade: '#b54708', hint: `${num(s.purchases?.posted)} posted`, to: { name: 'purchases', query: { status: 'draft' } } },
        can('supplier_ledger.view') && { label: 'Owed to suppliers', value: s.payable === undefined ? '—' : formatINR(s.payable),
          icon: 'account_balance', color: '#e11d48', shade: '#9f1239', hint: 'Total payable', to: { name: 'suppliers', query: { has_balance: 'true', sort: 'balance', order: 'desc' } } },
        !can('supplier_ledger.view') && can('users.view') && { label: 'Active team members', value: num(s.users?.active), icon: 'group',
          color: '#12b76a', shade: '#027a48', hint: 'Can sign in', to: { name: 'users' } }
      ].filter(Boolean)
    },
    quickActions () {
      const s = this.summary
      const can = (...c) => this.authStore.can(...c)
      return [
        can('invoices.create') && { label: 'New bill', icon: 'point_of_sale', to: { name: 'bill-new' } },
        can('orders.view') && s.orders?.to_dispatch > 0 && {
          label: `${s.orders.to_dispatch} order${s.orders.to_dispatch === 1 ? '' : 's'} to dispatch`, icon: 'local_shipping',
          to: { name: 'orders', query: { delivery_status: 'in_shop,ready_for_dispatch', order_status: 'confirmed,processing' } } },
        can('orders.view') && s.orders?.in_transit > 0 && {
          label: `${s.orders.in_transit} on the way`, icon: 'route',
          to: { name: 'orders', query: { delivery_status: 'dispatched,on_the_way,reached_destination' } } },
        can('invoices.create') && s.sales?.drafts > 0 && {
          label: `${s.sales.drafts} draft bill${s.sales.drafts === 1 ? '' : 's'}`, icon: 'edit_note',
          to: { name: 'invoices', query: { order_status: 'draft' } } },
        can('payments.create') && { label: 'Receive a payment', icon: 'payments', to: { name: 'receipts' } },
        can('returns.inspect') && s.returns?.to_inspect > 0 && {
          label: `${s.returns.to_inspect} return${s.returns.to_inspect === 1 ? '' : 's'} to inspect`, icon: 'fact_check',
          to: { name: 'goods-returns', query: { pending_inspection: 'true' } } },
        can('returns.approve') && s.returns?.to_approve > 0 && {
          label: `Approve ${s.returns.to_approve} return${s.returns.to_approve === 1 ? '' : 's'}`, icon: 'assignment_return',
          to: { name: 'goods-returns', query: { pending_inspection: 'false' } } },
        can('ledger.view') && Number(s.receivables?.overdue) > 0 && {
          label: `${s.receivables.overdue_customers} customer${s.receivables.overdue_customers === 1 ? '' : 's'} overdue`, icon: 'schedule',
          to: { name: 'receivables', query: { status: 'overdue' } } },
        can('cashbook.manage') && s.cash?.unclosed_day && { label: 'Close the cash book', icon: 'lock', to: { name: 'cash-book', query: { date: s.cash.unclosed_day } } },
        can('expenses.manage') && { label: 'Record an expense', icon: 'receipt', to: { name: 'expenses' } },
        can('bundles.view') && { label: 'Scan a bundle', icon: 'qr_code_scanner', to: { name: 'scan' } },
        can('inventory.approve') && s.inventory?.pending_adjustments > 0 && {
          label: `Approve ${s.inventory.pending_adjustments} stock adjustment${s.inventory.pending_adjustments === 1 ? '' : 's'}`,
          icon: 'task_alt', to: { name: 'stock-adjustments', query: { status: 'pending' } } },
        can('products.view') && s.stock?.low_stock > 0 && {
          label: `${s.stock.low_stock} design${s.stock.low_stock === 1 ? ' is' : 's are'} running low`,
          icon: 'notifications_active', to: { name: 'products', query: { stock: 'low' } } },
        can('inventory.view') && { label: 'Stock summary', icon: 'stacked_bar_chart', to: { name: 'stock' } },
        can('inventory.adjust') && { label: 'Start a stock count', icon: 'fact_check', to: { name: 'stock-counts' } },
        can('qr.print') && { label: 'Print new QR labels', icon: 'print', to: { name: 'bundles', query: { printed: 'false', status: 'available' } } },
        can('purchases.manage') && { label: 'Enter a supplier bill', icon: 'local_shipping', to: { name: 'purchase-new' } },
        can('supplier_payments.create') && { label: 'Record a supplier payment', icon: 'payments', to: { name: 'supplier-payments' } },
        can('products.manage') && { label: 'Manage products', icon: 'checkroom', to: { name: 'products' } },
        can('users.manage') && { label: 'Add a team member', icon: 'person_add', to: { name: 'users', query: { new: '1' } } },
        can('roles.view') && { label: 'Review roles & permissions', icon: 'admin_panel_settings', to: { name: 'roles' } },
        can('business.settings.view') && { label: 'Business profile & numbering', icon: 'storefront', to: { name: 'business-settings' } }
      ].filter(Boolean)
    }
  },

  mounted () {
    this.loadStats()
  },

  methods: {
    async loadStats () {
      this.loading = true
      try {
        const { data } = await api.get('/dashboard/summary')
        this.summary = data.data
      } catch (err) {
        notifyError(err)
      } finally {
        this.loading = false
      }
    }
  }
}
</script>
