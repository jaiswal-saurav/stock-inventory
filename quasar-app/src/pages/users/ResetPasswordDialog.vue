<template>
  <q-dialog :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @before-show="reset">
    <q-card class="si-dialog tw-w-[440px] tw-max-w-[94vw]">
      <q-form @submit="save">
        <q-card-section class="tw-flex tw-items-start tw-gap-3">
          <div class="tw-h-10 tw-w-10 tw-shrink-0 tw-rounded-xl tw-bg-amber-50 tw-text-amber-600 tw-flex tw-items-center tw-justify-center">
            <q-icon name="key" size="22px" />
          </div>
          <div>
            <div class="tw-text-lg tw-font-semibold tw-text-slate-900">Reset password</div>
            <div class="tw-text-sm si-muted tw-mt-0.5">
              Set a new password for <b class="tw-text-slate-700">{{ user && user.full_name }}</b>.
              They'll be signed out on all devices.
            </div>
          </div>
        </q-card-section>

        <q-card-section class="tw-pt-0 tw-flex tw-flex-col tw-gap-3">
          <q-input v-model="password" class="si-field" outlined dense :type="show ? 'text' : 'password'"
                   label="New password" autofocus :error="!!error" :error-message="error">
            <template #append>
              <q-icon :name="show ? 'visibility_off' : 'visibility'" class="tw-cursor-pointer" @click="show = !show" />
            </template>
          </q-input>
          <q-input v-model="confirm" class="si-field" outlined dense :type="show ? 'text' : 'password'"
                   label="Confirm new password" :error="!!confirmError" :error-message="confirmError" />
        </q-card-section>

        <q-card-actions align="right" class="tw-px-4 tw-pb-4 tw-gap-2">
          <q-btn v-close-popup flat no-caps class="si-btn" label="Cancel" color="grey-8" />
          <q-btn type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary" label="Reset password" :loading="saving" />
        </q-card-actions>
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script>
import { api, notifyError } from '@/boot/axios'

export default {
  name: 'ResetPasswordDialog',
  props: {
    modelValue: { type: Boolean, default: false },
    user: { type: Object, default: null }
  },
  emits: ['update:modelValue'],

  data () {
    return { password: '', confirm: '', show: false, error: '', confirmError: '', saving: false }
  },

  methods: {
    reset () {
      Object.assign(this, { password: '', confirm: '', show: false, error: '', confirmError: '' })
    },
    async save () {
      this.error = this.password.length < 8 ? 'At least 8 characters' : ''
      this.confirmError = this.password !== this.confirm ? 'Passwords don\'t match' : ''
      if (this.error || this.confirmError) return
      this.saving = true
      try {
        await api.post(`/users/${this.user.id}/reset-password`, { new_password: this.password })
        this.$q.notify({ type: 'positive', message: 'Password reset. Share the new password with them privately.' })
        this.$emit('update:modelValue', false)
      } catch (err) {
        if (err.status === 400) this.error = err.details.new_password || err.message
        else notifyError(err)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>
