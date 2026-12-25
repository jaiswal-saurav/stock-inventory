from flask import g, jsonify

from models import PAYMENT_KINDS, PaymentMethod, db
from utils.auth import login_required, require_permission
from utils.http import Conflict, NotFound, ok
from utils.listing import paginate, parse_bool
from utils.validation import Validator, json_body
from services import audit

from . import api_v1


def serialize(m):
    return {"id": m.id, "name": m.name, "kind": m.kind, "is_active": m.is_active, "sort_order": m.sort_order}


@api_v1.get("/payment-methods")
@login_required
def list_payment_methods():
    """GET /payment-methods?is_active — any signed-in user (needed to record payments)."""
    return jsonify(paginate(
        db.select(PaymentMethod).where(PaymentMethod.business_id == g.business_id),
        sortable={"sort_order": PaymentMethod.sort_order, "name": PaymentMethod.name},
        default_sort="sort_order", searchable=(PaymentMethod.name,),
        filters={"is_active": lambda s, raw: s.where(PaymentMethod.is_active.is_(parse_bool(raw, "is_active")))},
        serialize=serialize,
    ))


def _validate(creating):
    return (Validator(json_body())
            .string("name", required=creating, max_length=50)
            .choice("kind", PAYMENT_KINDS, required=creating)
            .boolean("is_active")
            .integer("sort_order", minimum=0, maximum=1000)
            .validate())


def _unique(name, exclude_id=None):
    stmt = db.select(PaymentMethod.id).where(PaymentMethod.business_id == g.business_id,
                                             db.func.lower(PaymentMethod.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(PaymentMethod.id != exclude_id)
    if db.session.execute(stmt).first():
        raise Conflict("A payment method with this name already exists.", {"name": "already_exists"})


@api_v1.post("/payment-methods")
@require_permission("business.settings.manage")
def create_payment_method():
    data = _validate(True)
    _unique(data["name"])
    method = PaymentMethod(business_id=g.business_id, **data)
    db.session.add(method)
    db.session.flush()
    audit.record("payment_method.created", entity_type="payment_method", entity_id=method.id, details=serialize(method))
    db.session.commit()
    return ok(serialize(method), 201)


@api_v1.patch("/payment-methods/<int:method_id>")
@require_permission("business.settings.manage")
def update_payment_method(method_id):
    method = db.session.execute(PaymentMethod.for_business(g.business_id).where(PaymentMethod.id == method_id)).scalar_one_or_none()
    if method is None:
        raise NotFound("Payment method not found.")
    data = _validate(False)
    if data.get("name"):
        _unique(data["name"], exclude_id=method.id)
    before = serialize(method)
    for key, value in data.items():
        if value is not None:
            setattr(method, key, value)
    audit.record("payment_method.updated", entity_type="payment_method", entity_id=method.id,
                 details={"from": before, "to": serialize(method)})
    db.session.commit()
    return ok(serialize(method))
