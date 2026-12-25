/**
 * Exact money arithmetic for on-screen previews, in integer paise (no float rounding drift).
 * The server recalculates everything; these only preview what it will compute.
 */
export function toPaise (value) {
  if (value === null || value === undefined || value === '') return 0
  const s = String(value).trim()
  if (!/^-?\d*(\.\d{0,2})?$/.test(s)) return NaN
  const neg = s.startsWith('-')
  const [whole, frac = ''] = s.replace('-', '').split('.')
  const paise = Number(whole || 0) * 100 + Number((frac + '00').slice(0, 2))
  return neg ? -paise : paise
}

export function fromPaise (paise) {
  const neg = paise < 0
  const abs = Math.abs(paise)
  return `${neg ? '-' : ''}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, '0')}`
}

/** Round half up (away from zero) to whole paise: matches Python ROUND_HALF_UP. */
export function roundHalfUp (x) {
  return x < 0 ? -Math.round(-x) : Math.round(x)
}

/**
 * Line tax like the server: taxable = bundles * price; tax = taxable * rate%;
 * intra-state splits tax into CGST (half, rounded) + SGST (remainder).
 */
export function lineAmounts ({ bundles, price, rate, interstate }) {
  const taxable = (Number(bundles) || 0) * toPaise(price)
  const rateBp = Math.round(Number(rate || 0) * 100) // basis points
  const tax = roundHalfUp((taxable * rateBp) / 10000)
  const cgst = interstate ? 0 : roundHalfUp(tax / 2)
  return { taxable, tax, cgst, sgst: interstate ? 0 : tax - cgst, igst: interstate ? tax : 0, total: taxable + tax }
}
