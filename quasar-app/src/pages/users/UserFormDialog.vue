<template>
  <q-dialog :model-value="modelValue" persistent @update:model-value="$emit('update:modelValue', $event)" @before-show="reset">
    <q-card class="si-dialog tw-w-[560px] tw-max-w-[94vw]">
      <q-form @submit="save">
        <q-card-section class="tw-flex tw-items-center tw-gap-3 tw-pb-2">
          <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center">
            <q-icon :name="isEdit ? 'manage_accounts' : 'person_add'" size="22px" />
          </div>
          <div class="tw-flex-1">
            <div class="tw-text-lg tw-font-semibold tw-text-slate-900">{{ isEdit ? 'Edit user' : 'Add user' }}</div>
            <div class="tw-text-xs si-muted">{{ isEdit ? user.email : 'They sign in with this email and password.' }}</div>
          </div>
          <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="close" />
        </q-card-section>

        <q-card-section class="tw-grid tw-grid-cols-1 sm:tw-grid-cols-2 tw-gap-x-4 tw-gap-y-3">
          <q-input v-model="form.first_name" class="si-field" outlined dense label="First name *"
                   :error="!!errors.first_name" :error-message="errors.first_name" />
          <q-input v-model="form.last_name" class="si-field" outlined dense label="Last name"
                   :error="!!errors.last_name" :error-message="errors.last_name" />
          <q-input v-if="!isEdit" v-model="form.email" class="si-field sm:tw-col-span-2" outlined dense type="email"
                   label="Email *" :error="!!errors.email" :error-message="errors.email" />
          <q-input v-model="form.phone" class="si-field sm:tw-col-span-2" outlined dense label="Phone"
                   :error="!!errors.phone" :error-message="errors.phone" />
          <q-input v-if="!isEdit" v-model="form.password" class="si-field sm:tw-col-span-2" outlined dense
                   :type="showPassword ? 'text' : 'password'" label="Temporary password *" hint="At least 8 characters. Share it with them privately."
                   :error="!!errors.password" :error-message="errors.password">
            <template #append>
              <q-icon :name="showPassword ? 'visibility_off' : 'visibility'" class="tw-cursor-pointer" @click="showPassword = !showPassword" />
            </template>
          </q-input>

          <div class="sm:tw-col-span-2">
            <div class="tw-text-sm tw-font-medium tw-text-slate-700 tw-mb-2">Roles *</div>
            <div class="tw-grid sm:tw-grid-cols-2 tw-gap-2">
              <label v-for="role in roles" :key="role.id"
                     class="tw-flex tw-items-start tw-gap-2.5 tw-p-3 tw-rounded-xl tw-cursor-pointer tw-ring-1 tw-transition"
                     :class="form.role_ids.includes(role.id) ? 'tw-ring-brand-500 tw-bg-brand-50/60' : 'tw-ring-slate-200 hover:tw-ring-slate-300'">
                <q-checkbox v-model="form.role_ids" :val="role.id" dense class="tw-mt-0.5" />
                <div class="tw-min-w-0">
                  <div class="tw-text-sm tw-font-medium tw-text-slate-800">{{ role.name }}</div>
                  <div class="tw-text-xs si-muted tw-line-clamp-2">{{ role.description }}</div>
                </div>
              </label>
            </div>
            <div v-if="errors.role_ids" class="tw-text-xs tw-text-red-600 tw-mt-1.5">{{ errors.role_ids }}</div>
          </div>
        </q-card-section>

        <q-card-actions align="right" class="tw-px-4 tw-pb-4 tw-gap-2">
          <q-btn flat no-caps class="si-btn" label="Cancel" color="grey-8" @click="close" />
          <q-btn type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary"
                 :label="isEdit ? 'Save changes' : 'Create user'" :loading="saving" />
        </q-card-actions>
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script>
import { api, notifyError } from '@/boot/axios'

const empty = () => ({ first_name: '', last_name: '', email: '', phone: '', password: '', role_ids: [] })

export default {
  name: 'UserFormDialog',
  props: {
    modelValue: { type: Boolean, default: false },
    user: { type: Object, default: null },
    roles: { type: Array, default: () => [] }
  },
  emits: ['update:modelValue', 'saved'],

  data () {
    return { form: empty(), errors: {}, saving: false, showPassword: false }
  },

  computed: {
    isEdit () { return !!this.user }
  },

  methods: {
    reset () {
      this.errors = {}
      this.showPassword = false
      this.form = this.user
        ? { ...empty(), first_name: this.user.first_name, last_name: this.user.last_name || '',
            phone: this.user.phone || '', role_ids: this.user.roles.map(r => r.id) }
        : empty()
    },
    close () {
      this.$emit('update:modelValue', false)
    },
    async save () {
      this.saving = true
      this.errors = {}
      try {
        if (this.isEdit) {
          const { first_name, last_name, phone, role_ids } = this.form
          await api.patch(`/users/${this.user.id}`, { first_name, last_name, phone, role_ids })
          this.$q.notify({ type: 'positive', message: 'User updated' })
        } else {
          await api.post('/users', this.form)
          this.$q.notify({ type: 'positive', message: 'User created' })
        }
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
