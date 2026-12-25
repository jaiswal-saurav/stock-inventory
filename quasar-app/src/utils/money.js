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

/**
 * Bill preview like the server (services/invoice_service.recalculate), all in paise:
 * list amount = bundle price / pieces in bundle x pieces; a changed rate x pieces; line discount %;
 * bill discount spread over lines in proportion (last line takes the rounding); GST per line;
 * total rounded to the rupee.
 * lines: [{ price, piecesTotal, pieces, rate (null = list), discount, gst }]
 */
export function billAmounts ({ lines, billDiscount, interstate, estimate }) {
  const rows = lines.map(l => {
    const pieces = Number(l.pieces) || 0
    const list = l.piecesTotal ? roundHalfUp((toPaise(l.price) * pieces) / l.piecesTotal) : 0
    const listRate = pieces ? roundHalfUp(list / pieces) : 0
    const rateP = l.rate === null || l.rate === undefined || l.rate === '' ? null : toPaise(l.rate)
    const overridden = rateP !== null && !Number.isNaN(rateP) && rateP !== listRate
    const amount = overridden ? rateP * pieces : list
    const discBp = Math.round(Number(l.discount || 0) * 100)
    const discount = roundHalfUp((amount * discBp) / 10000)
    return { list, listRate, overridden, amount, discount, net: amount - discount, gstBp: estimate ? 0 : Math.round(Number(l.gst || 0) * 100) }
  })
  const netTotal = rows.reduce((s, r) => s + r.net, 0)
  let bill = toPaise(billDiscount)
  if (Number.isNaN(bill) || bill < 0) bill = 0
  let remaining = bill
  let last = -1
  rows.forEach((r, i) => { if (r.net > 0) last = i })
  const t = { gross: 0, lineDiscount: 0, taxable: 0, cgst: 0, sgst: 0, igst: 0 }
  rows.forEach((r, i) => {
    let share = i === last ? remaining : (netTotal ? roundHalfUp((bill * r.net) / netTotal) : 0)
    share = Math.min(share, remaining)
    remaining -= share
    r.share = share
    r.taxable = r.net - share
    const tax = roundHalfUp((r.taxable * r.gstBp) / 10000)
    r.cgst = interstate ? 0 : roundHalfUp(tax / 2)
    r.sgst = interstate ? 0 : tax - r.cgst
    r.igst = interstate ? tax : 0
    r.tax = tax
    r.total = r.taxable + tax
    t.gross += r.amount
    t.lineDiscount += r.discount
    t.taxable += r.taxable
    t.cgst += r.cgst
    t.sgst += r.sgst
    t.igst += r.igst
  })
  const exact = t.taxable + t.cgst + t.sgst + t.igst
  const total = roundHalfUp(exact / 100) * 100
  const discountPct = t.gross ? Math.round(((t.lineDiscount + bill) * 10000) / t.gross) / 100 : 0
  return { rows, ...t, tax: t.cgst + t.sgst + t.igst, roundOff: total - exact, total, billDiscount: bill,
    billTooBig: bill > netTotal, discountPct }
}
