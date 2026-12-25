<template>
  <q-layout view="lHh Lpr lFf">
    <q-page-container>
      <q-page class="tw-bg-white">
        <div class="tw-h-screen tw-w-screen tw-flex tw-items-center tw-justify-center tw-bg-gray-100">
          <div class="tw-flex tw-w-full tw-h-full tw-bg-white">
            <!-- Brand panel (hidden on small screens) -->
            <div
              class="tw-w-3/4 tw-hidden md:tw-flex tw-flex-col tw-items-center tw-justify-center tw-bg-gradient-to-br tw-from-[#081226] tw-to-blue-700 tw-text-white"
            >
              <q-icon name="inventory_2" size="96px" />
              <h1 class="tw-text-4xl tw-font-extrabold tw-mt-6">StockInvoice</h1>
              <p class="tw-text-lg tw-text-white/70 tw-mt-2">Inventory &amp; invoicing, in one place</p>
            </div>

            <div class="tw-w-full md:tw-w-1/2 tw-flex tw-items-center tw-justify-center tw-p-10">
              <form class="tw-w-full tw-max-w-md tw-bg-white" @submit.prevent="login">
                <div class="tw-text-center">
                  <q-icon name="inventory_2" size="56px" class="tw-text-blue-600 tw-mb-4" />
                  <h2 class="tw-text-3xl tw-font-extrabold tw-text-gray-800">Log In</h2>
                  <p class="tw-text-gray-500 tw-mt-2">Sign in to your account</p>
                </div>
                <div class="tw-mt-8">
                  <div class="tw-mb-6">
                    <label class="tw-block tw-text-gray-700 tw-font-semibold">Email</label>
                    <div
                      class="tw-flex tw-items-center tw-border tw-rounded-lg tw-bg-gray-50 focus-within:tw-ring-2 focus-within:tw-ring-blue-500 tw-px-3 tw-py-2"
                    >
                      <q-icon name="mail" class="tw-text-gray-500" />
                      <input
                        v-model="email"
                        type="email"
                        autocomplete="username"
                        class="tw-w-full tw-ml-3 tw-bg-transparent tw-outline-none"
                        required
                      />
                    </div>
                  </div>
                  <div class="tw-mb-6">
                    <label class="tw-block tw-text-gray-700 tw-font-semibold">Password</label>
                    <div
                      class="tw-flex tw-items-center tw-border tw-rounded-lg tw-bg-gray-50 focus-within:tw-ring-2 focus-within:tw-ring-blue-500 tw-px-3 tw-py-2"
                    >
                      <q-icon name="lock" class="tw-text-gray-500" />
                      <input
                        v-model="password"
                        type="password"
                        autocomplete="current-password"
                        class="tw-w-full tw-ml-3 tw-bg-transparent tw-outline-none"
                        required
                      />
                    </div>
                  </div>
                  <div class="tw-flex tw-justify-between tw-items-center tw-mb-6">
                    <label class="tw-flex tw-items-center tw-cursor-pointer">
                      <input v-model="rememberMe" type="checkbox" class="tw-h-5 tw-w-5 tw-accent-blue-600" />
                      <span class="tw-ml-2 tw-text-gray-600">Remember me</span>
                    </label>
                    <a
                      href="javascript:void(0)"
                      class="tw-text-blue-700 tw-font-medium tw-no-underline hover:tw-underline"
                      @click="openForgotPassword"
                    >Forgotten password?</a>
                  </div>
                  <button
                    type="submit"
                    :disabled="loading"
                    class="tw-w-full tw-mt-4 tw-px-5 tw-py-3 tw-text-white tw-bg-blue-600 tw-font-bold tw-rounded-lg hover:tw-bg-blue-700 disabled:tw-opacity-60"
                  >
                    {{ loading ? 'Signing In…' : 'Sign In' }}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>

        <!-- Forgot password: 1) email -> 2) OTP -> 3) new password -->
        <q-dialog v-model="fp.open" persistent>
          <q-card flat style="width: 520px; max-width: 92vw; border-radius: 25px !important">
            <form class="tw-flex tw-flex-col tw-justify-between tw-h-full tw-p-[20px]" @submit.prevent="fpSubmit">
              <div>
                <div class="tw-flex tw-items-center tw-justify-between tw-mb-2">
                  <span class="tw-font-[600] tw-text-[16px] tw-text-[#0F172A]">Forgot Password</span>
                  <q-icon name="close" size="sm" class="cursor-pointer" @click="fp.open = false" />
                </div>
                <p class="tw-text-sm tw-text-gray-500">{{ fpHint }}</p>

                <div class="tw-mt-[20px]">
                  <div class="tw-font-[500] tw-text-[12px] tw-text-[#414651CC] tw-mb-[4px]">Email<sup>*</sup></div>
                  <q-input
                    v-model="fp.email"
                    type="email"
                    :disable="fp.step !== 'email'"
                    class="tw-w-full tw-bg-[#FFFFFFCC] tw-border tw-border-[#D5D7DA] tw-rounded-[8px] tw-px-2"
                    dense borderless autofocus placeholder="Enter Email"
                  />
                </div>

                <div v-if="fp.step === 'otp'" class="tw-mt-[20px]">
                  <div class="tw-font-[500] tw-text-[12px] tw-text-[#414651CC] tw-mb-[4px]">Email OTP<sup>*</sup></div>
                  <q-input
                    v-model="fp.otp"
                    inputmode="numeric"
                    maxlength="6"
                    class="tw-w-full tw-bg-[#FFFFFFCC] tw-border tw-border-[#D5D7DA] tw-rounded-[8px] tw-px-2"
                    dense borderless autofocus placeholder="6-digit code"
                  />
                  <a href="javascript:void(0)" class="tw-text-sm tw-text-blue-700 tw-mt-2 tw-inline-block" @click="sendOtp">
                    Resend code
                  </a>
                </div>

                <template v-if="fp.step === 'password'">
                  <div class="tw-mt-[20px]">
                    <div class="tw-font-[500] tw-text-[12px] tw-text-[#414651CC] tw-mb-[4px]">New Password<sup>*</sup></div>
                    <q-input
                      v-model="fp.newPassword"
                      type="password"
                      autocomplete="new-password"
                      class="tw-w-full tw-bg-[#FFFFFFCC] tw-border tw-border-[#D5D7DA] tw-rounded-[8px] tw-px-2"
                      dense borderless autofocus placeholder="At least 8 characters"
                    />
                  </div>
                  <div class="tw-mt-[20px]">
                    <div class="tw-font-[500] tw-text-[12px] tw-text-[#414651CC] tw-mb-[4px]">Confirm Password<sup>*</sup></div>
                    <q-input
                      v-model="fp.confirmPassword"
                      type="password"
                      autocomplete="new-password"
                      class="tw-w-full tw-bg-[#FFFFFFCC] tw-border tw-border-[#D5D7DA] tw-rounded-[8px] tw-px-2"
                      dense borderless placeholder="Confirm Password"
                    />
                  </div>
                </template>
              </div>

              <div class="tw-w-full tw-flex tw-items-center tw-justify-end tw-gap-2 tw-mt-[20px]">
                <button
                  type="button"
                  class="tw-px-4 tw-h-[40px] tw-rounded-[8px] tw-bg-white tw-border tw-border-[#0000001A] tw-text-[16px] tw-text-black"
                  @click="fp.open = false"
                >Cancel</button>
                <button
                  type="submit"
                  :disabled="fp.loading"
                  class="tw-px-4 tw-h-[40px] tw-rounded-[8px] tw-bg-[#081226] tw-text-[16px] tw-text-white disabled:tw-opacity-60"
                >{{ fpButtonLabel }}</button>
              </div>
            </form>
          </q-card>
        </q-dialog>
      </q-page>
    </q-page-container>
  </q-layout>
</template>

<script setup>
import { ref, reactive, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useQuasar } from 'quasar'
import { axiosInstance } from '@/boot/axios'
import { authStore } from '@/stores/auth'

const $q = useQuasar()
const router = useRouter()
const authstore = authStore()

const email = ref('')
const password = ref('')
const rememberMe = ref(false)
const loading = ref(false)

function notifyError (message) {
  $q.notify({ message, color: 'red', position: 'top' })
}

async function login () {
  if (!email.value || !password.value) {
    $q.notify({ type: 'negative', message: 'Email and password are required.', position: 'top' })
    return
  }

  loading.value = true
  try {
    const { data } = await axiosInstance.post('/login/', {
      email: email.value,
      password: password.value,
      remember_me: rememberMe.value
    })
    if (data.ok) {
      authstore.setLoginSession(data.data)
      $q.notify({ type: 'positive', message: 'Login Successful' })
      router.push('/')
    } else {
      $q.notify({ message: data.error || 'Login failed', color: 'red', position: 'top' })
    }
  } catch (err) {
    $q.notify({ message: err.message, color: 'red', position: 'top' })
  } finally {
    loading.value = false
  }
}

// ---- Forgot password ----
const fp = reactive({
  open: false,
  step: 'email', // 'email' | 'otp' | 'password'
  email: '',
  otp: '',
  resetToken: '',
  newPassword: '',
  confirmPassword: '',
  loading: false
})

const fpHint = computed(() => ({
  email: "Enter your account email and we'll send you a 6-digit code.",
  otp: 'Enter the code we emailed you. It expires in 10 minutes.',
  password: 'Choose a new password.'
})[fp.step])

const fpButtonLabel = computed(() => {
  if (fp.loading) return 'Please wait…'
  return { email: 'Send Code', otp: 'Verify OTP', password: 'Update Password' }[fp.step]
})

function openForgotPassword () {
  Object.assign(fp, {
    open: true,
    step: 'email',
    email: email.value,
    otp: '',
    resetToken: '',
    newPassword: '',
    confirmPassword: '',
    loading: false
  })
}

async function fpRequest (url, payload) {
  fp.loading = true
  try {
    const { data } = await axiosInstance.post(url, payload)
    if (!data.ok) notifyError(data.error || 'Something went wrong')
    return data.ok ? data : null
  } catch (err) {
    notifyError(err.message)
    return null
  } finally {
    fp.loading = false
  }
}

async function sendOtp () {
  if (!fp.email) return notifyError('Email is required.')
  const data = await fpRequest('/forgot_password/', { email: fp.email })
  if (data) {
    fp.otp = ''
    fp.step = 'otp'
    $q.notify({ type: 'positive', message: data.message, position: 'top' })
  }
}

async function verifyOtp () {
  if (!/^\d{6}$/.test(fp.otp)) return notifyError('Enter the 6-digit code.')
  const data = await fpRequest('/verify_otp/', { email: fp.email, otp: fp.otp })
  if (data) {
    fp.resetToken = data.reset_token
    fp.step = 'password'
  }
}

async function updatePassword () {
  if (fp.newPassword.length < 8) return notifyError('Password must be at least 8 characters.')
  if (fp.newPassword !== fp.confirmPassword) return notifyError('Passwords do not match.')
  const data = await fpRequest('/reset_password/', {
    email: fp.email,
    reset_token: fp.resetToken,
    new_password: fp.newPassword
  })
  if (data) {
    fp.open = false
    email.value = fp.email
    password.value = ''
    $q.notify({ type: 'positive', message: 'Password updated. Please sign in.', position: 'top' })
  }
}

function fpSubmit () {
  if (fp.loading) return
  if (fp.step === 'email') return sendOtp()
  if (fp.step === 'otp') return verifyOtp()
  return updatePassword()
}
</script>
