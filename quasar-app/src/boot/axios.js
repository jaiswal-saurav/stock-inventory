import { defineBoot } from '#q-app'
import axios from 'axios'
import { Notify } from 'quasar'

/**
 * Central API client.
 * - baseURL /api/v1 (proxied to Flask in dev, served by Nginx in production)
 * - cookie session (withCredentials)
 * - X-Request-ID on every call, so a user-reported error can be found in the server log
 * - errors normalised to ApiError {status, code, message, details, requestId}
 * - 401 on a protected call sends the user to the login page
 */
export class ApiError extends Error {
  constructor ({ status = 0, code = 'network_error', message, details = {}, requestId = null }) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
  }
}

function uuid () {
  return (crypto.randomUUID && crypto.randomUUID()) ||
    'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
      const r = (Math.random() * 16) | 0
      return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
    })
}

/** Pass as axios config for confirm/payment/return calls: api.post(url, body, withIdempotency()) */
export function withIdempotency (config = {}, key = uuid()) {
  return { ...config, headers: { ...(config.headers || {}), 'Idempotency-Key': key } }
}

const api = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' }
})

api.interceptors.request.use(config => {
  config.headers['X-Request-ID'] = uuid().replace(/-/g, '')
  return config
})

function normalise (error) {
  if (axios.isCancel(error)) return error
  const res = error.response
  if (!res) {
    return new ApiError({
      message: error.code === 'ECONNABORTED'
        ? 'The server took too long to respond. Please try again.'
        : 'Cannot reach the server. Check the shop network connection.'
    })
  }
  const body = res.data && res.data.error ? res.data.error : {}
  return new ApiError({
    status: res.status,
    code: body.code || `http_${res.status}`,
    message: body.message || 'Something went wrong. Please try again.',
    details: body.details || {},
    requestId: res.data?.request_id || res.headers['x-request-id'] || null
  })
}

/** Show an error toast. Field errors (400) are usually shown inline instead. */
export function notifyError (err, fallback = 'Something went wrong.') {
  if (axios.isCancel(err)) return
  Notify.create({
    type: 'negative',
    message: err?.message || fallback,
    caption: err?.requestId ? `Ref: ${err.requestId.slice(0, 8)}` : undefined
  })
}

export default defineBoot(({ app, router, store }) => {
  api.interceptors.response.use(
    response => response,
    async error => {
      const err = normalise(error)
      const url = error.config?.url || ''
      if (err.status === 401 && !url.startsWith('/auth/')) {
        const { useAuthStore } = await import('@/stores/auth')
        useAuthStore(store).clear()
        const current = router.currentRoute.value
        if (!current.meta.public) {
          router.replace({ name: 'login', query: { redirect: current.fullPath } })
        }
      }
      return Promise.reject(err)
    }
  )

  app.config.globalProperties.$api = api
})

export { api }
