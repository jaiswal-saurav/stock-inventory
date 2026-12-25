<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Who can sign in, and what each person is allowed to do.">
      <template #actions>
        <q-btn v-if="canManage" color="primary" unelevated no-caps icon="person_add" label="Add user"
               class="si-btn si-btn-primary" @click="openCreate" />
      </template>
    </PageHeader>

    <ServerTable
      v-if="rolesLoaded"
      ref="table"
      endpoint="/users"
      :columns="columns"
      :filters="filters"
      default-sort="name"
      search-placeholder="Search name, email or phone"
      empty-icon="group"
      empty-title="No users yet"
      empty-text="Add your team so they can sign in with their own account."
    >
      <template #body-cell-name="props">
        <q-td :props="props">
          <div class="tw-flex tw-items-center tw-gap-3">
            <UserAvatar :name="props.row.full_name || props.row.email" :size="36" />
            <div class="tw-min-w-0">
              <div class="tw-font-medium tw-text-slate-900 tw-truncate">
                {{ props.row.full_name }}
                <span v-if="props.row.id === currentUserId" class="tw-ml-1 tw-text-xs tw-text-brand-600 tw-font-semibold">(you)</span>
              </div>
              <div class="tw-text-xs si-muted tw-truncate">{{ props.row.email }}</div>
            </div>
          </div>
        </q-td>
      </template>

      <template #body-cell-roles="props">
        <q-td :props="props">
          <div class="tw-flex tw-flex-wrap tw-gap-1">
            <StatusBadge v-for="r in props.row.roles" :key="r.id" :label="r.name" :tone="r.system_key === 'owner' ? 'brand' : 'neutral'" />
          </div>
        </q-td>
      </template>

      <template #body-cell-is_active="props">
        <q-td :props="props">
          <StatusBadge :label="props.row.is_active ? 'Active' : 'Deactivated'" :tone="props.row.is_active ? 'success' : 'warning'" />
        </q-td>
      </template>

      <template #body-cell-last_login_at="props">
        <q-td :props="props">
          <span :title="formatDateTime(props.row.last_login_at)">{{ timeAgo(props.row.last_login_at) }}</span>
        </q-td>
      </template>

      <template #body-cell-actions="props">
        <q-td :props="props" auto-width>
          <q-btn v-if="canManage" flat round dense icon="more_vert" class="tw-text-slate-500">
            <q-menu anchor="bottom right" self="top right" class="si-dialog">
              <q-list dense class="tw-min-w-[200px] tw-py-1">
                <q-item v-close-popup clickable @click="openEdit(props.row)">
                  <q-item-section avatar><q-icon name="edit" size="20px" /></q-item-section>
                  <q-item-section>Edit details & roles</q-item-section>
                </q-item>
                <q-item v-close-popup clickable @click="openReset(props.row)">
                  <q-item-section avatar><q-icon name="key" size="20px" /></q-item-section>
                  <q-item-section>Reset password</q-item-section>
                </q-item>
                <q-separator class="tw-my-1" />
                <q-item v-close-popup clickable :disable="props.row.id === currentUserId" @click="toggleActive(props.row)">
                  <q-item-section avatar>
                    <q-icon :name="props.row.is_active ? 'person_off' : 'how_to_reg'" size="20px"
                            :color="props.row.is_active ? 'negative' : 'positive'" />
                  </q-item-section>
                  <q-item-section :class="props.row.is_active ? 'tw-text-red-600' : 'tw-text-emerald-700'">
                    {{ props.row.is_active ? 'Deactivate' : 'Reactivate' }}
                  </q-item-section>
                </q-item>
              </q-list>
            </q-menu>
          </q-btn>
        </q-td>
      </template>
    </ServerTable>

    <UserFormDialog v-model="formOpen" :user="editing" :roles="roleOptions" @saved="onSaved" />
    <ResetPasswordDialog v-model="resetOpen" :user="resetting" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { formatDateTime, timeAgo } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import ServerTable from '@/components/ServerTable.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import UserFormDialog from './UserFormDialog.vue'
import ResetPasswordDialog from './ResetPasswordDialog.vue'

export default {
  name: 'UsersPage',
  components: { PageHeader, ServerTable, StatusBadge, UserAvatar, UserFormDialog, ResetPasswordDialog },

  data () {
    return {
      roleOptions: [],
      rolesLoaded: false,
      formOpen: false,
      editing: null,
      resetOpen: false,
      resetting: null,
      columns: [
        { name: 'name', label: 'User', field: 'full_name', align: 'left', sortable: true },
        { name: 'roles', label: 'Roles', field: 'roles', align: 'left' },
        { name: 'is_active', label: 'Status', field: 'is_active', align: 'left', sortable: true },
        { name: 'last_login_at', label: 'Last sign-in', field: 'last_login_at', align: 'left', sortable: true },
        { name: 'created_at', label: 'Added', field: 'created_at', align: 'left', sortable: true, format: v => formatDateTime(v) },
        { name: 'actions', label: '', field: 'id', align: 'right' }
      ]
    }
  },

  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('users.manage') },
    currentUserId () { return this.authStore.user?.id },
    filters () {
      return [
        { name: 'is_active', label: 'Status', options: [{ label: 'Active', value: 'true' }, { label: 'Deactivated', value: 'false' }] },
        { name: 'role_id', label: 'Role', options: this.roleOptions.map(r => ({ label: r.name, value: r.id })) }
      ]
    }
  },

  async created () {
    await this.loadRoles()
    if (this.$route.query.new) {
      const { new: _drop, ...query } = this.$route.query
      this.$router.replace({ query })
      if (this.canManage) this.openCreate()
    }
  },

  methods: {
    formatDateTime,
    timeAgo,

    async loadRoles () {
      try {
        const { data } = await api.get('/roles', { params: { page_size: 100, sort: 'name' } })
        this.roleOptions = data.items
      } catch (err) {
        notifyError(err)
      } finally {
        this.rolesLoaded = true
      }
    },

    openCreate () {
      this.editing = null
      this.formOpen = true
    },
    openEdit (user) {
      this.editing = user
      this.formOpen = true
    },
    openReset (user) {
      this.resetting = user
      this.resetOpen = true
    },
    onSaved () {
      this.$refs.table?.refresh()
    },

    toggleActive (user) {
      const deactivate = user.is_active
      this.$q.dialog({
        title: deactivate ? `Deactivate ${user.full_name}?` : `Reactivate ${user.full_name}?`,
        message: deactivate
          ? 'They will be signed out immediately and won\'t be able to sign in until reactivated.'
          : 'They will be able to sign in again with their current password.',
        cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
        ok: { unelevated: true, noCaps: true, label: deactivate ? 'Deactivate' : 'Reactivate', color: deactivate ? 'negative' : 'primary' },
        class: 'si-dialog'
      }).onOk(async () => {
        try {
          await api.patch(`/users/${user.id}`, { is_active: !user.is_active })
          this.$q.notify({ type: 'positive', message: deactivate ? 'User deactivated' : 'User reactivated' })
          this.$refs.table.refresh()
        } catch (err) {
          notifyError(err)
        }
      })
    }
  }
}
</script>
