<template>
  <div class="si-card tw-overflow-hidden">
    <!-- Toolbar: search, filters, actions -->
    <div class="tw-flex tw-flex-wrap tw-items-center tw-gap-3 tw-px-4 tw-py-3 tw-border-b tw-border-slate-200/70">
      <q-input
        v-model="search"
        class="si-field tw-w-full sm:tw-w-72"
        outlined
        dense
        clearable
        :placeholder="searchPlaceholder"
        :debounce="350"
        @update:model-value="onSearch"
      >
        <template #prepend><q-icon name="search" size="20px" class="tw-text-slate-400" /></template>
      </q-input>

      <template v-for="f in filters" :key="f.name">
        <RemoteSelect
          v-if="f.type === 'remote'"
          v-model="filterValues[f.name]"
          class="tw-min-w-[200px]"
          :endpoint="f.endpoint"
          :option-label="f.optionLabel || 'name'"
          :params="f.params || {}"
          :label="f.label"
          clearable
          hide-bottom-space
          @update:model-value="onFilter"
        />
        <q-input
          v-else-if="f.type === 'date'"
          v-model="filterValues[f.name]"
          class="si-field tw-w-[160px]"
          outlined
          dense
          clearable
          type="date"
          :label="f.label"
          stack-label
          @update:model-value="onFilter"
        />
        <q-select
          v-else
          v-model="filterValues[f.name]"
          class="si-field tw-min-w-[150px]"
          outlined
          dense
          clearable
          emit-value
          map-options
          :options="f.options"
          :label="f.label"
          @update:model-value="onFilter"
        />
      </template>

      <q-btn
        v-if="activeFilterCount"
        flat
        dense
        no-caps
        class="si-btn tw-text-slate-600"
        icon="filter_alt_off"
        label="Clear"
        @click="clearFilters"
      />

      <q-space />

      <div class="tw-text-sm si-muted tw-hidden md:tw-block">
        {{ totalLabel }}
      </div>
      <q-btn flat round dense icon="refresh" class="tw-text-slate-500" :loading="loading" @click="refresh">
        <q-tooltip>Refresh</q-tooltip>
      </q-btn>
      <q-btn v-if="exportable" flat dense no-caps class="si-btn tw-text-slate-600" icon="download" label="Excel"
             :loading="exporting" :disable="!pagination.rowsNumber" @click="exportXlsx">
        <q-tooltip>Download these {{ totalLabel }} as an Excel file (current search and filters)</q-tooltip>
      </q-btn>
      <slot name="toolbar-actions" />
    </div>

    <q-table
      v-model:pagination="pagination"
      class="si-table"
      flat
      :rows="rows"
      :columns="columns"
      :row-key="rowKey"
      :loading="loading"
      :rows-per-page-options="rowsPerPageOptions"
      :selection="selection"
      :selected="selected"
      binary-state-sort
      @update:selected="v => $emit('update:selected', v)"
      @request="onRequest"
    >
      <template v-for="name in passthroughSlots" #[name]="scope" :key="name">
        <slot :name="name" v-bind="scope || {}" />
      </template>

      <template #loading>
        <q-inner-loading showing color="primary" />
      </template>

      <template #no-data>
        <div class="tw-w-full tw-py-14 tw-flex tw-flex-col tw-items-center tw-text-center">
          <div class="tw-h-14 tw-w-14 tw-rounded-2xl tw-bg-slate-100 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
            <q-icon :name="error ? 'cloud_off' : emptyIcon" size="28px" class="tw-text-slate-400" />
          </div>
          <div class="tw-mt-4 tw-font-semibold tw-text-slate-800">
            {{ error ? 'Could not load data' : (hasQuery ? 'No matches' : emptyTitle) }}
          </div>
          <div class="tw-mt-1 tw-text-sm si-muted tw-max-w-sm">
            {{ error ? error : (hasQuery ? 'Try a different search or clear the filters.' : emptyText) }}
          </div>
          <q-btn v-if="error" class="si-btn tw-mt-4" outline color="primary" no-caps label="Try again" @click="refresh" />
        </div>
      </template>
    </q-table>
  </div>
</template>

<script>
/**
 * Server-side data table. Every list screen uses this.
 *
 * Sends  ?page&page_size&sort&order&q&<filters>  to `endpoint`
 * Reads  { items, page, page_size, total }
 * Column `name` must match the API's sortable keys for sortable columns.
 * The current page/sort/search/filters are mirrored into the URL query so a
 * filtered view survives refresh and can be bookmarked.
 *
 * Slots: toolbar-actions, and any QTable slot (body-cell-<name>, header, ...).
 * Optional row selection: selection="multiple" v-model:selected="rows".
 * Excel export (button in the toolbar): every visible column except `actions`; a column may set
 * exportValue(row) (e.g. a status label) or export: false. Uses the current search, filters and sort.
 * Exposes refresh() via a template ref.
 */
import { api, notifyError } from '@/boot/axios'
import RemoteSelect from '@/components/RemoteSelect.vue'
import { downloadXlsx, excelValue } from '@/utils/xlsx'

const EXPORT_PAGE = 1000
const EXPORT_LIMIT = 50000

const OWN_SLOTS = ['toolbar-actions']

export default {
  name: 'ServerTable',
  components: { RemoteSelect },

  props: {
    endpoint: { type: String, required: true },
    columns: { type: Array, required: true },
    rowKey: { type: String, default: 'id' },
    // [{ name, label, options: [{label, value}] }]  select (static options)
    // [{ name, label, type: 'date' }]               date (YYYY-MM-DD)
    // [{ name, label, type: 'remote', endpoint, optionLabel?, params? }]  server-searched record
    filters: { type: Array, default: () => [] },
    baseParams: { type: Object, default: () => ({}) }, // always sent (not shown, not in URL)
    searchPlaceholder: { type: String, default: 'Search…' },
    defaultSort: { type: String, default: null },
    defaultDescending: { type: Boolean, default: false },
    defaultPageSize: { type: Number, default: 20 },
    rowsPerPageOptions: { type: Array, default: () => [10, 20, 50, 100] },
    syncUrl: { type: Boolean, default: true },
    emptyIcon: { type: String, default: 'inbox' },
    emptyTitle: { type: String, default: 'Nothing here yet' },
    emptyText: { type: String, default: '' },
    // Row selection: 'none' | 'single' | 'multiple'; use v-model:selected (rows are kept across pages)
    selection: { type: String, default: 'none' },
    selected: { type: Array, default: () => [] },
    exportable: { type: Boolean, default: true },
    exportName: { type: String, default: '' }
  },

  emits: ['loaded', 'update:selected'],

  data () {
    return {
      rows: [],
      loading: false,
      error: null,
      search: '',
      filterValues: {},
      pagination: {
        page: 1,
        rowsPerPage: this.defaultPageSize,
        sortBy: this.defaultSort,
        descending: this.defaultDescending,
        rowsNumber: 0
      },
      requestSeq: 0,
      controller: null,
      exporting: false
    }
  },

  computed: {
    passthroughSlots () {
      return Object.keys(this.$slots).filter(name => !OWN_SLOTS.includes(name))
    },
    activeFilterCount () {
      return Object.values(this.filterValues).filter(v => v !== null && v !== undefined && v !== '').length
    },
    hasQuery () {
      return !!this.search || this.activeFilterCount > 0
    },
    totalLabel () {
      const n = this.pagination.rowsNumber
      return `${n.toLocaleString('en-IN')} ${n === 1 ? 'record' : 'records'}`
    }
  },

  created () {
    this.filters.forEach(f => { this.filterValues[f.name] = null })
    if (this.syncUrl) this.readQuery()
  },

  mounted () {
    this.fetch()
  },

  beforeUnmount () {
    if (this.controller) this.controller.abort()
  },

  methods: {
    readQuery () {
      const q = this.$route.query
      if (q.q) this.search = String(q.q)
      if (q.page) this.pagination.page = Math.max(1, parseInt(q.page, 10) || 1)
      if (q.page_size) this.pagination.rowsPerPage = parseInt(q.page_size, 10) || this.defaultPageSize
      // A sort from the URL is used only if this table can sort by it (another table on the same
      // page, e.g. a different tab, may have left its own sort in the query).
      if (q.sort && this.columns.some(c => c.sortable && c.name === String(q.sort))) {
        this.pagination.sortBy = String(q.sort)
        if (q.order) this.pagination.descending = q.order === 'desc'
      }
      this.filters.forEach(f => {
        if (q[f.name] === undefined) return
        if (f.type === 'remote') {
          this.filterValues[f.name] = /^\d+$/.test(String(q[f.name])) ? Number(q[f.name]) : null
        } else if (f.type === 'date') {
          this.filterValues[f.name] = /^\d{4}-\d{2}-\d{2}$/.test(String(q[f.name])) ? String(q[f.name]) : null
        } else {
          const match = f.options.find(o => String(o.value) === String(q[f.name]))
          this.filterValues[f.name] = match ? match.value : null
        }
      })
    },

    writeQuery (params) {
      const query = { ...this.$route.query }
      const keys = ['q', 'page', 'page_size', 'sort', 'order', ...this.filters.map(f => f.name)]
      keys.forEach(k => { delete query[k] })
      Object.entries(params).forEach(([k, v]) => {
        const isDefault = (k === 'page' && v === 1) || (k === 'page_size' && v === this.defaultPageSize)
        if (v !== null && v !== undefined && v !== '' && !isDefault) query[k] = String(v)
      })
      this.$router.replace({ query }).catch(() => {})
    },

    buildParams () {
      const p = this.pagination
      const params = { page: p.page, page_size: p.rowsPerPage }
      if (p.sortBy) {
        params.sort = p.sortBy
        params.order = p.descending ? 'desc' : 'asc'
      }
      if (this.search) params.q = this.search.trim()
      Object.entries(this.filterValues).forEach(([k, v]) => {
        if (v !== null && v !== undefined && v !== '') params[k] = v
      })
      return params
    },

    async fetch () {
      const params = this.buildParams()
      if (this.syncUrl) this.writeQuery(params)

      // Cancel the previous request so a slow old response can't overwrite a newer one.
      if (this.controller) this.controller.abort()
      this.controller = new AbortController()
      const seq = ++this.requestSeq

      this.loading = true
      this.error = null
      try {
        const { data } = await api.get(this.endpoint, {
          params: { ...this.baseParams, ...params }, signal: this.controller.signal
        })
        if (seq !== this.requestSeq) return
        this.rows = data.items
        this.pagination.rowsNumber = data.total
        this.pagination.page = data.page
        this.pagination.rowsPerPage = data.page_size
        // A deleted row can leave us past the last page.
        const lastPage = Math.max(1, Math.ceil(data.total / data.page_size))
        if (data.page > lastPage) {
          this.pagination.page = lastPage
          return this.fetch()
        }
        this.$emit('loaded', data)
      } catch (err) {
        if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') return
        if (seq !== this.requestSeq) return
        this.rows = []
        this.pagination.rowsNumber = 0
        this.error = err.message
        if (err.status !== 401) notifyError(err)
      } finally {
        if (seq === this.requestSeq) this.loading = false
      }
    },

    onRequest ({ pagination }) {
      this.pagination = { ...this.pagination, ...pagination }
      this.fetch()
    },

    onSearch () {
      this.pagination.page = 1
      this.fetch()
    },

    onFilter () {
      this.pagination.page = 1
      this.fetch()
    },

    clearFilters () {
      Object.keys(this.filterValues).forEach(k => { this.filterValues[k] = null })
      this.search = ''
      this.onFilter()
    },

    async exportXlsx () {
      const total = this.pagination.rowsNumber
      if (total > EXPORT_LIMIT) {
        this.$q.notify({ type: 'warning', message: `Too many rows (${total.toLocaleString('en-IN')}). Narrow the filters to ${EXPORT_LIMIT.toLocaleString('en-IN')} or fewer.` })
        return
      }
      const cols = this.columns.filter(c => c.name !== 'actions' && c.label && c.export !== false)
      const params = { ...this.baseParams, ...this.buildParams(), export: 'true', page_size: EXPORT_PAGE }
      this.exporting = true
      try {
        const rows = []
        for (let page = 1; ; page++) {
          const { data } = await api.get(this.endpoint, { params: { ...params, page } })
          rows.push(...data.items)
          if (!data.items.length || rows.length >= data.total) break
        }
        const values = rows.map(r => cols.map(c => {
          if (c.exportValue) return excelValue(c.exportValue(r))
          const raw = typeof c.field === 'function' ? c.field(r) : r[c.field]
          if (raw === null || raw === undefined) return ''
          if (Array.isArray(raw)) return raw.map(x => (x && typeof x === 'object' ? x.name || x.label || '' : x)).join(', ')
          if (typeof raw === 'object') return ''
          if (typeof raw === 'boolean') return c.name === 'is_active' ? (raw ? 'Active' : 'Inactive') : (raw ? 'Yes' : 'No')
          // Plain codes in a status column (e.g. partially_sold) become "Partially sold".
          if (c.name === 'status' && !c.format && /^[a-z_]+$/.test(raw)) return (raw.charAt(0).toUpperCase() + raw.slice(1)).replace(/_/g, ' ')
          const v = excelValue(raw)
          if (typeof v !== 'string') return v
          return c.format ? c.format(raw, r) : raw
        }))
        const title = this.exportName || this.$route.meta.title || 'Export'
        const stamp = new Date().toISOString().slice(0, 10)
        downloadXlsx(`${title} ${stamp}.xlsx`, title, cols.map(c => c.label), values)
        this.$q.notify({ type: 'positive', message: `${rows.length.toLocaleString('en-IN')} rows exported to Excel` })
      } catch (err) {
        notifyError(err)
      } finally {
        this.exporting = false
      }
    },

    /** Reload the current page (e.g. after create/edit). */
    refresh () {
      return this.fetch()
    }
  }
}
</script>
