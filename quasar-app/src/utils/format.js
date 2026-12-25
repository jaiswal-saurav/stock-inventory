/** Display helpers. Timestamps arrive in UTC (ISO) and are shown in the business timezone. */
const DEFAULT_TZ = 'Asia/Kolkata'

export function formatDateTime (iso, timeZone = DEFAULT_TZ) {
  if (!iso) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone, day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
  }).format(new Date(iso))
}

export function formatDate (iso, timeZone = DEFAULT_TZ) {
  if (!iso) return '—'
  return new Intl.DateTimeFormat('en-IN', { timeZone, day: '2-digit', month: 'short', year: 'numeric' })
    .format(new Date(iso))
}

export function timeAgo (iso) {
  if (!iso) return 'Never'
  const seconds = Math.round((Date.now() - new Date(iso).getTime()) / 1000)
  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  const steps = [[60, 'second'], [60, 'minute'], [24, 'hour'], [30, 'day'], [12, 'month']]
  let value = -seconds
  for (const [size, unit] of steps) {
    if (Math.abs(value) < size) return rtf.format(Math.round(value), unit)
    value /= size
  }
  return rtf.format(Math.round(value), 'year')
}

/** Money arrives from the API as a string (exact NUMERIC); format for display only. */
export function formatINR (amount) {
  if (amount === null || amount === undefined || amount === '') return '—'
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 })
    .format(Number(amount))
}
