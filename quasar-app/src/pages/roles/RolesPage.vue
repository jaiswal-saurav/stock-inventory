<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Roles bundle permissions. Every API call is checked against them on the server.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="add" label="New role"
               class="si-btn si-btn-primary" @click="openCreate" />
      </template>
    </PageHeader>

    <ServerTable
      ref="table"
      endpoint="/roles"
      :columns="columns"
      :filters="filters"
      default-sort="name"
      search-placeholder="Search roles"
      empty-icon="admin_panel_settings"
      empty-title="No roles"
    >
      <template #body-cell-name="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-3">
            <div class="tw-h-9 tw-w-9 tw-shrink-0 tw-rounded-xl tw-flex tw-items-center tw-justify-center tw-shadow-bevel tw-text-white"
                 :style="{ background: props.row.is_owner ? 'linear-gradient(145deg,#7c3aed,#5b21b6)' : 'linear-gradient(145deg,#608bfa,#2547ea)' }">
              <q-icon :name="props.row.is_owner ? 'workspace_premium' : 'badge'" size="20px" />
            </div>
            <div class="tw-min-w-0 tw-max-w-[440px]">
              <div class="tw-font-medium tw-text-slate-900">{{ props.row.name }}</div>
              <div class="tw-text-xs si-muted tw-truncate">{{ props.row.description || '—' }}</div>
            </div>
          </div>
        </q-td>
      </template>

      <template #body-cell-type="props">
        <q-td :props="props">
          <StatusBadge :label="props.row.is_system ? 'Built-in' : 'Custom'" :tone="props.row.is_system ? 'info' : 'neutral'" />
        </q-td>
      </template>

      <template #body-cell-permission_count="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-2 tw-min-w-[140px]">
            <q-linear-progress :value="props.row.permission_count / totalPermissions" rounded size="6px"
                               color="primary" track-color="grey-3" class="tw-w-20" />
            <span class="tw-text-sm tw-text-slate-600">{{ props.row.permission_count }} / {{ totalPermissions }}</span>
          </div>
        </q-td>
      </template>

      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn flat round dense :icon="canManage ? 'edit' : 'visibility'" class="tw-text-slate-500" @click="openEdit(props.row)">
            <q-tooltip>{{ canManage ? 'Edit' : 'View' }}</q-tooltip>
          </q-btn>
          <q-btn v-if="canManage && !props.row.is_system" flat round dense icon="delete_outline" class="tw-text-slate-500"
                 @click="remove(props.row)">
            <q-tooltip>Delete</q-tooltip>
          </q-btn>
        </q-td>
      </template>
    </ServerTable>

    <RoleFormDialog v-model="formOpen" :role-id="editingId" :catalogue="catalogue" :read-only="!canManage" @saved="onSaved" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import RoleFormDialog from './RoleFormDialog.vue'

export default {
  name: 'RolesPage',
  components: { PageHeader, ServerTable, StatusBadge, RoleFormDialog },

  data () {
    return {
      catalogue: [],
      formOpen: false,
      editingId: null,
      filters: [
        { name: 'is_system', label: 'Type', options: [{ label: 'Built-in', value: 'true' }, { label: 'Custom', value: 'false' }] }
      ],
      columns: [
        { name: 'name', label: 'Role', field: 'name', align: 'left', sortable: true },
        { name: 'type', label: 'Type', field: 'is_system', align: 'left' },
        { name: 'user_count', label: 'Users', field: 'user_count', align: 'left', sortable: true },
        { name: 'permission_count', label: 'Permissions', field: 'permission_count', align: 'left' },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('roles.manage') },
    totalPermissions () {
      return this.catalogue.reduce((n, g) => n + g.permissions.length, 0) || 1
    }
  },

  created () {
    this.loadCatalogue()
  },

  methods: {
    async loadCatalogue () {
      try {
        const { data } = await api.get('/permissions')
        this.catalogue = data.data
      } catch (err) {
        notifyError(err)
      }
    },
    openCreate () {
      this.editingId = null
      this.formOpen = true
    },
    openEdit (role) {
      this.editingId = role.id
      this.formOpen = true
    },
    onSaved () {
      this.$refs.table.refresh()
    },
    remove (role) {
      this.$q.dialog({
        title: `Delete "${role.name}"?`,
        message: role.user_count ? 'This role is assigned to users. Remove it from them first.' : 'This can\'t be undone.',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: role.user_count ? false : { unelevated: true, noCaps: true, label: 'Delete', color: 'negative' },
        class: 'si-dialog'
      }).onOk(async () => {
        try {
          await api.delete(`/roles/${role.id}`)
          this.$q.notify({ type: 'positive', message: 'Role deleted' })
          this.$refs.table.refresh()
        } catch (err) {
          notifyError(err)
        }
      })
    }
  }
}
</script>
