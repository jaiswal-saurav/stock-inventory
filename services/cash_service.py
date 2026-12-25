"""Cash book: cash in hand worked out from every cash entry, day close and the day lock.

Cash in hand is never stored. For a day D:

  opening(D)  = business opening cash
                + every cash movement dated from the cash start date up to D-1
                + the difference (counted - expected) of every day closed before D
  expected(D) = opening(D) + cash in on D - cash out on D

A cash movement is anything posted with a payment method of kind 'cash' (receipts, refunds,
supplier payments, expenses, other income, and their reversals on the reversal date) plus
bank deposits (out) and withdrawals (in).

Day lock: the cash book is closed up to the latest closed day. Any cash entry dated on or before
it is refused, so no closed day's figures can change (a cash entry on an earlier, skipped day would
change the opening of every later day). Days before the latest closed day can't be closed either,
and only the latest closed day can be reopened: the owner reopens backwards, one day at a time. Writers take a shared lock on the business settings row and the
close takes an exclusive one, so a receipt and a close can't pass each other.
"""
from datetime import date as date_type, timedelta
from decimal import Decimal

from sqlalchemy import func, literal, union_all

from models import (
    Agent, AgentPayment, BusinessSettings, CashTransfer, CustomerPayment, CustomerRefund, DayClose, Expense, ExpenseCategory, PaymentMethod,
    Supplier, SupplierLedgerEntry, SupplierPayment, Customer, db, utcnow,
)
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def _q(value):
    return Decimal(value or 0).quantize(CENT)


def fmt_date(d):
    return d.strftime("%d %b %Y")


# --- day lock ---------------------------------------------------------------------------

def _settings(business_id, lock=None):
    stmt = db.select(BusinessSettings).where(BusinessSettings.business_id == business_id)
    if lock == "share":
        stmt = stmt.with_for_update(read=True)
    elif lock == "update":
        stmt = stmt.with_for_update()
    return db.session.execute(stmt.execution_options(populate_existing=True)).scalar_one()


def closed_day(business_id, day):
    return db.session.execute(DayClose.for_business(business_id).where(
        DayClose.close_date == day, DayClose.status == "closed")).scalar_one_or_none()


def latest_closed_day(business_id):
    """The cash book is closed up to this date (None when no day is closed)."""
    return db.session.execute(db.select(func.max(DayClose.close_date)).where(
        DayClose.business_id == business_id, DayClose.status == "closed")).scalar_one()


def ensure_day_open(business_id, day, method=None):
    """Refuse a cash entry dated on or before the latest closed day. Non-cash methods are not affected."""
    if method is not None and method.kind != "cash":
        return
    _settings(business_id, lock="share")
    until = latest_closed_day(business_id)
    if until is None or day > until:
        return
    details = {"date": day.isoformat(), "closed_until": until.isoformat()}
    if day == until or closed_day(business_id, day) is not None:
        raise Conflict(f"The cash book for {fmt_date(day)} is closed. Ask the owner to reopen it.",
                       details=details, code="day_closed")
    raise Conflict(f"The cash book is closed up to {fmt_date(until)}, so a cash entry can't be dated "
                   f"{fmt_date(day)}. Date it after {fmt_date(until)}, or ask the owner to reopen the closed days "
                   f"after it, starting with {fmt_date(until)}.", details=details, code="day_closed")


# --- movements --------------------------------------------------------------------------

def _cash(model_method_id):
    return db.select(PaymentMethod.id).where(PaymentMethod.id == model_method_id, PaymentMethod.kind == "cash") \
        .correlate_except(PaymentMethod).exists()


def movements_select(business_id):
    """UNION of every cash movement: entry_date, source, reference_type, reference_id, reference_no,
    party, description, cash_in, cash_out, created_at."""
    z = literal(ZERO)

    def cols(date_col, source, ref_type, ref_id, ref_no, party, desc, cash_in, cash_out, created):
        return [date_col.label("entry_date"), literal(source).label("source"), literal(ref_type).label("reference_type"),
                ref_id.label("reference_id"), ref_no.label("reference_no"), party.label("party"),
                desc.label("description"), cash_in.label("cash_in"), cash_out.label("cash_out"),
                created.label("created_at")]

    cp, b = CustomerPayment, business_id
    receipts = db.select(*cols(cp.payment_date, "receipt", "customer_payment", cp.id, cp.number, Customer.name,
                               func.coalesce(cp.reference_no, literal("")), cp.amount, z, cp.created_at)) \
        .join(Customer, Customer.id == cp.customer_id).where(cp.business_id == b, _cash(cp.payment_method_id))
    receipt_rev = db.select(*cols(cp.reversal_date, "receipt_reversal", "customer_payment", cp.id, cp.number,
                                  Customer.name, func.coalesce(cp.reversal_reason, literal("")), z, cp.amount,
                                  cp.reversed_at)) \
        .join(Customer, Customer.id == cp.customer_id) \
        .where(cp.business_id == b, cp.status == "reversed", _cash(cp.payment_method_id))
    rf = CustomerRefund
    refunds = db.select(*cols(rf.refund_date, "refund", "customer_refund", rf.id, rf.number, Customer.name,
                              func.coalesce(rf.notes, literal("")), z, rf.amount, rf.created_at)) \
        .join(Customer, Customer.id == rf.customer_id).where(rf.business_id == b, _cash(rf.payment_method_id))
    sp = SupplierPayment
    sup = db.select(*cols(sp.payment_date, "supplier_payment", "supplier_payment", sp.id, sp.number, Supplier.name,
                          func.coalesce(sp.reference_no, literal("")), z, sp.amount, sp.created_at)) \
        .join(Supplier, Supplier.id == sp.supplier_id).where(sp.business_id == b, _cash(sp.payment_method_id))
    sle = SupplierLedgerEntry
    sup_rev = db.select(*cols(sle.entry_date, "supplier_payment_reversal", "supplier_payment", sp.id, sp.number,
                              Supplier.name, func.coalesce(sp.reversal_reason, literal("")), sp.amount, z,
                              sle.created_at)) \
        .join(sp, (sle.reference_type == "supplier_payment") & (sp.id == sle.reference_id)) \
        .join(Supplier, Supplier.id == sp.supplier_id) \
        .where(sle.business_id == b, sle.entry_type == "payment_reversal", _cash(sp.payment_method_id))
    ap = AgentPayment
    agent_pay = db.select(*cols(ap.payment_date, "agent_payment", "agent_payment", ap.id, ap.number, Agent.name,
                                func.coalesce(ap.reference_no, literal("")), z, ap.amount, ap.created_at)) \
        .join(Agent, Agent.id == ap.agent_id).where(ap.business_id == b, _cash(ap.payment_method_id))
    agent_rev = db.select(*cols(ap.reversal_date, "agent_payment_reversal", "agent_payment", ap.id, ap.number,
                                Agent.name, func.coalesce(ap.reversal_reason, literal("")), ap.amount, z,
                                ap.reversed_at)) \
        .join(Agent, Agent.id == ap.agent_id) \
        .where(ap.business_id == b, ap.status == "reversed", _cash(ap.payment_method_id))
    ex = Expense
    is_income = ex.kind == "income"
    expenses = db.select(*cols(ex.entry_date, "expense", "expense", ex.id, ex.number,
                               func.coalesce(ex.party_name, literal("")), ExpenseCategory.name,
                               db.case((is_income, ex.amount), else_=z), db.case((is_income, z), else_=ex.amount),
                               ex.created_at)) \
        .join(ExpenseCategory, ExpenseCategory.id == ex.category_id) \
        .where(ex.business_id == b, _cash(ex.payment_method_id))
    expense_rev = db.select(*cols(ex.reversal_date, "expense_reversal", "expense", ex.id, ex.number,
                                  func.coalesce(ex.party_name, literal("")), ExpenseCategory.name,
                                  db.case((is_income, z), else_=ex.amount), db.case((is_income, ex.amount), else_=z),
                                  ex.reversed_at)) \
        .join(ExpenseCategory, ExpenseCategory.id == ex.category_id) \
        .where(ex.business_id == b, ex.status == "reversed", _cash(ex.payment_method_id))
    ct = CashTransfer
    deposit = ct.kind == "deposit"
    transfers = db.select(*cols(ct.transfer_date, "transfer", "cash_transfer", ct.id, ct.number, literal("Bank"),
                                ct.kind, db.case((deposit, z), else_=ct.amount), db.case((deposit, ct.amount), else_=z),
                                ct.created_at)).where(ct.business_id == b)
    transfer_rev = db.select(*cols(ct.reversal_date, "transfer_reversal", "cash_transfer", ct.id, ct.number,
                                   literal("Bank"), ct.kind, db.case((deposit, ct.amount), else_=z),
                                   db.case((deposit, z), else_=ct.amount), ct.reversed_at)) \
        .where(ct.business_id == b, ct.status == "reversed")
    return union_all(receipts, receipt_rev, refunds, sup, sup_rev, agent_pay, agent_rev, expenses, expense_rev, transfers,
                     transfer_rev).subquery()


def _start(settings):
    return settings.cash_start_date or date_type(2000, 1, 1)


def opening_cash(business_id, day, settings=None):
    settings = settings or _settings(business_id)
    start = _start(settings)
    if day <= start:
        return _q(settings.opening_cash)
    sq = movements_select(business_id)
    moved = db.session.execute(db.select(func.coalesce(func.sum(sq.c.cash_in - sq.c.cash_out), 0))
                               .where(sq.c.entry_date >= start, sq.c.entry_date < day)).scalar_one()
    diffs = db.session.execute(db.select(func.coalesce(func.sum(DayClose.difference), 0)).where(
        DayClose.business_id == business_id, DayClose.status == "closed",
        DayClose.close_date >= start, DayClose.close_date < day)).scalar_one()
    return _q(settings.opening_cash) + _q(moved) + _q(diffs)


def day_totals(business_id, day):
    sq = movements_select(business_id)
    cash_in, cash_out = db.session.execute(
        db.select(func.coalesce(func.sum(sq.c.cash_in), 0), func.coalesce(func.sum(sq.c.cash_out), 0))
        .where(sq.c.entry_date == day)).one()
    return _q(cash_in), _q(cash_out)


def cash_in_hand(business_id, day=None):
    """Expected cash at the end of `day` (default today), before any count."""
    day = day or business_today(business_id)
    settings = _settings(business_id)
    if day < _start(settings):
        return _q(settings.opening_cash)
    cash_in, cash_out = day_totals(business_id, day)
    close = closed_day(business_id, day)
    return opening_cash(business_id, day, settings) + cash_in - cash_out + (close.difference if close else ZERO)


def serialize_close(c):
    return {"id": c.id, "close_date": _iso(c.close_date), "status": c.status, "opening_cash": c.opening_cash,
            "cash_in": c.cash_in, "cash_out": c.cash_out, "expected_cash": c.expected_cash,
            "counted_cash": c.counted_cash, "difference": c.difference, "note": c.note,
            "closed_at": _iso(c.created_at), "closed_by": c.closed_by.full_name if c.closed_by else None,
            "reopened_at": _iso(c.reopened_at), "reopened_by": c.reopened_by.full_name if c.reopened_by else None,
            "reopen_reason": c.reopen_reason}


def _collections(business_id, day):
    """Receipts and payments-out on `day` by payment method (all kinds): cash vs online."""
    cp = CustomerPayment
    rows = db.session.execute(
        db.select(PaymentMethod.id, PaymentMethod.name, PaymentMethod.kind, func.count(cp.id), func.sum(cp.amount))
        .join(cp, cp.payment_method_id == PaymentMethod.id)
        .where(cp.business_id == business_id, cp.payment_date == day, cp.status == "posted")
        .group_by(PaymentMethod.id).order_by(PaymentMethod.sort_order, PaymentMethod.name)).all()
    return [{"payment_method_id": r[0], "name": r[1], "kind": r[2], "count": r[3], "amount": _q(r[4])} for r in rows]


def cash_book(business_id, day):
    settings = _settings(business_id)
    sq = movements_select(business_id)
    rows = db.session.execute(db.select(sq).where(sq.c.entry_date == day)
                              .order_by(sq.c.created_at, sq.c.source, sq.c.reference_id)).all()
    opening = opening_cash(business_id, day, settings)
    cash_in = sum((_q(r.cash_in) for r in rows), ZERO)
    cash_out = sum((_q(r.cash_out) for r in rows), ZERO)
    close = closed_day(business_id, day)
    history = db.session.execute(DayClose.for_business(business_id).where(DayClose.close_date == day)
                                 .order_by(DayClose.id)).scalars().all()
    collections = _collections(business_id, day)
    return {
        "date": day.isoformat(), "cash_start_date": _iso(settings.cash_start_date),
        "before_start": day < _start(settings),
        "opening_cash": opening, "cash_in": cash_in, "cash_out": cash_out,
        "expected_cash": opening + cash_in - cash_out,
        "closing_cash": (close.counted_cash if close else opening + cash_in - cash_out),
        "is_closed": close is not None, "close": serialize_close(close) if close else None,
        "closed_until": _iso(latest_closed_day(business_id)),
        "history": [serialize_close(c) for c in history],
        "entries": [{"source": r.source, "reference_type": r.reference_type, "reference_id": r.reference_id,
                     "reference_no": r.reference_no, "party": r.party or None, "description": r.description or None,
                     "cash_in": _q(r.cash_in), "cash_out": _q(r.cash_out), "created_at": _iso(r.created_at)}
                    for r in rows],
        "collections": collections,
        "collections_cash": sum((c["amount"] for c in collections if c["kind"] == "cash"), ZERO),
        "collections_other": sum((c["amount"] for c in collections if c["kind"] != "cash"), ZERO),
    }


def close_day(business_id, actor, day, counted_cash, note=None):
    if day > business_today(business_id):
        raise ValidationError("You can't close a day that hasn't happened yet.", {"date": "In the future"})
    settings = _settings(business_id, lock="update")
    if day < _start(settings):
        raise BusinessRuleError("This day is before the cash book start date.")
    if closed_day(business_id, day) is not None:
        raise Conflict(f"{fmt_date(day)} is already closed.", code="already_closed")
    until = latest_closed_day(business_id)
    if until is not None and day < until:
        # Its difference would change the opening of the later, closed days.
        raise Conflict(f"The cash book is closed up to {fmt_date(until)}. An earlier day can't be closed after it.",
                       details={"closed_until": until.isoformat()}, code="closed_later")
    opening = opening_cash(business_id, day, settings)
    cash_in, cash_out = day_totals(business_id, day)
    expected = opening + cash_in - cash_out
    if counted_cash != expected and not note:
        raise ValidationError(f"The count differs from the expected ₹{expected:,.2f}. Add a note explaining it.",
                              {"note": "Required when the count differs"}, code="note_required")
    close = DayClose(business_id=business_id, close_date=day, opening_cash=opening, cash_in=cash_in,
                     cash_out=cash_out, expected_cash=expected, counted_cash=counted_cash,
                     difference=counted_cash - expected, note=note, status="closed", closed_by_id=actor.id)
    db.session.add(close)
    db.session.flush()
    audit.record("cashbook.day_closed", entity_type="day_close", entity_id=close.id,
                 details={"date": day.isoformat(), "expected": str(expected), "counted": str(counted_cash),
                          "difference": str(close.difference)})
    return close


def reopen_day(business_id, actor, day, reason):
    _settings(business_id, lock="update")
    close = closed_day(business_id, day)
    if close is None:
        raise Conflict(f"{fmt_date(day)} is not closed.", code="not_closed")
    until = latest_closed_day(business_id)
    if until > day:
        raise Conflict(f"Reopen {fmt_date(until)} first: days are reopened from the latest closed day backwards.",
                       details={"closed_until": until.isoformat()}, code="reopen_later_first")
    close.status = "reopened"
    close.reopened_at, close.reopened_by_id, close.reopen_reason = utcnow(), actor.id, reason
    db.session.flush()
    audit.record("cashbook.day_reopened", entity_type="day_close", entity_id=close.id,
                 details={"date": day.isoformat(), "reason": reason})
    return close


def recent_closes(business_id, limit=10):
    return db.session.execute(DayClose.for_business(business_id).order_by(DayClose.close_date.desc(), DayClose.id.desc())
                              .limit(limit)).scalars().all()


def last_unclosed_day(business_id):
    """The latest day before today with cash entries and no close (shown as a reminder).
    Only days after the latest closed day count: earlier ones can no longer be closed."""
    today = business_today(business_id)
    since = today - timedelta(days=31)
    until = latest_closed_day(business_id)
    if until is not None and until >= since:
        since = until + timedelta(days=1)
    sq = movements_select(business_id)
    value = db.session.execute(db.select(func.max(sq.c.entry_date)).where(
        sq.c.entry_date < today, sq.c.entry_date >= since)).scalar_one()
    return value


# --- cash <-> bank transfers --------------------------------------------------------------

def serialize_transfer(t):
    return {"id": t.id, "number": t.number, "kind": t.kind, "transfer_date": _iso(t.transfer_date),
            "amount": t.amount, "reference_no": t.reference_no, "notes": t.notes, "status": t.status,
            "created_at": _iso(t.created_at), "created_by": t.created_by.full_name if t.created_by else None,
            "reversal_date": _iso(t.reversal_date), "reversal_reason": t.reversal_reason}


def get_transfer(business_id, transfer_id, for_update=False):
    stmt = CashTransfer.for_business(business_id).where(CashTransfer.id == transfer_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update()
    t = db.session.execute(stmt).scalar_one_or_none()
    if t is None:
        raise NotFound("Transfer not found.")
    return t


def create_transfer(business_id, actor, data):
    ensure_day_open(business_id, data["transfer_date"])
    if data["kind"] == "deposit":
        available = cash_in_hand(business_id, data["transfer_date"])
        if data["amount"] > available:
            raise BusinessRuleError(f"Only ₹{available:,.2f} cash is expected in hand on that day.",
                                    details={"cash_in_hand": str(available)}, code="not_enough_cash")
    t = CashTransfer(business_id=business_id, number=next_number(business_id, "cash_transfer"), kind=data["kind"],
                     transfer_date=data["transfer_date"], amount=data["amount"], reference_no=data.get("reference_no"),
                     notes=data.get("notes"), status="posted", created_by_id=actor.id)
    db.session.add(t)
    db.session.flush()
    audit.record("cash_transfer.created", entity_type="cash_transfer", entity_id=t.id,
                 details={"number": t.number, "kind": t.kind, "amount": str(t.amount)})
    return t


def reverse_transfer(business_id, actor, transfer_id, reason):
    t = get_transfer(business_id, transfer_id, for_update=True)
    if t.status == "reversed":
        raise Conflict("This entry was already reversed.", code="already_reversed")
    today = business_today(business_id)
    ensure_day_open(business_id, today)
    t.status, t.reversed_at, t.reversal_date = "reversed", utcnow(), today
    t.reversed_by_id, t.reversal_reason = actor.id, reason
    db.session.flush()
    audit.record("cash_transfer.reversed", entity_type="cash_transfer", entity_id=t.id,
                 details={"number": t.number, "reason": reason})
    return t
