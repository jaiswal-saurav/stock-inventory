/** Labels and helpers shared by the customer-money screens (receipts, outstanding, returns, cash). */
import { api, notifyError, withIdempotency } from '@/boot/axios'
import { formatDate, formatINR } from '@/utils/format'

export { whatsappLink } from '@/pages/sales/sales'

/** Today in the business time zone, as YYYY-MM-DD. */
export function today () {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
}

export const CUSTOMER_ENTRY = {
  opening: ['Opening', 'info'],
  invoice: ['Bill', 'warning'],
  invoice_cancel: ['Bill cancelled', 'neutral'],
  payment: ['Receipt', 'success'],
  payment_reversal: ['Receipt reversed', 'danger'],
  credit_note: ['Credit note', 'brand'],
  refund: ['Refund', 'info']
}

export const RETURN_STATUS = {
  draft: ['Draft', 'warning'],
  approved: ['Approved', 'success'],
  cancelled: ['Cancelled', 'neutral']
}

export const RETURN_CONDITION = {
  pending: ['Not inspected', 'warning'],
  good: ['Good: back to stock', 'success'],
  damaged: ['Damaged', 'danger'],
  supplier_return: ['Return to supplier', 'brand']
}

export const BILL_STATUS = {
  unpaid: ['Unpaid', 'danger'],
  partly_paid: ['Partly paid', 'warning'],
  paid: ['Paid', 'success']
}

/** Friendly WhatsApp reminder of what a customer owes. */
export function reminderText ({ business, customer, balance, overdue, openBills = [] }) {
  const lines = [`Namaste ${customer},`, '', `This is a reminder from ${business}. Your balance with us is ${formatINR(balance)}.`]
  if (Number(overdue) > 0) lines.push(`Of this, ${formatINR(overdue)} is past its due date.`)
  if (openBills.length) {
    lines.push('', 'Bills due:')
    openBills.slice(0, 10).forEach(b => lines.push(`• ${b.number} dated ${formatDate(b.entry_date)}: ${formatINR(b.outstanding)}` +
      (b.overdue_days ? ` (${b.overdue_days} days overdue)` : ` (due ${formatDate(b.due_date)})`)))
    if (openBills.length > 10) lines.push(`…and ${openBills.length - 10} more`)
  }
  lines.push('', 'Kindly arrange the payment at the earliest. Thank you.')
  return lines.join('\n')
}

/** Ask for a reason and reverse a receipt. Shared by the dialog and the lists. */
export function reverseReceipt (vm, row, done) {
  const key = crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
  vm.$q.dialog({
    title: `Reverse receipt ${row.number}?`,
    message: `${formatINR(row.amount)} from ${row.customer.name} will be added back to what they owe, dated today. Give a reason:`,
    prompt: { model: '', type: 'text', outlined: true, dense: true, isValid: v => v.trim().length >= 3 },
    class: 'si-dialog',
    cancel: { flat: true, noCaps: true, label: 'Cancel', color: 'grey-8' },
    ok: { unelevated: true, noCaps: true, label: 'Reverse receipt', color: 'negative' }
  }).onOk(async reason => {
    try {
      await api.post(`/payments/${row.id}/reverse`, { reason: reason.trim() }, withIdempotency({}, key))
      vm.$q.notify({ type: 'positive', message: `Receipt ${row.number} reversed` })
      done()
    } catch (err) { notifyError(err) }
  })
}
