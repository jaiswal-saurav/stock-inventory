/** Helpers shared by the expenses and cash book screens. */
import { api } from '@/boot/axios'

export const SOURCE = {
  receipt: ['Receipt', 'success'],
  receipt_reversal: ['Receipt reversed', 'danger'],
  refund: ['Refund', 'info'],
  supplier_payment: ['Supplier payment', 'warning'],
  supplier_payment_reversal: ['Supplier payment reversed', 'danger'],
  agent_payment: ['Agent commission paid', 'warning'],
  agent_payment_reversal: ['Agent payment reversed', 'danger'],
  expense: ['Expense', 'brand'],
  expense_reversal: ['Expense reversed', 'danger'],
  transfer: ['Bank transfer', 'neutral'],
  transfer_reversal: ['Transfer reversed', 'danger']
}

/** Upload a bill photo / PDF to an expense. Returns the updated expense. */
export async function uploadAttachment (expenseId, file) {
  const body = new FormData()
  body.append('file', file)
  const { data } = await api.post(`/expenses/${expenseId}/attachment`, body, { headers: { 'Content-Type': 'multipart/form-data' } })
  return data.data
}
