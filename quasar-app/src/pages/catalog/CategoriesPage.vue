<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1100px] tw-mx-auto">
    <PageHeader subtitle="Group products (silk, cotton, georgette…) for search and reports.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="add" label="Add category"
               class="si-btn si-btn-primary" @click="open(null)" />
      </template>
    </PageHeader>

    <ServerTable ref="table" endpoint="/product-categories" :columns="columns" :filters="filters"
                 default-sort="name" search-placeholder="Search categories" empty-icon="category"
                 empty-title="No categories yet" empty-text="Add a category, then assign products to it.">
      <template #body-cell-name="props">
        <q-td :props="props">
          <div class="tw-font-medium tw-text-slate-900">{{ props.row.name }}</div>
          <div class="tw-text-xs si-muted">{{ props.row.description }}</div>
        </q-td>
      </template>
      <template #body-cell-product_count="props">
        <q-td :props="props">
          <router-link :to="{ name: 'products', query: { category_id: props.row.id } }" class="tw-text-brand-600 tw-no-underline tw-font-medium">
            {{ props.row.product_count }}
          </router-link>
        </q-td>
      </template>
      <template #body-cell-is_active="props">
        <q-td :props="props"><StatusBadge :label="props.row.is_active ? 'Active' : 'Inactive'" :tone="props.row.is_active ? 'success' : 'neutral'" /></q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <template v-if="canManage">
            <q-btn flat round dense icon="edit" class="tw-text-slate-500" @click="open(props.row)"><q-tooltip>Edit</q-tooltip></q-btn>
            <q-btn flat round dense icon="delete_outline" class="tw-text-slate-500" :disable="props.row.product_count > 0" @click="remove(props.row)">
              <q-tooltip>{{ props.row.product_count ? 'Has products: deactivate instead' : 'Delete' }}</q-tooltip>
            </q-btn>
          </template>
        </q-td>
      </template>
    </ServerTable>

    <FormDialog v-model="dialog" :title="editing ? 'Edit category' : 'Add category'" icon="category"
                :saving="saving" @open="reset" @submit="save">
      <div class="tw-grid tw-gap-3">
        <q-input v-model="form.name" class="si-field" outlined dense label="Name *" autofocus
                 :error="!!errors.name" :error-message="errors.name" />
        <q-input v-model="form.description" class="si-field" outlined dense label="Description"
                 :error="!!errors.description" :error-message="errors.description" />
        <q-toggle v-model="form.is_active" label="Active" />
      </div>
    </FormDialog>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { applyApiError, blankToNull } from '@/utils/forms'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import FormDialog from '@/components/FormDialog.vue'

export default {
  name: 'CategoriesPage',
  components: { PageHeader, ServerTable, StatusBadge, FormDialog },
  data () {
    return {
      dialog: false,
      editing: null,
      saving: false,
      form: {},
      errors: {},
      columns: [
        { name: 'name', label: 'Category', field: 'name', align: 'left', sortable: true },
        { name: 'product_count', label: 'Products', field: 'product_count', align: 'left', sortable: true },
        { name: 'is_active', label: 'Status', field: 'is_active', align: 'left', sortable: true },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ],
      filters: [{ name: 'is_active', label: 'Status', options: [{ label: 'Active', value: 'true' }, { label: 'Inactive', value: 'false' }] }]
    }
  },
  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('products.manage') }
  },
  methods: {
    open (row) { this.editing = row; this.dialog = true },
    reset () {
      this.errors = {}
      this.form = this.editing
        ? { name: this.editing.name, description: this.editing.description || '', is_active: this.editing.is_active }
        : { name: '', description: '', is_active: true }
    },
    async save () {
      this.saving = true
      this.errors = {}
      try {
        const body = blankToNull(this.form)
        if (this.editing) await api.patch(`/product-categories/${this.editing.id}`, body)
        else await api.post('/product-categories', body)
        this.$q.notify({ type: 'positive', message: this.editing ? 'Category updated' : 'Category added' })
        this.dialog = false
        this.$refs.table.refresh()
      } catch (err) {
        applyApiError(this, err, notifyError)
      } finally {
        this.saving = false
      }
    },
    remove (row) {
      this.$q.dialog({
        title: `Delete ${row.name}?`, message: 'This cannot be undone.', class: 'si-dialog',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: 'Delete', color: 'negative' }
      }).onOk(async () => {
        try {
          await api.delete(`/product-categories/${row.id}`)
          this.$q.notify({ type: 'positive', message: 'Category deleted' })
          this.$refs.table.refresh()
        } catch (err) { notifyError(err) }
      })
    }
  }
}
</script>
