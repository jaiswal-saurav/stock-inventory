/** Bundle status, stock bucket, movement and adjustment labels shared by the stock screens. */
export const BUNDLE_STATUS = {
  available: ['Available', 'success'],
  partially_sold: ['Partly sold', 'info'],
  quarantined: ['Quarantined', 'warning'],
  damaged: ['Damaged', 'danger'],
  sold: ['Sold', 'neutral'],
  split: ['Split (closed)', 'brand'],
  returned: ['Returned to supplier', 'neutral'],
  written_off: ['Written off', 'danger']
}

/** Where a bundle's pieces are. [label, tone, help] */
export const BUCKETS = {
  available: ['Available', 'success', 'On the shelf, can be sold'],
  reserved: ['Reserved', 'info', 'Held for a confirmed invoice, not yet dispatched'],
  damaged: ['Damaged', 'danger', 'Set aside: torn, stained or faulty'],
  quarantined: ['Quarantined', 'warning', 'Set aside while being checked'],
  sold: ['Sold', 'neutral', 'Dispatched to customers'],
  supplier_returned: ['Returned to supplier', 'neutral', 'Sent back with a debit note'],
  written_off: ['Written off', 'danger', 'Lost or unusable'],
  split_out: ['Split off', 'brand', 'Moved into split bundles']
}

export const MOVEMENT_TYPES = {
  purchase: 'Received',
  split_out: 'Split out',
  split_in: 'Split in',
  reserve: 'Reserved',
  release: 'Reservation released',
  sale: 'Sold',
  adjust_mark_damaged: 'Marked damaged',
  adjust_quarantine: 'Quarantined',
  adjust_release: 'Released from quarantine',
  adjust_restore: 'Restored to stock',
  adjust_write_off: 'Written off',
  adjust_return_to_supplier: 'Returned to supplier',
  adjust_found: 'Found pieces'
}

/**
 * Adjustment actions. `from` lists the buckets pieces may come from (first is the default);
 * an empty list means pieces are added (found during a count).
 */
export const ADJUSTMENT_ACTIONS = {
  mark_damaged: { label: 'Mark damaged', icon: 'report', from: ['available', 'quarantined'], to: 'damaged',
    help: 'Torn, stained or faulty pieces. They leave sellable stock but stay in the shop.' },
  quarantine: { label: 'Quarantine', icon: 'pause_circle', from: ['available'], to: 'quarantined',
    help: 'Set pieces aside while you check them. Release them later if they are fine.' },
  release: { label: 'Release from quarantine', icon: 'play_circle', from: ['quarantined'], to: 'available',
    help: 'Checked and fine: back on sale.' },
  restore: { label: 'Restore to stock', icon: 'restart_alt', from: ['damaged'], to: 'available',
    help: 'Repaired or wrongly marked damaged: back on sale.' },
  write_off: { label: 'Write off', icon: 'delete_sweep', from: ['available', 'damaged', 'quarantined'], to: 'written_off',
    help: 'Lost, stolen or unusable. The pieces leave stock for good.' },
  return_to_supplier: { label: 'Return to supplier', icon: 'assignment_return', from: ['available', 'damaged', 'quarantined'], to: 'supplier_returned',
    help: 'Send pieces back. A debit note (cost + GST) is recorded in the supplier ledger.' },
  found: { label: 'Add found pieces', icon: 'add_box', from: [], to: 'available',
    help: 'Pieces found that were not in stock, e.g. during a stock count.' }
}

export const ADJUSTMENT_STATUS = {
  pending: ['Waiting for approval', 'warning'],
  approved: ['Applied', 'success'],
  rejected: ['Rejected', 'danger'],
  cancelled: ['Cancelled', 'neutral']
}

export const COUNT_STATUS = {
  open: ['In progress', 'info'],
  finished: ['Finished', 'success'],
  cancelled: ['Cancelled', 'neutral']
}

export const RESERVATION_STATUS = {
  active: ['Held', 'info'],
  released: ['Released', 'neutral'],
  consumed: ['Dispatched', 'success']
}

export function badge (map, key) {
  const [label, tone] = map[key] || [key, 'neutral']
  return { label, tone }
}
