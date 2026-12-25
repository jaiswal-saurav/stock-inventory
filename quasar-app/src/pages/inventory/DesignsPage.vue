<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="One QR per supplier and design code, reused on every purchase. Billing scans it and takes pieces from the oldest bundle first.">
      <template #actions>
        <q-btn outline no-caps color="primary" class="si-btn" icon="qr_code_scanner" label="Scan" :to="{ name: 'scan' }" />
        <q-btn v-if="canPrint" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="print"
               :label="selected.length ? `Print ${selected.length} design label${selected.length === 1 ? '' : 's'}` : 'Print design labels'"
               :disable="!selected.length" @click="printSelected">
          <q-tooltip v-if="!selected.length">Tick the designs to print first</q-tooltip>
        </q-btn>
      </template>
    </PageHeader>

    <ServerTable ref="table" v-model:selected="selected" endpoint="/designs" :columns="columns" :filters="filters"
                 :selection="canPrint ? 'multiple' : 'none'" default-sort="last_received" default-descending
                 search-placeholder="Search design code or supplier" empty-icon="qr_code_2"
                 empty-title="No designs yet" empty-text="Posting a purchase creates a design QR for each supplier and design code.">
      <template #toolbar-actions>
        <q-btn v-if="selected.length" flat dense no-caps class="si-btn tw-text-slate-600" icon="close"
               :label="`${selected.length} selected`" @click="selected = []" />
      </template>
      <template #body-cell-design_code="props">
        <q-td :props="props">
          <a href="#" class="tw-flex tw-items-center tw-gap-3 tw-no-underline" @click.prevent="show(props.row)">
            <div class="tw-h-9 tw-w-9 tw-rounded-lg tw-bg-brand-600 tw-text-white tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
              <q-icon name="qr_code_2" size="20px" />
            </div>
            <div class="tw-min-w-0">
              <div class="tw-font-semibold tw-text-slate-900">{{ props.row.design_code }}</div>
              <div class="tw-text-xs si-muted tw-truncate">{{ props.row.supplier.name }}</div>
            </div>
          </a>
        </q-td>
      </template>
      <template #body-cell-available_pieces="props">
        <q-td :props="props">
          <span class="tw-font-semibold tw-tabular-nums" :class="props.row.available_pieces ? 'tw-text-slate-900' : 'tw-text-slate-400'">
            {{ props.row.available_pieces }}
          </span>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn flat round dense icon="visibility" class="tw-text-slate-500" @click="show(props.row)"><q-tooltip>Colours and bundles</q-tooltip></q-btn>
          <q-btn flat round dense icon="inventory_2" class="tw-text-slate-500"
                 :to="{ name: 'bundles', query: { design_qr_id: props.row.id } }"><q-tooltip>All bundles of this design</q-tooltip></q-btn>
        </q-td>
      </template>
    </ServerTable>

    <q-dialog v-model="detailOpen">
      <div class="tw-w-[720px] tw-max-w-[95vw]">
        <div v-if="!detail" class="si-card tw-p-10 tw-flex tw-justify-center"><q-spinner size="32px" color="primary" /></div>
        <DesignCard v-else :design="detail">
          <template #actions>
            <q-btn v-if="canPrint" outline no-caps color="primary" class="si-btn" icon="print" label="Print label"
                   :to="{ name: 'print-labels', query: { designs: String(detail.id) } }" />
            <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="detailOpen = false" />
          </template>
        </DesignCard>
      </div>
    </q-dialog>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { formatDate } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import DesignCard from './DesignCard.vue'

export default {
  name: 'DesignsPage',
  components: { PageHeader, ServerTable, DesignCard },
  data () {
    return {
      selected: [],
      detailOpen: false,
      detail: null,
      columns: [
        { name: 'design_code', label: 'Design', field: 'design_code', align: 'left', sortable: true },
        { name: 'supplier', label: 'Supplier', field: r => r.supplier.name, align: 'left', sortable: true, classes: 'tw-hidden', headerClasses: 'tw-hidden' },
        { name: 'colours', label: 'Colours', field: 'colours', align: 'right' },
        { name: 'open_bundles', label: 'Open bundles', field: 'open_bundles', align: 'right' },
        { name: 'available_pieces', label: 'Pieces', field: 'available_pieces', align: 'right', sortable: true },
        { name: 'last_received', label: 'Last received', field: 'last_received', align: 'left', sortable: true, format: v => formatDate(v) },
        { name: 'print_count', label: 'Labels printed', field: 'print_count', align: 'right', sortable: true },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ],
      filters: [
        { name: 'supplier_id', label: 'Supplier', type: 'remote', endpoint: '/suppliers' },
        { name: 'in_stock', label: 'Stock', options: [{ label: 'In stock', value: 'true' }, { label: 'Sold out', value: 'false' }] }
      ]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canPrint () { return this.authStore.can('qr.print') }
  },
  methods: {
    async show (row) {
      this.detail = null
      this.detailOpen = true
      try {
        const { data } = await api.get(`/designs/${row.id}`)
        this.detail = data.data
      } catch (err) {
        notifyError(err)
        this.detailOpen = false
      }
    },
    printSelected () {
      this.$router.push({ name: 'print-labels', query: { designs: this.selected.map(d => d.id).join(',') } })
    }
  }
}
</script>
