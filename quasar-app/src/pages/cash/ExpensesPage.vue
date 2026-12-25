<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Shop running costs (rent, wages, transport…) and money received that is not a sale. Cash entries show in the cash book.">
      <template #actions>
        <q-btn v-if="canManage" flat no-caps class="si-btn" icon="category" label="Categories" @click="categoriesOpen = true" />
        <q-btn v-if="canManage" outline no-caps color="primary" icon="savings" label="Other income" class="si-btn" @click="openNew('income')" />
        <q-btn v-if="canManage" unelevated no-caps color="primary" icon="add" label="Expense" class="si-btn si-btn-primary" @click="openNew('expense')" />
      </template>
    </PageHeader>

    <div class="tw-grid tw-gap-5 sm:tw-grid-cols-3 tw-mb-6">
      <StatCard label="Expenses this month" :value="formatINR(totals.expense)" :loading="totalsLoading" icon="receipt"
                color="#f04438" shade="#b42318" :hint="period" />
      <StatCard label="Other income this month" :value="formatINR(totals.income)" :loading="totalsLoading" icon="savings"
                color="#12b76a" shade="#027a48" :hint="period" />
      <StatCard label="Net" :value="formatINR((Number(totals.income || 0) - Number(totals.expense || 0)).toFixed(2))" :loading="totalsLoading"
                icon="balance" hint="Income less expenses (sales not included)" />
    </div>

    <ServerTable ref="table" endpoint="/expenses" :columns="columns" :filters="filters" default-sort="entry_date" default-descending
                 search-placeholder="Search number, paid to, reference, category" export-name="Expenses" empty-icon="receipt"
                 empty-title="No expenses yet" empty-text="Record rent, wages, transport and other shop costs here.">
      <template #body-cell-number="props">
        <q-td :props="props">
          <span class="tw-font-mono tw-font-medium">{{ props.row.number }}</span>
          <div class="tw-text-xs si-muted">{{ props.row.reference_no ? `Ref ${props.row.reference_no}` : '' }}</div>
        </q-td>
      </template>
      <template #body-cell-category="props">
        <q-td :props="props">
          <StatusBadge :label="props.row.kind === 'income' ? 'Income' : 'Expense'" :tone="props.row.kind === 'income' ? 'success' : 'warning'" />
          <span class="tw-ml-2 tw-font-medium tw-text-slate-800">{{ props.row.category.name }}</span>
          <div v-if="props.row.notes" class="tw-text-xs si-muted tw-max-w-[260px] tw-truncate" :title="props.row.notes">{{ props.row.notes }}</div>
        </q-td>
      </template>
      <template #body-cell-amount="props">
        <q-td :props="props">
          <span class="tw-font-semibold tw-tabular-nums"
                :class="props.row.status === 'reversed' ? 'tw-line-through tw-text-slate-400' : (props.row.kind === 'income' ? 'tw-text-emerald-700' : 'tw-text-slate-900')">
            {{ props.row.kind === 'income' ? '+' : '−' }}{{ formatINR(props.row.amount) }}
          </span>
          <div v-if="props.row.status === 'reversed'" class="tw-text-xs tw-text-red-600" :title="props.row.reversal_reason">Reversed</div>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn v-if="props.row.attachment" flat dense round icon="image" class="tw-text-brand-600" :href="attachmentUrl(props.row)" target="_blank">
            <q-tooltip>View {{ props.row.attachment.name }}</q-tooltip>
          </q-btn>
          <q-btn v-if="canManage && props.row.status === 'posted'" flat dense round icon="attach_file" class="tw-text-slate-500" @click="pickFile(props.row)">
            <q-tooltip>{{ props.row.attachment ? 'Replace photo' : 'Attach photo' }}</q-tooltip>
          </q-btn>
          <q-btn v-if="canManage && props.row.status === 'posted'" flat dense round color="negative" icon="undo"
                 :aria-label="`Reverse ${props.row.number}`" @click="reverse(props.row)">
            <q-tooltip>Reverse</q-tooltip>
          </q-btn>
        </q-td>
      </template>
    </ServerTable>

    <input ref="file" type="file" class="tw-hidden" accept=".jpg,.jpeg,.png,.webp,.pdf,image/*,application/pdf" @change="upload">
    <ExpenseDialog v-model="dialogOpen" :kind="newKind" @saved="refresh" />
    <ExpenseCategoriesDialog v-model="categoriesOpen" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useLookupsStore } from '@/stores/lookups'
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ExpenseDialog from './ExpenseDialog.vue'
import ExpenseCategoriesDialog from './ExpenseCategoriesDialog.vue'
import { uploadAttachment } from './cash'

export default {
  name: 'ExpensesPage',
  components: { PageHeader, ServerTable, StatCard, StatusBadge, ExpenseDialog, ExpenseCategoriesDialog },
  data () {
    return {
      dialogOpen: false,
      categoriesOpen: false,
      newKind: 'expense',
      totals: {},
      totalsLoading: false,
      uploadFor: null,
      categories: [],
      columns: [
        { name: 'number', label: 'No.', field: 'number', align: 'left', sortable: true },
        { name: 'entry_date', label: 'Date', field: 'entry_date', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'category', label: 'Category', field: r => r.category.name, align: 'left', sortable: true },
        { name: 'party_name', label: 'Paid to / from', field: 'party_name', align: 'left', format: v => v || '—' },
        { name: 'method', label: 'Method', field: r => r.payment_method.name, align: 'left' },
        { name: 'amount', label: 'Amount', field: 'amount', align: 'right', sortable: true,
          exportValue: r => (r.kind === 'income' ? r.amount : `-${r.amount}`) },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore, useLookupsStore),
    canManage () { return this.authStore.can('expenses.manage') },
    period () { return this.totals.date_from ? `${formatDate(this.totals.date_from)} to ${formatDate(this.totals.date_to)}` : '' },
    filters () {
      return [
        { name: 'kind', label: 'Type', options: [{ label: 'Expenses', value: 'expense' }, { label: 'Other income', value: 'income' }] },
        { name: 'category_id', label: 'Category', options: this.categories.map(c => ({ label: `${c.name}${c.kind === 'income' ? ' (income)' : ''}`, value: c.id })) },
        { name: 'payment_method_id', label: 'Method', options: this.lookupsStore.paymentMethods.map(m => ({ label: m.name, value: m.id })) },
        { name: 'status', label: 'Status', options: [{ label: 'Posted', value: 'posted' }, { label: 'Reversed', value: 'reversed' }] },
        { name: 'date_from', label: 'From', type: 'date' },
        { name: 'date_to', label: 'To', type: 'date' }
      ]
    }
  },
  created () {
    this.lookupsStore.fetchPaymentMethods().catch(notifyError)
    api.get('/expense-categories').then(({ data }) => { this.categories = data.data }).catch(notifyError)
    this.loadTotals()
  },
  methods: {
    formatINR,
    attachmentUrl (row) { return `/api/v1/expenses/${row.id}/attachment` },
    openNew (kind) {
      this.newKind = kind
      this.dialogOpen = true
    },
    async loadTotals () {
      this.totalsLoading = true
      try {
        this.totals = (await api.get('/expenses/totals')).data.data
      } catch (err) { notifyError(err) } finally { this.totalsLoading = false }
    },
    refresh () {
      this.loadTotals()
      this.$refs.table.refresh()
    },
    pickFile (row) {
      this.uploadFor = row
      this.$refs.file.value = ''
      this.$refs.file.click()
    },
    async upload (event) {
      const file = event.target.files[0]
      if (!file || !this.uploadFor) return
      if (file.size > 5 * 1024 * 1024) { this.$q.notify({ type: 'negative', message: 'The file is larger than 5 MB.' }); return }
      try {
        await uploadAttachment(this.uploadFor.id, file)
        this.$q.notify({ type: 'positive', message: `Photo attached to ${this.uploadFor.number}` })
        this.$refs.table.refresh()
      } catch (err) { notifyError(err) }
    },
    reverse (row) {
      const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
      this.$q.dialog({
        title: `Reverse ${row.number}?`,
        message: `${row.category.name} ${formatINR(row.amount)} will be cancelled with an opposite entry dated today. Give a reason:`,
        prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
        class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Reverse', color: 'negative' }
      }).onOk(async reason => {
        try {
          await api.post(`/expenses/${row.id}/reverse`, { reason: reason.trim() }, withIdempotency({}, key))
          this.$q.notify({ type: 'positive', message: `${row.number} reversed` })
          this.refresh()
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
