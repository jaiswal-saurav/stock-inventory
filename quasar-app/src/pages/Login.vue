<template>
  <q-layout>
    <q-page-container>
      <q-page class="tw-min-h-screen tw-flex">
        <!-- Brand panel -->
        <div class="tw-hidden lg:tw-flex tw-w-[54%] tw-relative tw-overflow-hidden tw-flex-col tw-justify-between tw-p-12 tw-text-white"
             style="background: radial-gradient(1200px 600px at 10% 10%, #2547ea 0%, #0b1220 60%)">
          <!-- floating 3D tiles -->
          <div class="si-float tw-absolute tw-right-16 tw-top-28 tw-h-40 tw-w-40 tw-rounded-[28px] tw-rotate-12 tw-opacity-90"
               style="background: linear-gradient(145deg, rgba(255,255,255,0.18), rgba(255,255,255,0.02)); box-shadow: inset 0 1px 0 rgba(255,255,255,0.3), 0 30px 60px -20px rgba(0,0,0,0.5); backdrop-filter: blur(6px)" />
          <div class="si-float-slow tw-absolute tw-right-52 tw-bottom-40 tw-h-24 tw-w-24 tw-rounded-[20px] -tw-rotate-6"
               style="background: linear-gradient(145deg, #608bfa, #1d35d7); box-shadow: inset 0 1px 0 rgba(255,255,255,0.35), 0 24px 40px -16px #1d35d7" />

          <div class="tw-flex tw-items-center tw-gap-3 tw-relative">
            <div class="tw-h-11 tw-w-11 tw-rounded-2xl tw-flex tw-items-center tw-justify-center tw-shadow-bevel tw-bg-white/10 tw-ring-1 tw-ring-white/20">
              <q-icon name="inventory_2" size="24px" />
            </div>
            <div class="tw-text-lg tw-font-bold tw-tracking-tight">Stock Inventory</div>
          </div>

          <div class="tw-relative tw-max-w-md">
            <h1 class="tw-m-0 tw-text-4xl tw-font-bold tw-leading-tight tw-tracking-tight">
              Bundles, billing and stock — in one place.
            </h1>
            <p class="tw-mt-4 tw-text-base tw-text-white/70 tw-leading-relaxed">
              Scan a bundle, bill the pieces, and keep every stock movement and payment accounted for.
              Runs on your shop's own network, even without internet.
            </p>
            <div class="tw-mt-8 tw-flex tw-gap-6 tw-text-sm tw-text-white/80">
              <div class="tw-flex tw-items-center tw-gap-2"><q-icon name="qr_code_2" size="20px" /> QR per bundle</div>
              <div class="tw-flex tw-items-center tw-gap-2"><q-icon name="wifi_off" size="20px" /> Works offline</div>
              <div class="tw-flex tw-items-center tw-gap-2"><q-icon name="lock" size="20px" /> Role-based access</div>
            </div>
          </div>

          <div class="tw-relative tw-text-xs tw-text-white/50">© {{ year }} Trebots · Web &amp; Tech Studio</div>
        </div>

        <!-- Form -->
        <div class="tw-flex-1 tw-flex tw-items-center tw-justify-center tw-p-6 sm:tw-p-12 tw-bg-[#f5f7fb]">
          <div class="si-card tw-w-full tw-max-w-[420px] tw-p-8 sm:tw-p-10 tw-shadow-raised">
            <div class="lg:tw-hidden tw-flex tw-items-center tw-gap-2 tw-mb-6">
              <q-icon name="inventory_2" size="26px" color="primary" />
              <span class="tw-font-bold tw-text-lg">Stock Inventory</span>
            </div>
            <h2 class="tw-m-0 tw-text-2xl tw-font-bold tw-text-slate-900 tw-tracking-tight">Welcome back</h2>
            <p class="tw-m-0 tw-mt-1 tw-text-sm si-muted">Sign in to your account to continue.</p>

            <q-form class="tw-mt-8 tw-flex tw-flex-col tw-gap-4" @submit="submit">
              <div>
                <label class="tw-block tw-text-sm tw-font-medium tw-text-slate-700 tw-mb-1.5" for="email">Email</label>
                <q-input
                  for="email"
                  v-model="email"
                  class="si-field"
                  outlined
                  type="email"
                  autocomplete="username"
                  autofocus
                  placeholder="you@shop.com"
                  :error="!!errors.email"
                  :error-message="errors.email"
                  hide-bottom-space
                >
                  <template #prepend><q-icon name="mail_outline" size="20px" class="tw-text-slate-400" /></template>
                </q-input>
              </div>
              <div>
                <label class="tw-block tw-text-sm tw-font-medium tw-text-slate-700 tw-mb-1.5" for="password">Password</label>
                <q-input
                  for="password"
                  v-model="password"
                  class="si-field"
                  outlined
                  :type="showPassword ? 'text' : 'password'"
                  autocomplete="current-password"
                  placeholder="••••••••"
                  :error="!!errors.password"
                  :error-message="errors.password"
                  hide-bottom-space
                >
                  <template #prepend><q-icon name="lock_outline" size="20px" class="tw-text-slate-400" /></template>
                  <template #append>
                    <q-icon :name="showPassword ? 'visibility_off' : 'visibility'" size="20px"
                            class="tw-cursor-pointer tw-text-slate-400" @click="showPassword = !showPassword" />
                  </template>
                </q-input>
              </div>

              <div class="tw-flex tw-items-center tw-justify-between">
                <q-checkbox v-model="rememberMe" dense label="Remember me" class="tw-text-sm tw-text-slate-600" />
                <a href="javascript:void(0)" class="tw-text-sm tw-font-medium tw-text-brand-600 tw-no-underline hover:tw-underline"
                   @click="forgotOpen = true">Forgot password?</a>
              </div>

              <q-banner v-if="formError" dense class="tw-rounded-control tw-bg-red-50 tw-text-red-700 tw-text-sm">
                <template #avatar><q-icon name="error_outline" color="negative" /></template>
                {{ formError }}
              </q-banner>

              <q-btn
                type="submit"
                color="primary"
                unelevated
                no-caps
                class="si-btn si-btn-primary tw-h-11 tw-mt-2 tw-text-[15px]"
                label="Sign in"
                :loading="loading"
              />
            </q-form>
          </div>
        </div>

        <q-dialog v-model="forgotOpen">
          <q-card class="si-dialog tw-w-[420px] tw-max-w-[92vw] tw-p-2">
            <q-card-section class="tw-flex tw-items-start tw-gap-4">
              <div class="tw-h-11 tw-w-11 tw-shrink-0 tw-rounded-xl tw-bg-brand-50 tw-flex tw-items-center tw-justify-center">
                <q-icon name="key" color="primary" size="22px" />
              </div>
              <div>
                <div class="tw-text-lg tw-font-semibold tw-text-slate-900">Forgot your password?</div>
                <p class="tw-m-0 tw-mt-1 tw-text-sm tw-text-slate-600 tw-leading-relaxed">
                  Ask the shop owner or an administrator to reset it from
                  <b>Users</b>. They'll give you a new password to sign in with.
                </p>
              </div>
            </q-card-section>
            <q-card-actions align="right">
              <q-btn v-close-popup unelevated color="primary" no-caps class="si-btn" label="Got it" />
            </q-card-actions>
          </q-card>
        </q-dialog>
      </q-page>
    </q-page-container>
  </q-layout>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'

export default {
  name: 'LoginPage',

  data () {
    return {
      email: '',
      password: '',
      rememberMe: false,
      showPassword: false,
      loading: false,
      errors: {},
      formError: '',
      forgotOpen: false,
      year: new Date().getFullYear()
    }
  },

  computed: {
    ...mapStores(useAuthStore)
  },

  methods: {
    validate () {
      const errors = {}
      if (!this.email.trim()) errors.email = 'Enter your email'
      if (!this.password) errors.password = 'Enter your password'
      this.errors = errors
      return !Object.keys(errors).length
    },

    async submit () {
      this.formError = ''
      if (!this.validate()) return
      this.loading = true
      try {
        await this.authStore.login({ email: this.email.trim(), password: this.password, rememberMe: this.rememberMe })
        const redirect = this.$route.query.redirect
        this.$router.replace(typeof redirect === 'string' && redirect.startsWith('/') ? redirect : { name: 'dashboard' })
      } catch (err) {
        if (err.status === 400) this.errors = err.details
        else this.formError = err.message
      } finally {
        this.loading = false
      }
    }
  }
}
</script>

<style>
@keyframes si-float {
  0%, 100% { transform: translateY(0) rotate(12deg); }
  50% { transform: translateY(-14px) rotate(9deg); }
}
@keyframes si-float-slow {
  0%, 100% { transform: translateY(0) rotate(-6deg); }
  50% { transform: translateY(10px) rotate(-3deg); }
}
.si-float { animation: si-float 7s ease-in-out infinite; }
.si-float-slow { animation: si-float-slow 9s ease-in-out infinite; }
@media (prefers-reduced-motion: reduce) {
  .si-float, .si-float-slow { animation: none; }
}
</style>
