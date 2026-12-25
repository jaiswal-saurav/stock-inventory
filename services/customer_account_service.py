"""Customer accounts: ledger (receivable), receipts, bill-wise allocation, refunds, credit limit.

Same allocation engine as the supplier side (services.supplier_account_service), signs turned round:
bills are debit entries (confirmed bill, opening amount owed, refund paid out); credits are
credit entries (receipt, credit note, opening advance, cancelled bill). After every change the
service keeps, per customer: no open bill while an unallocated credit exists, matching oldest
bill first unless the user chose bills. A cancelled bill's own cancel entry is allocated to it
in full, so it never becomes an advance.

Editing a confirmed bill (decision Q18, same number): the bill's ledger entry is closed by an
`invoice_revision` credit of the same amount and a new `invoice` entry is posted for the new total;
money that was on the old entry moves to the new one first. Only the latest `invoice` entry of a
bill is live (invoice_entry, bills, amount paid).
"""
from decimal import Decimal

from sqlalchemy import func

from models import (
    Customer, CustomerAllocation, CustomerLedgerEntry, CustomerPayment, CustomerRefund, GoodsReturn, Invoice,
    PaymentMethod, db, utcnow,
)
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError
from utils.india import rupees_in_words

from . import audit, cash_service
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
BILL_TYPES = ("invoice", "opening", "refund")                         # debit entries that get settled
CREDIT_TYPES = ("payment", "credit_note", "opening", "invoice_cancel", "invoice_revision")  # entries that settle them


def _q(value):
    return Decimal(value or 0).quantize(CENT)


# --- allocation engine ------------------------------------------------------------------

def _allocated(column):
    return (db.select(func.coalesce(func.sum(CustomerAllocation.amount), 0))
            .where(column == CustomerLedgerEntry.id, CustomerAllocation.voided_at.is_(None))
            .correlate(CustomerLedgerEntry).scalar_subquery())


def _superseded(e):
    """True for an invoice entry replaced by a later one of the same bill (the bill was edited)."""
    later = db.aliased(CustomerLedgerEntry)
    return (db.select(later.id).where(later.reference_type == "invoice", later.reference_id == e.reference_id,
                                      later.entry_type == "invoice", later.id > e.id)
            .correlate(e).exists())


def bills_select(business_id, customer_id=None):
    """Bills with paid and outstanding amounts and the due date (an edited bill appears once, as it is now)."""
    paid = _allocated(CustomerAllocation.bill_entry_id)
    e = CustomerLedgerEntry
    stmt = (db.select(e.id, e.customer_id, e.entry_date, e.due_date, e.entry_type, e.reference_type, e.reference_id,
                      e.reference_no, e.debit.label("amount"), paid.label("paid"), (e.debit - paid).label("outstanding"),
                      Customer.name.label("customer_name"))
            .join(Customer, Customer.id == e.customer_id)
            .where(e.business_id == business_id, e.entry_type.in_(BILL_TYPES), e.debit > 0,
                   ~((e.entry_type == "invoice") & _superseded(e))))
    if customer_id is not None:
        stmt = stmt.where(e.customer_id == customer_id)
    return stmt


def _credits_select(business_id, customer_id):
    used = _allocated(CustomerAllocation.credit_entry_id)
    e = CustomerLedgerEntry
    reversed_payment = (db.select(CustomerPayment.id).where(
        CustomerPayment.id == e.reference_id, CustomerPayment.status == "reversed").correlate(e).exists())
    return (db.select(e.id, e.entry_type, e.reference_no, e.entry_date, (e.credit - used).label("unallocated"))
            .where(e.business_id == business_id, e.customer_id == customer_id, e.entry_type.in_(CREDIT_TYPES),
                   e.credit > 0, ~((e.entry_type == "payment") & reversed_payment)))


def lock_customer(business_id, customer_id):
    """Serialise all money work per customer."""
    row = db.session.execute(db.select(Customer).where(Customer.business_id == business_id, Customer.id == customer_id)
                             .execution_options(populate_existing=True).with_for_update()).scalar_one_or_none()
    if row is None:
        raise NotFound("Customer not found.")
    return row


def _open_bills(business_id, customer_id):
    sq = bills_select(business_id, customer_id).subquery()
    return db.session.execute(db.select(sq.c.id, sq.c.outstanding).where(sq.c.outstanding > 0)
                              .order_by(func.coalesce(sq.c.due_date, sq.c.entry_date), sq.c.entry_date, sq.c.id)).all()


def _open_credits(business_id, customer_id):
    sq = _credits_select(business_id, customer_id).subquery()
    return db.session.execute(db.select(sq.c.id, sq.c.unallocated).where(sq.c.unallocated > 0)
                              .order_by(sq.c.entry_date, sq.c.id)).all()


def _add_allocation(business_id, customer_id, bill_id, credit_id, amount, actor, is_auto):
    db.session.add(CustomerAllocation(business_id=business_id, customer_id=customer_id, bill_entry_id=bill_id,
                                      credit_entry_id=credit_id, amount=amount, is_auto=is_auto,
                                      created_by_id=actor.id if actor else None))
    db.session.flush()


def outstanding_of(bill_entry_id):
    paid = db.session.execute(db.select(func.coalesce(func.sum(CustomerAllocation.amount), 0)).where(
        CustomerAllocation.bill_entry_id == bill_entry_id, CustomerAllocation.voided_at.is_(None))).scalar_one()
    return _q(db.session.get(CustomerLedgerEntry, bill_entry_id).debit) - _q(paid)


def unallocated_of(credit_entry_id):
    used = db.session.execute(db.select(func.coalesce(func.sum(CustomerAllocation.amount), 0)).where(
        CustomerAllocation.credit_entry_id == credit_entry_id, CustomerAllocation.voided_at.is_(None))).scalar_one()
    return _q(db.session.get(CustomerLedgerEntry, credit_entry_id).credit) - _q(used)


def allocate_to_bills(business_id, customer_id, credit_entry, allocations, actor, is_auto=False):
    """Apply a new credit to chosen bills: [{bill_id, amount}] (bill_id = ledger entry id)."""
    open_bills = {bill_id: outstanding for bill_id, outstanding in _open_bills(business_id, customer_id)}
    total, seen = ZERO, set()
    for i, item in enumerate(allocations):
        bill_id, amount = item["bill_id"], Decimal(item["amount"]).quantize(CENT)
        if bill_id in seen:
            raise ValidationError("Each bill can appear once.", {f"allocations.{i}.bill_id": "Duplicate bill"})
        seen.add(bill_id)
        if bill_id not in open_bills:
            raise ValidationError("That bill is not open for this customer.",
                                  {f"allocations.{i}.bill_id": "Not an open bill"})
        if amount <= 0 or amount > open_bills[bill_id]:
            raise ValidationError(f"Enter up to {open_bills[bill_id]} for this bill.",
                                  {f"allocations.{i}.amount": f"At most {open_bills[bill_id]}"})
        total += amount
    if total > credit_entry.credit:
        raise ValidationError("The bills add up to more than the payment.", {"allocations": "More than the amount"})
    for item in allocations:
        _add_allocation(business_id, customer_id, item["bill_id"], credit_entry.id,
                        Decimal(item["amount"]).quantize(CENT), actor, is_auto=is_auto)


def _apply_credit_to_bill(business_id, customer_id, credit_id, bill_id, actor, limit=None):
    """Put as much of a credit as fits on one bill. Returns the amount applied."""
    amount = min(unallocated_of(credit_id), outstanding_of(bill_id))
    if limit is not None:
        amount = min(amount, limit)
    if amount > 0:
        _add_allocation(business_id, customer_id, bill_id, credit_id, amount, actor, is_auto=True)
    return amount


def auto_apply(business_id, customer_id, actor=None):
    """Match unallocated credits to open bills, oldest due first, until one side runs out."""
    bills = [[bill_id, Decimal(out)] for bill_id, out in _open_bills(business_id, customer_id)]
    if not bills:
        return
    credits = [[cid, Decimal(left)] for cid, left in _open_credits(business_id, customer_id)]
    bi = ci = 0
    while bi < len(bills) and ci < len(credits):
        amount = min(bills[bi][1], credits[ci][1])
        _add_allocation(business_id, customer_id, bills[bi][0], credits[ci][0], amount, actor, is_auto=True)
        bills[bi][1] -= amount
        credits[ci][1] -= amount
        bi += bills[bi][1] == 0
        ci += credits[ci][1] == 0


def _void(where):
    db.session.execute(db.update(CustomerAllocation).where(where, CustomerAllocation.voided_at.is_(None))
                       .values(voided_at=utcnow()).execution_options(synchronize_session=False))


def unallocated_total(business_id, customer_id):
    sq = _credits_select(business_id, customer_id).subquery()
    return _q(db.session.execute(db.select(func.coalesce(func.sum(sq.c.unallocated), 0))).scalar_one())


def refresh_invoice_payments(business_id, customer_id):
    """Copy settled amounts onto the customer's bills (amount_paid, payment_status)."""
    e = CustomerLedgerEntry
    latest = (db.select(func.max(e.id)).where(e.reference_type == "invoice", e.entry_type == "invoice",
                                             e.reference_id == Invoice.id)
              .correlate(Invoice).scalar_subquery())
    settled = (db.select(func.coalesce(func.sum(CustomerAllocation.amount), 0))
               .where(CustomerAllocation.bill_entry_id == latest, CustomerAllocation.voided_at.is_(None))
               .correlate(Invoice).scalar_subquery())
    open_bills = Invoice.order_status.in_(("confirmed", "processing", "completed"))
    db.session.execute(db.update(Invoice).where(Invoice.business_id == business_id, Invoice.customer_id == customer_id,
                                                open_bills)
                       .values(amount_paid=settled,
                               payment_status=db.case((settled >= Invoice.total, "paid"),
                                                      (settled > 0, "partially_paid"), else_="unpaid"))
                       .execution_options(synchronize_session=False))
    db.session.execute(db.update(Invoice).where(Invoice.business_id == business_id, Invoice.customer_id == customer_id,
                                                Invoice.order_status == "cancelled")
                       .values(amount_paid=ZERO, payment_status="unpaid")
                       .execution_options(synchronize_session=False))
    db.session.flush()
    for inv in db.session.identity_map.values():
        if isinstance(inv, Invoice) and inv.customer_id == customer_id:
            db.session.refresh(inv, ["amount_paid", "payment_status"])


def settle(business_id, customer_id, actor=None):
    auto_apply(business_id, customer_id, actor)
    refresh_invoice_payments(business_id, customer_id)


# --- ledger postings from other modules --------------------------------------------------

def post_opening(customer, actor, entry_date):
    amount = customer.opening_balance
    if not amount:
        return
    db.session.add(CustomerLedgerEntry(
        business_id=customer.business_id, customer_id=customer.id, entry_date=entry_date, due_date=entry_date,
        entry_type="opening", reference_type="customer", reference_id=customer.id,
        debit=amount if amount > 0 else ZERO, credit=-amount if amount < 0 else ZERO,
        narration="Opening balance" if amount > 0 else "Opening advance", created_by_id=actor.id if actor else None))
    db.session.flush()


def invoice_entry(invoice):
    """The bill's live ledger entry (the latest one: an edited bill has one per version)."""
    return db.session.execute(db.select(CustomerLedgerEntry).where(
        CustomerLedgerEntry.reference_type == "invoice", CustomerLedgerEntry.reference_id == invoice.id,
        CustomerLedgerEntry.entry_type == "invoice").order_by(CustomerLedgerEntry.id.desc()).limit(1)
    ).scalar_one_or_none()


def post_invoice(invoice, actor, version=None):
    """A confirmed bill is money owed from its bill date. Any advance is used on it at once."""
    label = "Estimate" if invoice.doc_type == "estimate" else "Bill"
    suffix = f" (version {version})" if version else ""
    entry = CustomerLedgerEntry(
        business_id=invoice.business_id, customer_id=invoice.customer_id, entry_date=invoice.invoice_date,
        due_date=invoice.due_date, entry_type="invoice", reference_type="invoice", reference_id=invoice.id,
        reference_no=invoice.number, debit=invoice.total, credit=ZERO,
        narration=f"{label} {invoice.number}{suffix}", created_by_id=actor.id)
    db.session.add(entry)
    db.session.flush()
    return entry


def cancel_invoice(invoice, actor, reason, replacement=None):
    """Take a cancelled bill off the account. Money already applied to it moves to the replacement
    (amendment) first, then to other open bills oldest first, and any rest is the customer's advance."""
    bill = invoice_entry(invoice)
    if bill is None:
        return
    freed = [cid for (cid,) in db.session.execute(db.select(CustomerAllocation.credit_entry_id).where(
        CustomerAllocation.bill_entry_id == bill.id, CustomerAllocation.voided_at.is_(None))
        .order_by(CustomerAllocation.id)).all()]
    _void(CustomerAllocation.bill_entry_id == bill.id)
    cancel = CustomerLedgerEntry(
        business_id=invoice.business_id, customer_id=invoice.customer_id, entry_date=business_today(invoice.business_id),
        entry_type="invoice_cancel", reference_type="invoice", reference_id=invoice.id, reference_no=invoice.number,
        debit=ZERO, credit=bill.debit, narration=f"{invoice.number} cancelled: {reason}"[:255], created_by_id=actor.id)
    db.session.add(cancel)
    db.session.flush()
    _add_allocation(invoice.business_id, invoice.customer_id, bill.id, cancel.id, bill.debit, actor, is_auto=True)
    if replacement is not None:
        new_bill = invoice_entry(replacement)
        for cid in dict.fromkeys(freed):
            _apply_credit_to_bill(invoice.business_id, invoice.customer_id, cid, new_bill.id, actor)
    settle(invoice.business_id, invoice.customer_id, actor)


def revise_invoice(invoice, actor, reason):
    """After a confirmed bill was edited (same number): close its old ledger entry with an
    `invoice_revision` credit, post the new total, and move the money that was on the old entry to
    the new one first (when the customer is the same). The rest settles oldest bills / becomes advance.
    Caller holds the customer locks."""
    old = invoice_entry(invoice)
    freed = []
    if old is not None:
        freed = [cid for (cid,) in db.session.execute(db.select(CustomerAllocation.credit_entry_id).where(
            CustomerAllocation.bill_entry_id == old.id, CustomerAllocation.voided_at.is_(None))
            .order_by(CustomerAllocation.id)).all()]
        _void(CustomerAllocation.bill_entry_id == old.id)
        closing = CustomerLedgerEntry(
            business_id=invoice.business_id, customer_id=old.customer_id,
            entry_date=business_today(invoice.business_id), entry_type="invoice_revision",
            reference_type="invoice", reference_id=invoice.id, reference_no=invoice.number, debit=ZERO,
            credit=old.debit, narration=f"{invoice.number} edited (version {invoice.revision_no}): {reason}"[:255],
            created_by_id=actor.id)
        db.session.add(closing)
        db.session.flush()
        _add_allocation(invoice.business_id, old.customer_id, old.id, closing.id, old.debit, actor, is_auto=True)
    new = post_invoice(invoice, actor, version=invoice.revision_no)
    if old is not None and old.customer_id == invoice.customer_id:
        for cid in dict.fromkeys(freed):
            _apply_credit_to_bill(invoice.business_id, invoice.customer_id, cid, new.id, actor)
    if old is not None and old.customer_id != invoice.customer_id:
        settle(invoice.business_id, old.customer_id, actor)
    settle(invoice.business_id, invoice.customer_id, actor)
    return new


def post_credit_note(goods_return, actor):
    """A goods return's value: first off its own bill, then oldest bills, the rest is advance."""
    entry = CustomerLedgerEntry(
        business_id=goods_return.business_id, customer_id=goods_return.customer_id,
        entry_date=goods_return.credit_note_date, entry_type="credit_note", reference_type="goods_return",
        reference_id=goods_return.id, reference_no=goods_return.credit_note_no, debit=ZERO, credit=goods_return.total,
        narration=f"Credit note {goods_return.credit_note_no} for {goods_return.invoice.number} "
                  f"(return {goods_return.number})"[:255], created_by_id=actor.id)
    db.session.add(entry)
    db.session.flush()
    bill = invoice_entry(goods_return.invoice)
    if bill is not None:
        _apply_credit_to_bill(goods_return.business_id, goods_return.customer_id, entry.id, bill.id, actor)
    settle(goods_return.business_id, goods_return.customer_id, actor)
    return entry


def credit_note_entry(goods_return_id):
    return db.session.execute(db.select(CustomerLedgerEntry).where(
        CustomerLedgerEntry.reference_type == "goods_return", CustomerLedgerEntry.reference_id == goods_return_id,
        CustomerLedgerEntry.entry_type == "credit_note")).scalar_one_or_none()


# --- balances and summaries ------------------------------------------------------------

def customer_balance(business_id, customer_id):
    value = db.session.execute(
        db.select(func.coalesce(func.sum(CustomerLedgerEntry.debit - CustomerLedgerEntry.credit), 0))
        .where(CustomerLedgerEntry.business_id == business_id, CustomerLedgerEntry.customer_id == customer_id)
    ).scalar_one()
    return _q(value)


def customer_summary(business_id, customer_id):
    e = CustomerLedgerEntry
    totals = db.session.execute(db.select(
        func.coalesce(func.sum(e.debit - e.credit).filter(e.entry_type == "opening"), 0),
        func.coalesce(func.sum(e.debit).filter(e.entry_type == "invoice"), 0)
        - func.coalesce(func.sum(e.credit).filter(e.entry_type.in_(("invoice_cancel", "invoice_revision"))), 0),
        func.coalesce(func.sum(e.credit).filter(e.entry_type == "payment"), 0)
        - func.coalesce(func.sum(e.debit).filter(e.entry_type == "payment_reversal"), 0),
        func.coalesce(func.sum(e.credit).filter(e.entry_type == "credit_note"), 0),
        func.coalesce(func.sum(e.debit).filter(e.entry_type == "refund"), 0),
    ).where(e.business_id == business_id, e.customer_id == customer_id)).one()
    opening, billed, paid, credited, refunded = (_q(v) for v in totals)
    today = business_today(business_id)
    sq = bills_select(business_id, customer_id).subquery()
    due = func.coalesce(sq.c.due_date, sq.c.entry_date)
    open_count, outstanding, overdue, oldest_due = db.session.execute(
        db.select(func.count(sq.c.id), func.coalesce(func.sum(sq.c.outstanding), 0),
                  func.coalesce(func.sum(sq.c.outstanding).filter(due < today), 0), func.min(due))
        .where(sq.c.outstanding > 0)).one()
    last_payment = db.session.execute(
        db.select(CustomerPayment.payment_date, CustomerPayment.amount)
        .where(CustomerPayment.business_id == business_id, CustomerPayment.customer_id == customer_id,
               CustomerPayment.status == "posted")
        .order_by(CustomerPayment.payment_date.desc(), CustomerPayment.id.desc()).limit(1)).first()
    customer = db.session.get(Customer, customer_id)
    balance = customer_balance(business_id, customer_id)
    limit = customer.credit_limit
    return {
        "opening": opening, "billed": billed, "paid": paid, "credit_notes": credited, "refunded": refunded,
        "balance": balance, "outstanding": _q(outstanding), "advance": unallocated_total(business_id, customer_id),
        "overdue": _q(overdue), "open_bills": open_count, "oldest_due_date": _iso(oldest_due),
        "oldest_due_days": (today - oldest_due).days if oldest_due and oldest_due < today else 0,
        "credit_limit": limit,
        "credit_available": (limit - max(balance, ZERO)) if limit is not None else None,
        "last_payment": ({"date": _iso(last_payment[0]), "amount": last_payment[1]} if last_payment else None),
    }


def serialize_bill(row, today=None):
    due = row.due_date or row.entry_date
    data = {"id": row.id, "entry_date": _iso(row.entry_date), "due_date": _iso(due), "entry_type": row.entry_type,
            "invoice_id": row.reference_id if row.reference_type == "invoice" else None,
            "number": row.reference_no or ("Opening balance" if row.entry_type == "opening" else row.entry_type),
            "customer_id": row.customer_id, "customer_name": row.customer_name,
            "amount": _q(row.amount), "paid": _q(row.paid), "outstanding": _q(row.outstanding)}
    data["status"] = "paid" if data["outstanding"] == 0 else ("partly_paid" if data["paid"] > 0 else "unpaid")
    if today is not None:
        data["age_days"] = (today - row.entry_date).days
        data["overdue_days"] = (today - due).days if data["outstanding"] > 0 and due < today else 0
    return data


def ledger_statement(business_id, customer_id):
    running = func.sum(CustomerLedgerEntry.debit - CustomerLedgerEntry.credit).over(
        partition_by=CustomerLedgerEntry.customer_id,
        order_by=(CustomerLedgerEntry.entry_date, CustomerLedgerEntry.id))
    return (db.select(CustomerLedgerEntry, running.label("running_balance"))
            .where(CustomerLedgerEntry.business_id == business_id, CustomerLedgerEntry.customer_id == customer_id)
            .subquery())


def serialize_entry(row):
    return {"id": row.id, "entry_date": _iso(row.entry_date), "due_date": _iso(row.due_date),
            "entry_type": row.entry_type, "reference_type": row.reference_type, "reference_id": row.reference_id,
            "reference_no": row.reference_no, "debit": row.debit, "credit": row.credit, "narration": row.narration,
            "running_balance": _q(row.running_balance)}


def receivables_select(business_id):
    """One row per customer with money owed or held: balance, overdue, oldest due date, last receipt."""
    today = business_today(business_id)
    bills = bills_select(business_id).subquery()
    due = func.coalesce(bills.c.due_date, bills.c.entry_date)
    open_bills = (db.select(bills.c.customer_id, func.count(bills.c.id).label("open_bills"),
                            func.sum(bills.c.outstanding).filter(due < today).label("overdue"),
                            func.min(due).label("oldest_due"))
                  .where(bills.c.outstanding > 0).group_by(bills.c.customer_id).subquery())
    e = CustomerLedgerEntry
    bal = (db.select(e.customer_id, func.sum(e.debit - e.credit).label("balance"))
           .where(e.business_id == business_id).group_by(e.customer_id).subquery())
    last = (db.select(CustomerPayment.customer_id, func.max(CustomerPayment.payment_date).label("last_payment_date"))
            .where(CustomerPayment.business_id == business_id, CustomerPayment.status == "posted")
            .group_by(CustomerPayment.customer_id).subquery())
    return (db.select(Customer.id, Customer.code, Customer.name, Customer.phone, Customer.city, Customer.credit_limit,
                      bal.c.balance, func.coalesce(open_bills.c.open_bills, 0).label("open_bills"),
                      func.coalesce(open_bills.c.overdue, 0).label("overdue"), open_bills.c.oldest_due,
                      last.c.last_payment_date)
            .join(bal, bal.c.customer_id == Customer.id)
            .outerjoin(open_bills, open_bills.c.customer_id == Customer.id)
            .outerjoin(last, last.c.customer_id == Customer.id)
            .where(Customer.business_id == business_id, bal.c.balance != 0)).subquery()


def serialize_receivable(row, today):
    over_limit = row.credit_limit is not None and row.balance > row.credit_limit
    return {"customer_id": row.id, "code": row.code, "name": row.name, "phone": row.phone, "city": row.city,
            "balance": _q(row.balance), "overdue": _q(row.overdue), "open_bills": row.open_bills,
            "oldest_due_date": _iso(row.oldest_due),
            "overdue_days": (today - row.oldest_due).days if row.oldest_due and row.oldest_due < today else 0,
            "credit_limit": row.credit_limit, "over_limit": over_limit,
            "last_payment_date": _iso(row.last_payment_date)}


# --- credit limit ------------------------------------------------------------------------

def credit_check(business_id, customer, new_amount, released=ZERO):
    """What confirming a bill of `new_amount` (less `released` from a bill it replaces) does to the
    customer's credit. Returns None when there is no limit or the bill doesn't add to what is owed."""
    if customer.credit_limit is None:
        return None
    balance = customer_balance(business_id, customer.id)
    added = new_amount - released
    after = balance + added
    if added <= 0 or after <= customer.credit_limit:
        return None
    return {"credit_limit": str(customer.credit_limit), "balance": str(balance), "this_bill": str(added),
            "after": str(after), "over_by": str(after - customer.credit_limit)}


# --- receipts ----------------------------------------------------------------------------

def _method(business_id, method_id):
    method = db.session.execute(PaymentMethod.for_business(business_id).where(PaymentMethod.id == method_id)
                                ).scalar_one_or_none()
    if method is None or not method.is_active:
        raise ValidationError("Choose an active payment method.", {"payment_method_id": "Choose a valid payment method"})
    return method


def payment_entry(payment):
    return db.session.execute(db.select(CustomerLedgerEntry).where(
        CustomerLedgerEntry.reference_type == "customer_payment", CustomerLedgerEntry.reference_id == payment.id,
        CustomerLedgerEntry.entry_type == "payment")).scalar_one()


def allocations_for_entry(entry_id, side):
    other = CustomerLedgerEntry
    mine, theirs = ((CustomerAllocation.credit_entry_id, CustomerAllocation.bill_entry_id) if side == "credit"
                    else (CustomerAllocation.bill_entry_id, CustomerAllocation.credit_entry_id))
    rows = db.session.execute(
        db.select(CustomerAllocation, other.entry_type, other.reference_no, other.reference_type, other.reference_id,
                  other.entry_date)
        .join(other, other.id == theirs).where(mine == entry_id).order_by(CustomerAllocation.id)).all()
    return [{"id": a.id, "amount": a.amount, "is_auto": a.is_auto, "voided": a.voided_at is not None,
             "entry_id": getattr(a, theirs.key), "entry_type": etype,
             "reference_no": ref_no or ("Opening balance" if etype == "opening" else etype),
             "reference_type": ref_type, "reference_id": ref_id, "entry_date": _iso(edate),
             "created_at": _iso(a.created_at)}
            for a, etype, ref_no, ref_type, ref_id, edate in rows]


def serialize_payment(p):
    return {
        "id": p.id, "number": p.number, "status": p.status,
        "customer": {"id": p.customer.id, "code": p.customer.code, "name": p.customer.name, "phone": p.customer.phone},
        "customer_id": p.customer_id, "payment_date": _iso(p.payment_date), "amount": p.amount,
        "payment_method": {"id": p.payment_method.id, "name": p.payment_method.name, "kind": p.payment_method.kind},
        "reference_no": p.reference_no, "notes": p.notes, "invoice_id": p.invoice_id,
        "created_at": _iso(p.created_at), "created_by": p.created_by.full_name if p.created_by else None,
        "reversed_at": _iso(p.reversed_at), "reversal_date": _iso(p.reversal_date),
        "reversed_by": p.reversed_by.full_name if p.reversed_by else None, "reversal_reason": p.reversal_reason,
    }


def payment_detail(payment):
    data = serialize_payment(payment)
    entry = payment_entry(payment)
    allocations = allocations_for_entry(entry.id, "credit")
    data["allocations"] = allocations
    data["unallocated"] = (payment.amount - sum((a["amount"] for a in allocations if not a["voided"]), ZERO)
                           if payment.status == "posted" else ZERO)
    data["balance_after"] = customer_balance(payment.business_id, payment.customer_id)
    data["amount_in_words"] = rupees_in_words(payment.amount)
    from models import BusinessSettings
    data["print_format"] = db.session.execute(db.select(BusinessSettings.bill_print_format).where(
        BusinessSettings.business_id == payment.business_id)).scalar_one()
    return data


def get_payment(business_id, payment_id, for_update=False):
    stmt = CustomerPayment.for_business(business_id).where(CustomerPayment.id == payment_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=CustomerPayment)
    payment = db.session.execute(stmt).unique().scalar_one_or_none()
    if payment is None:
        raise NotFound("Receipt not found.")
    return payment


def create_payment(business_id, actor, data):
    """Record money received. data: customer_id, amount, payment_method_id, payment_date, reference_no,
    notes, allocations [{bill_id, amount}] or invoice_id (pay that bill first). Does not commit."""
    customer = lock_customer(business_id, data["customer_id"])
    method = _method(business_id, data["payment_method_id"])
    cash_service.ensure_day_open(business_id, data["payment_date"], method)
    invoice = None
    if data.get("invoice_id"):
        invoice = db.session.execute(Invoice.for_business(business_id).where(Invoice.id == data["invoice_id"])
                                     ).scalar_one_or_none()
        if invoice is None or invoice.customer_id != customer.id or invoice.order_status in ("draft", "cancelled"):
            raise ValidationError("That bill can't take a payment.", {"invoice_id": "Not an open bill of this customer"})
    payment = CustomerPayment(
        business_id=business_id, number=next_number(business_id, "receipt"), customer_id=customer.id, customer=customer,
        payment_method=method, payment_method_id=method.id, payment_date=data["payment_date"], amount=data["amount"],
        reference_no=data.get("reference_no"), notes=data.get("notes"), invoice_id=invoice.id if invoice else None,
        status="posted", created_by_id=actor.id)
    db.session.add(payment)
    db.session.flush()
    entry = CustomerLedgerEntry(
        business_id=business_id, customer_id=customer.id, entry_date=payment.payment_date, entry_type="payment",
        reference_type="customer_payment", reference_id=payment.id, reference_no=payment.number,
        debit=ZERO, credit=payment.amount,
        narration=(f"Receipt {payment.number} ({method.name})"
                   + (f" ref {payment.reference_no}" if payment.reference_no else ""))[:255],
        created_by_id=actor.id)
    db.session.add(entry)
    db.session.flush()
    if data.get("allocations"):
        allocate_to_bills(business_id, customer.id, entry, data["allocations"], actor)
    elif invoice is not None:
        bill = invoice_entry(invoice)
        if bill is not None:
            _apply_credit_to_bill(business_id, customer.id, entry.id, bill.id, actor)
    settle(business_id, customer.id, actor)
    audit.record("customer_payment.created", entity_type="customer_payment", entity_id=payment.id,
                 details={"number": payment.number, "customer_id": customer.id, "amount": str(payment.amount),
                          "method": method.name})
    db.session.flush()
    return payment


def reverse_payment(business_id, actor, payment_id, reason):
    payment = get_payment(business_id, payment_id, for_update=True)
    if payment.status == "reversed":
        raise Conflict("This receipt was already reversed.", code="already_reversed")
    if not reason:
        raise BusinessRuleError("Give a reason for the reversal.")
    today = business_today(business_id)
    cash_service.ensure_day_open(business_id, today, payment.payment_method)
    lock_customer(business_id, payment.customer_id)
    payment.status, payment.reversed_at, payment.reversal_date = "reversed", utcnow(), today
    payment.reversed_by_id, payment.reversal_reason = actor.id, reason
    db.session.add(CustomerLedgerEntry(
        business_id=business_id, customer_id=payment.customer_id, entry_date=today, entry_type="payment_reversal",
        reference_type="customer_payment", reference_id=payment.id, reference_no=payment.number,
        debit=payment.amount, credit=ZERO, narration=f"Reversal of {payment.number}: {reason}"[:255],
        created_by_id=actor.id))
    db.session.flush()
    _void(CustomerAllocation.credit_entry_id == payment_entry(payment).id)
    settle(business_id, payment.customer_id, actor)
    audit.record("customer_payment.reversed", entity_type="customer_payment", entity_id=payment.id,
                 details={"number": payment.number, "amount": str(payment.amount), "reason": reason})
    db.session.flush()
    return payment


# --- refunds -----------------------------------------------------------------------------

def serialize_refund(r):
    gr = db.session.get(GoodsReturn, r.goods_return_id) if r.goods_return_id else None
    return {"id": r.id, "number": r.number, "customer_id": r.customer_id,
            "customer": {"id": r.customer.id, "name": r.customer.name, "phone": r.customer.phone},
            "refund_date": _iso(r.refund_date), "amount": r.amount,
            "payment_method": {"id": r.payment_method.id, "name": r.payment_method.name, "kind": r.payment_method.kind},
            "goods_return": ({"id": gr.id, "number": gr.number, "credit_note_no": gr.credit_note_no} if gr else None),
            "reference_no": r.reference_no, "notes": r.notes, "created_at": _iso(r.created_at),
            "created_by": r.created_by.full_name if r.created_by else None}


def create_refund(business_id, actor, data):
    """Pay back customer credit. Takes the named return's credit note first, then the oldest credit."""
    customer = lock_customer(business_id, data["customer_id"])
    method = _method(business_id, data["payment_method_id"])
    cash_service.ensure_day_open(business_id, data["refund_date"], method)
    advance = unallocated_total(business_id, customer.id)
    if data["amount"] > advance:
        raise BusinessRuleError(f"{customer.name} has only ₹{advance:,.2f} credit to refund.",
                                details={"advance": str(advance)}, code="refund_exceeds_credit")
    credit_order = [cid for cid, _ in _open_credits(business_id, customer.id)]
    goods_return = None
    if data.get("goods_return_id"):
        goods_return = db.session.execute(GoodsReturn.for_business(business_id).where(
            GoodsReturn.id == data["goods_return_id"])).scalar_one_or_none()
        if goods_return is None or goods_return.customer_id != customer.id or goods_return.status != "approved":
            raise ValidationError("Choose an approved return of this customer.", {"goods_return_id": "Invalid"})
        cn = credit_note_entry(goods_return.id)
        left = unallocated_of(cn.id)
        if left <= 0:
            raise BusinessRuleError(f"The credit of {goods_return.credit_note_no} has already been used or refunded.",
                                    code="credit_note_used")
        if data["amount"] > left:
            raise BusinessRuleError(f"Only ₹{left:,.2f} of {goods_return.credit_note_no} is left to refund.",
                                    details={"available": str(left)}, code="refund_exceeds_credit")
        credit_order = [cn.id] + [c for c in credit_order if c != cn.id]
    refund = CustomerRefund(
        business_id=business_id, number=next_number(business_id, "refund"), customer_id=customer.id, customer=customer,
        refund_date=data["refund_date"], amount=data["amount"], payment_method_id=method.id, payment_method=method,
        goods_return_id=goods_return.id if goods_return else None, reference_no=data.get("reference_no"),
        notes=data.get("notes"), created_by_id=actor.id)
    db.session.add(refund)
    db.session.flush()
    bill = CustomerLedgerEntry(
        business_id=business_id, customer_id=customer.id, entry_date=refund.refund_date, due_date=refund.refund_date,
        entry_type="refund", reference_type="customer_refund", reference_id=refund.id, reference_no=refund.number,
        debit=refund.amount, credit=ZERO,
        narration=(f"Refund {refund.number} ({method.name})"
                   + (f" for {goods_return.credit_note_no}" if goods_return else ""))[:255],
        created_by_id=actor.id)
    db.session.add(bill)
    db.session.flush()
    remaining = refund.amount
    for cid in credit_order:
        if remaining <= 0:
            break
        remaining -= _apply_credit_to_bill(business_id, customer.id, cid, bill.id, actor, limit=remaining)
    settle(business_id, customer.id, actor)
    audit.record("customer_refund.created", entity_type="customer_refund", entity_id=refund.id,
                 details={"number": refund.number, "amount": str(refund.amount),
                          "goods_return": goods_return.number if goods_return else None})
    return refund


def get_refund(business_id, refund_id):
    r = db.session.execute(CustomerRefund.for_business(business_id).where(CustomerRefund.id == refund_id)
                           ).unique().scalar_one_or_none()
    if r is None:
        raise NotFound("Refund not found.")
    return r
