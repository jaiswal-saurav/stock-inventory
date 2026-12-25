"""Expenses and other income, their categories, and the optional bill photo / PDF.

Posted entries are never edited; a mistake is reversed with a reason (on the reversal date,
so a closed day stays as it was counted). Cash entries respect the day lock.
"""
import os
import uuid
from decimal import Decimal

from flask import current_app

from models import Expense, ExpenseCategory, PaymentMethod, db, utcnow
from utils.http import Conflict, NotFound, ValidationError

from . import audit, cash_service
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "application/pdf": ".pdf"}
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024


def upload_root():
    return current_app.config.get("UPLOAD_FOLDER") or os.path.join(current_app.root_path, "instance", "uploads")


# --- categories --------------------------------------------------------------------------

def serialize_category(c):
    return {"id": c.id, "kind": c.kind, "name": c.name, "is_active": c.is_active}


def get_category(business_id, category_id):
    c = db.session.execute(ExpenseCategory.for_business(business_id).where(ExpenseCategory.id == category_id)
                           ).scalar_one_or_none()
    if c is None:
        raise NotFound("Category not found.")
    return c


def _unique_category(business_id, kind, name, exclude_id=None):
    stmt = ExpenseCategory.for_business(business_id).where(
        ExpenseCategory.kind == kind, db.func.lower(ExpenseCategory.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(ExpenseCategory.id != exclude_id)
    if db.session.execute(stmt).first():
        raise ValidationError("A category with this name already exists.", {"name": "Already exists"})


def create_category(business_id, data):
    _unique_category(business_id, data["kind"], data["name"])
    c = ExpenseCategory(business_id=business_id, kind=data["kind"], name=data["name"], is_active=True)
    db.session.add(c)
    db.session.flush()
    return c


def update_category(business_id, category_id, data):
    c = get_category(business_id, category_id)
    if data.get("name"):
        _unique_category(business_id, c.kind, data["name"], exclude_id=c.id)
        c.name = data["name"]
    if data.get("is_active") is not None:
        c.is_active = data["is_active"]
    db.session.flush()
    return c


# --- entries -----------------------------------------------------------------------------

def serialize_expense(e):
    return {
        "id": e.id, "number": e.number, "kind": e.kind, "entry_date": _iso(e.entry_date), "amount": e.amount,
        "category": {"id": e.category.id, "name": e.category.name},
        "payment_method": {"id": e.payment_method.id, "name": e.payment_method.name, "kind": e.payment_method.kind},
        "party_name": e.party_name, "reference_no": e.reference_no, "notes": e.notes,
        "attachment": ({"name": e.attachment_name, "type": e.attachment_type} if e.attachment_path else None),
        "status": e.status, "created_at": _iso(e.created_at), "created_by": e.created_by.full_name if e.created_by else None,
        "reversal_date": _iso(e.reversal_date), "reversal_reason": e.reversal_reason,
        "reversed_by": e.reversed_by.full_name if e.reversed_by else None,
    }


def get_expense(business_id, expense_id, for_update=False):
    stmt = Expense.for_business(business_id).where(Expense.id == expense_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Expense)
    e = db.session.execute(stmt).unique().scalar_one_or_none()
    if e is None:
        raise NotFound("Entry not found.")
    return e


def create_expense(business_id, actor, data):
    category = get_category(business_id, data["category_id"])
    if category.kind != data["kind"]:
        raise ValidationError("Choose a category of the same type.", {"category_id": f"Not an {data['kind']} category"})
    if not category.is_active:
        raise ValidationError("This category is switched off.", {"category_id": "Inactive"})
    method = db.session.execute(PaymentMethod.for_business(business_id).where(
        PaymentMethod.id == data["payment_method_id"])).scalar_one_or_none()
    if method is None or not method.is_active:
        raise ValidationError("Choose an active payment method.", {"payment_method_id": "Choose a valid payment method"})
    cash_service.ensure_day_open(business_id, data["entry_date"], method)
    e = Expense(business_id=business_id, number=next_number(business_id, data["kind"]), kind=data["kind"],
                entry_date=data["entry_date"], category_id=category.id, category=category, amount=data["amount"],
                payment_method_id=method.id, payment_method=method, party_name=data.get("party_name"),
                reference_no=data.get("reference_no"), notes=data.get("notes"), status="posted", created_by_id=actor.id)
    db.session.add(e)
    db.session.flush()
    audit.record(f"{e.kind}.created", entity_type="expense", entity_id=e.id,
                 details={"number": e.number, "amount": str(e.amount), "category": category.name})
    return e


def reverse_expense(business_id, actor, expense_id, reason):
    e = get_expense(business_id, expense_id, for_update=True)
    if e.status == "reversed":
        raise Conflict("This entry was already reversed.", code="already_reversed")
    today = business_today(business_id)
    cash_service.ensure_day_open(business_id, today, e.payment_method)
    e.status, e.reversed_at, e.reversal_date = "reversed", utcnow(), today
    e.reversed_by_id, e.reversal_reason = actor.id, reason
    db.session.flush()
    audit.record(f"{e.kind}.reversed", entity_type="expense", entity_id=e.id,
                 details={"number": e.number, "reason": reason})
    return e


def attach(business_id, actor, expense_id, upload):
    """Store a bill photo or PDF for an entry (replaces any earlier one)."""
    e = get_expense(business_id, expense_id, for_update=True)
    if upload is None or not upload.filename:
        raise ValidationError("Choose a file.", {"file": "Required"})
    content_type = (upload.mimetype or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise ValidationError("Use a JPG, PNG, WEBP photo or a PDF.", {"file": "Unsupported type"})
    data = upload.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ValidationError("The file is larger than 5 MB.", {"file": "Too large"})
    if not data:
        raise ValidationError("The file is empty.", {"file": "Empty"})
    if not _looks_like(content_type, data):
        raise ValidationError("The file doesn't match its type.", {"file": "Unsupported content"})
    rel = os.path.join(str(business_id), "expenses", f"{uuid.uuid4().hex}{ALLOWED_TYPES[content_type]}")
    path = os.path.join(upload_root(), rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    old = e.attachment_path
    e.attachment_path, e.attachment_type = rel, content_type
    e.attachment_name = os.path.basename(upload.filename)[:150]
    db.session.flush()
    audit.record("expense.attachment", entity_type="expense", entity_id=e.id, details={"name": e.attachment_name})
    return e, old


def remove_file(rel):
    if not rel:
        return
    try:
        os.remove(os.path.join(upload_root(), rel))
    except OSError:
        pass


def attachment_path(business_id, expense_id):
    e = get_expense(business_id, expense_id)
    if not e.attachment_path:
        raise NotFound("No file attached.")
    root = os.path.realpath(upload_root())
    path = os.path.realpath(os.path.join(root, e.attachment_path))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        raise NotFound("The file is missing.")
    return path, e.attachment_type, e.attachment_name


def _looks_like(content_type, data):
    if content_type == "application/pdf":
        return data.startswith(b"%PDF")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG")
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8")
    if content_type == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def totals(business_id, date_from, date_to):
    """Posted expenses and income between two dates (for the dashboard / list footer)."""
    rows = db.session.execute(
        db.select(Expense.kind, db.func.coalesce(db.func.sum(Expense.amount), 0))
        .where(Expense.business_id == business_id, Expense.status == "posted",
               Expense.entry_date.between(date_from, date_to)).group_by(Expense.kind)).all()
    out = {"expense": Decimal("0.00"), "income": Decimal("0.00")}
    out.update({k: Decimal(v).quantize(Decimal("0.01")) for k, v in rows})
    return out

