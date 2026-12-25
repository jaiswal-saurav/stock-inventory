<template>
  <q-dialog :model-value="modelValue" persistent @update:model-value="$emit('update:modelValue', $event)" @before-show="load">
    <q-card class="si-dialog tw-w-[760px] tw-max-w-[96vw] tw-flex tw-flex-col" style="max-height: 90vh">
      <q-card-section class="tw-flex tw-items-center tw-gap-3 tw-border-b tw-border-slate-100">
        <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center">
          <q-icon name="admin_panel_settings" size="22px" />
        </div>
        <div class="tw-flex-1">
          <div class="tw-text-lg tw-font-semibold tw-text-slate-900">{{ title }}</div>
          <div class="tw-text-xs si-muted">{{ selected.length }} of {{ allCodes.length }} permissions selected</div>
        </div>
        <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="close" />
      </q-card-section>

      <div v-if="loading" class="tw-p-10 tw-flex tw-justify-center"><q-spinner color="primary" size="32px" /></div>

      <q-form v-else class="tw-flex tw-flex-col tw-min-h-0 tw-flex-1" @submit="save">
        <div class="tw-overflow-auto tw-flex-1 tw-p-4 tw-flex tw-flex-col tw-gap-4">
          <div class="tw-grid sm:tw-grid-cols-2 tw-gap-3 tw-shrink-0">
            <q-input v-model="form.name" class="si-field" outlined dense label="Role name *" :readonly="readOnly"
                     :error="!!errors.name" :error-message="errors.name" />
            <q-input v-model="form.description" class="si-field" outlined dense label="Description" :readonly="readOnly"
                     :error="!!errors.description" :error-message="errors.description" />
          </div>

          <q-banner v-if="isOwner" dense class="tw-shrink-0 tw-rounded-xl tw-bg-violet-50 tw-text-violet-800 tw-text-sm">
            <template #avatar><q-icon name="workspace_premium" color="purple" /></template>
            The Owner role always has every permission so the business can never lock itself out.
          </q-banner>

          <div v-for="group in catalogue" :key="group.module" class="tw-shrink-0 tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-overflow-hidden">
            <div class="tw-flex tw-items-center tw-justify-between tw-px-4 tw-py-2.5 tw-bg-slate-50">
              <div class="tw-text-sm tw-font-semibold tw-text-slate-800">{{ group.module }}</div>
              <q-checkbox
                :model-value="groupState(group)"
                dense
                toggle-indeterminate
                :disable="locked"
                label="All"
                class="tw-text-xs tw-text-slate-600"
                @update:model-value="toggleGroup(group, $event)"
              />
            </div>
            <div class="tw-grid sm:tw-grid-cols-2 tw-gap-x-4 tw-px-4 tw-py-2">
              <q-checkbox
                v-for="perm in group.permissions"
                :key="perm.code"
                v-model="selected"
                :val="perm.code"
                :disable="locked"
                dense
                class="tw-py-1.5 tw-text-sm tw-text-slate-700"
              >
                {{ perm.description }}
              </q-checkbox>
            </div>
          </div>
          <div v-if="errors.permissions" class="tw-text-xs tw-text-red-600">{{ errors.permissions }}</div>
        </div>

        <div class="tw-flex tw-justify-end tw-gap-2 tw-px-4 tw-py-3 tw-border-t tw-border-slate-100">
          <q-btn flat no-caps class="si-btn" color="grey-8" :label="readOnly ? 'Close' : 'Cancel'" @click="close" />
          <q-btn v-if="!readOnly" type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary"
                 :label="roleId ? 'Save role' : 'Create role'" :loading="saving" />
        </div>
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script>
import { api, notifyError } from '@/boot/axios'

export default {
  name: 'RoleFormDialog',
  props: {
    modelValue: { type: Boolean, default: false },
    roleId: { type: Number, default: null },
    catalogue: { type: Array, default: () => [] },
    readOnly: { type: Boolean, default: false }
  },
  emits: ['update:modelValue', 'saved'],

  data () {
    return {
      form: { name: '', description: '' },
      selected: [],
      isOwner: false,
      loading: false,
      saving: false,
      errors: {}
    }
  },

  computed: {
    allCodes () {
      return this.catalogue.flatMap(g => g.permissions.map(p => p.code))
    },
    locked () {
      return this.readOnly || this.isOwner
    },
    title () {
      if (!this.roleId) return 'New role'
      return this.readOnly ? this.form.name : `Edit ${this.form.name}`
    }
  },

  methods: {
    async load () {
      this.errors = {}
      this.isOwner = false
      if (!this.roleId) {
        this.form = { name: '', description: '' }
        this.selected = []
        return
      }
      this.loading = true
      try {
        const { data } = await api.get(`/roles/${this.roleId}`)
        const role = data.data
        this.form = { name: role.name, description: role.description || '' }
        this.selected = [...role.permissions]
        this.isOwner = role.is_owner
      } catch (err) {
        notifyError(err)
        this.close()
      } finally {
        this.loading = false
      }
    },

    groupState (group) {
      const codes = group.permissions.map(p => p.code)
      const count = codes.filter(c => this.selected.includes(c)).length
      if (count === 0) return false
      return count === codes.length ? true : null
    },

    toggleGroup (group, value) {
      const codes = group.permissions.map(p => p.code)
      const rest = this.selected.filter(c => !codes.includes(c))
      this.selected = value === false || this.groupState(group) === true ? rest : [...rest, ...codes]
    },

    close () {
      this.$emit('update:modelValue', false)
    },

    async save () {
      this.saving = true
      this.errors = {}
      const payload = { name: this.form.name, description: this.form.description }
      if (!this.isOwner) payload.permissions = this.selected
      try {
        if (this.roleId) await api.patch(`/roles/${this.roleId}`, payload)
        else await api.post('/roles', payload)
        this.$q.notify({ type: 'positive', message: this.roleId ? 'Role saved' : 'Role created' })
        this.$emit('saved')
        this.close()
      } catch (err) {
        if (err.status === 400 || err.status === 409) this.errors = err.details
        if (err.status !== 400) notifyError(err)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
