"""Expenses and other income, cash book, day close, and cash <-> bank transfers."""
from flask import g, jsonify, request, send_file

from models import EXPENSE_KINDS, TRANSFER_KINDS, CashTransfer, Expense, ExpenseCategory, db
from services import cash_service, expense_service
from services.catalog_service import _iso
from services.clock import business_today
from utils.auth import require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate, parse_bool
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


def _not_future(value, field):
    if value > business_today(g.business_id):
        raise ValidationError("The date can't be in the future.", {field: "Can't be in the future"})


# --- categories --------------------------------------------------------------------------

@api_v1.get("/expense-categories")
@require_permission("expenses.view")
def list_expense_categories():
    stmt = ExpenseCategory.for_business(g.business_id).order_by(ExpenseCategory.kind, ExpenseCategory.name)
    if request.args.get("kind"):
        stmt = stmt.where(ExpenseCategory.kind == request.args["kind"])
    if request.args.get("is_active"):
        stmt = stmt.where(ExpenseCategory.is_active.is_(parse_bool(request.args["is_active"], "is_active")))
    return ok([expense_service.serialize_category(c) for c in db.session.execute(stmt).scalars()])


@api_v1.post("/expense-categories")
@require_permission("expenses.manage")
@atomic_idempotent
def create_expense_category():
    data = (Validator(json_body()).choice("kind", EXPENSE_KINDS, required=True)
            .string("name", required=True, max_length=80).validate())
    return ok(expense_service.serialize_category(expense_service.create_category(g.business_id, data)), 201)


@api_v1.patch("/expense-categories/<int:category_id>")
@require_permission("expenses.manage")
@atomic_idempotent
def update_expense_category(category_id):
    data = Validator(json_body()).string("name", max_length=80).boolean("is_active").validate()
    return ok(expense_service.serialize_category(expense_service.update_category(g.business_id, category_id, data)))


# --- expenses / income -------------------------------------------------------------------

@api_v1.get("/expenses")
@require_permission("expenses.view")
def list_expenses():
    """GET /expenses?kind=expense|income&status&category_id&payment_method_id&date_from&date_to&q"""
    def choice(column, options, name):
        def apply(stmt, raw):
            if raw not in options:
                raise ValidationError(f"Unknown {name}", {name: "invalid"})
            return stmt.where(column == raw)
        return apply

    stmt = (db.select(Expense).join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
            .where(Expense.business_id == g.business_id))
    return jsonify(paginate(
        stmt,
        sortable={"entry_date": Expense.entry_date, "number": Expense.id, "amount": Expense.amount,
                  "category": ExpenseCategory.name},
        default_sort="-entry_date",
        searchable=(Expense.number, Expense.party_name, Expense.reference_no, Expense.notes, ExpenseCategory.name),
        filters={"kind": choice(Expense.kind, EXPENSE_KINDS, "kind"),
                 "status": choice(Expense.status, ("posted", "reversed"), "status"),
                 "category_id": int_filter(Expense.category_id, "category_id"),
                 "payment_method_id": int_filter(Expense.payment_method_id, "payment_method_id"),
                 "date_from": date_filter(Expense.entry_date, "date_from", ">="),
                 "date_to": date_filter(Expense.entry_date, "date_to", "<=")},
        serialize=expense_service.serialize_expense,
    ))


@api_v1.get("/expenses/totals")
@require_permission("expenses.view")
def expense_totals():
    data = Validator(dict(request.args)).date("date_from").date("date_to").validate()
    today = business_today(g.business_id)
    date_from, date_to = data.get("date_from") or today.replace(day=1), data.get("date_to") or today
    return ok({"date_from": _iso(date_from), "date_to": _iso(date_to),
               **expense_service.totals(g.business_id, date_from, date_to)})


@api_v1.post("/expenses")
@require_permission("expenses.manage")
@atomic_idempotent
def create_expense():
    data = (Validator(json_body()).choice("kind", EXPENSE_KINDS, required=True).ref("category_id", required=True)
            .ref("payment_method_id", required=True).decimal("amount", required=True, minimum=0.01, maximum=999999999)
            .date("entry_date").string("party_name", max_length=150).string("reference_no", max_length=50)
            .string("notes", max_length=255).validate())
    data["entry_date"] = data.get("entry_date") or business_today(g.business_id)
    _not_future(data["entry_date"], "entry_date")
    return ok(expense_service.serialize_expense(expense_service.create_expense(g.business_id, g.user, data)), 201)


@api_v1.get("/expenses/<int:expense_id>")
@require_permission("expenses.view")
def get_expense(expense_id):
    return ok(expense_service.serialize_expense(expense_service.get_expense(g.business_id, expense_id)))


@api_v1.post("/expenses/<int:expense_id>/reverse")
@require_permission("expenses.manage")
@atomic_idempotent
def reverse_expense(expense_id):
    data = Validator(json_body()).string("reason", required=True, max_length=200).validate()
    return ok(expense_service.serialize_expense(
        expense_service.reverse_expense(g.business_id, g.user, expense_id, data["reason"])))


@api_v1.post("/expenses/<int:expense_id>/attachment")
@require_permission("expenses.manage")
def upload_expense_attachment(expense_id):
    """multipart/form-data with `file` (JPG / PNG / WEBP / PDF, up to 5 MB)."""
    try:
        expense, old = expense_service.attach(g.business_id, g.user, expense_id, request.files.get("file"))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    if old and old != expense.attachment_path:
        expense_service.remove_file(old)
    return ok(expense_service.serialize_expense(expense))


@api_v1.get("/expenses/<int:expense_id>/attachment")
@require_permission("expenses.view")
def download_expense_attachment(expense_id):
    path, mimetype, name = expense_service.attachment_path(g.business_id, expense_id)
    return send_file(path, mimetype=mimetype, download_name=name, as_attachment=request.args.get("download") == "1",
                     max_age=0)


# --- cash book ---------------------------------------------------------------------------

def _day(raw):
    data = Validator({"date": raw} if raw else {}).date("date").validate()
    return data.get("date") or business_today(g.business_id)


@api_v1.get("/cash-book")
@require_permission("cashbook.view")
def cash_book():
    """GET /cash-book?date=YYYY-MM-DD (default today)"""
    day = _day(request.args.get("date"))
    data = cash_service.cash_book(g.business_id, day)
    data["unclosed_day"] = _iso(cash_service.last_unclosed_day(g.business_id))
    return ok(data)


@api_v1.get("/cash-book/closes")
@require_permission("cashbook.view")
def day_closes():
    from models import DayClose
    return jsonify(paginate(
        db.select(DayClose).where(DayClose.business_id == g.business_id),
        sortable={"close_date": DayClose.close_date}, default_sort="-close_date",
        filters={"date_from": date_filter(DayClose.close_date, "date_from", ">="),
                 "date_to": date_filter(DayClose.close_date, "date_to", "<=")},
        serialize=cash_service.serialize_close,
    ))


@api_v1.post("/cash-book/close")
@require_permission("cashbook.manage")
@atomic_idempotent
def close_day():
    data = (Validator(json_body()).date("date", required=True)
            .decimal("counted_cash", required=True, minimum=0, maximum=999999999).string("note", max_length=255)
            .validate())
    cash_service.close_day(g.business_id, g.user, data["date"], data["counted_cash"], data.get("note"))
    return ok(cash_service.cash_book(g.business_id, data["date"]))


@api_v1.post("/cash-book/reopen")
@require_permission("cashbook.reopen")
@atomic_idempotent
def reopen_day():
    data = (Validator(json_body()).date("date", required=True).string("reason", required=True, max_length=255)
            .validate())
    cash_service.reopen_day(g.business_id, g.user, data["date"], data["reason"])
    return ok(cash_service.cash_book(g.business_id, data["date"]))


@api_v1.get("/cash-transfers")
@require_permission("cashbook.view")
def list_transfers():
    return jsonify(paginate(
        db.select(CashTransfer).where(CashTransfer.business_id == g.business_id),
        sortable={"transfer_date": CashTransfer.transfer_date, "amount": CashTransfer.amount},
        default_sort="-transfer_date", searchable=(CashTransfer.number, CashTransfer.reference_no, CashTransfer.notes),
        filters={"date_from": date_filter(CashTransfer.transfer_date, "date_from", ">="),
                 "date_to": date_filter(CashTransfer.transfer_date, "date_to", "<=")},
        serialize=cash_service.serialize_transfer,
    ))


@api_v1.post("/cash-transfers")
@require_permission("cashbook.manage")
@atomic_idempotent
def create_transfer():
    data = (Validator(json_body()).choice("kind", TRANSFER_KINDS, required=True)
            .decimal("amount", required=True, minimum=0.01, maximum=999999999).date("transfer_date")
            .string("reference_no", max_length=50).string("notes", max_length=255).validate())
    data["transfer_date"] = data.get("transfer_date") or business_today(g.business_id)
    _not_future(data["transfer_date"], "transfer_date")
    return ok(cash_service.serialize_transfer(cash_service.create_transfer(g.business_id, g.user, data)), 201)


@api_v1.post("/cash-transfers/<int:transfer_id>/reverse")
@require_permission("cashbook.manage")
@atomic_idempotent
def reverse_transfer(transfer_id):
    data = Validator(json_body()).string("reason", required=True, max_length=200).validate()
    return ok(cash_service.serialize_transfer(
        cash_service.reverse_transfer(g.business_id, g.user, transfer_id, data["reason"])))
