/** Labels, badge tones and helpers shared by the billing screens. */
export const DOC_TYPES = { tax_invoice: 'Tax invoice', estimate: 'Estimate' }

export const ORDER_STATUS = {
  draft: ['Draft', 'warning'],
  confirmed: ['Confirmed', 'info'],
  processing: ['Processing', 'brand'],
  completed: ['Completed', 'success'],
  cancelled: ['Cancelled', 'neutral']
}

export const DELIVERY_STATUS = {
  in_shop: ['In shop', 'neutral'],
  ready_for_dispatch: ['Ready for dispatch', 'info'],
  dispatched: ['Dispatched', 'brand'],
  on_the_way: ['On the way', 'brand'],
  reached_destination: ['Reached destination', 'info'],
  delivered: ['Delivered', 'success'],
  failed_returned: ['Failed / returned', 'danger']
}

export const PAYMENT_STATUS = {
  unpaid: ['Unpaid', 'danger'],
  partially_paid: ['Partly paid', 'warning'],
  paid: ['Paid', 'success'],
  overpaid: ['Overpaid', 'info']
}

export const DELIVERY_METHODS = {
  pickup: 'Customer pickup',
  transport: 'Transport / lorry',
  own_vehicle: 'Own vehicle',
  courier: 'Courier'
}

/** Delivery steps after dispatch, in order (server enforces the same). */
export const AFTER_DISPATCH = ['dispatched', 'on_the_way', 'reached_destination', 'delivered', 'failed_returned']

export function badge (map, value) {
  const [label, tone] = map[value] || [value, 'neutral']
  return { label, tone }
}

export function options (map) {
  return Object.entries(map).map(([value, v]) => ({ value, label: Array.isArray(v) ? v[0] : v }))
}

/** Indian mobile number for wa.me: digits only, 91 + 10 digits. Returns null if it isn't usable. */
export function whatsappNumber (phone) {
  const digits = String(phone || '').replace(/\D/g, '').replace(/^0+/, '')
  if (digits.length === 10) return `91${digits}`
  if (digits.length === 12 && digits.startsWith('91')) return digits
  return null
}

export function whatsappLink (phone, text) {
  const n = whatsappNumber(phone)
  const q = `text=${encodeURIComponent(text)}`
  return n ? `https://wa.me/${n}?${q}` : `https://wa.me/?${q}`
}

/** "1 bundle (10 pcs)" for a whole bundle, else "3 pcs of 10". */
export function quantityLabel (line) {
  return line.pieces === line.bundle_pieces_total
    ? `1 bundle (${line.pieces} pcs)`
    : `${line.pieces} pcs of ${line.bundle_pieces_total}`
}
