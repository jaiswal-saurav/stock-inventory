"""Suppliers, customers and agents."""
from flask import g, jsonify

from models import Agent, Customer, Supplier, db
from services import party_service
from utils.auth import has_permission, require_permission
from utils.http import ok
from utils.india import resolve_state
from utils.listing import paginate, parse_bool
from utils.validation import GSTIN_RE, PINCODE_RE, Validator, json_body

from . import api_v1


def _party_validator(kind, body, creating):
    v = (Validator(body)
         .string("name", required=creating, max_length=200)
         .string("code", max_length=30, upper=True)
         .string("contact_person", max_length=150)
         .string("phone", max_length=30)
         .string("alt_phone", max_length=30)
         .email("email")
         .string("gstin", max_length=15, upper=True, pattern=GSTIN_RE, message="Enter a valid 15-character GSTIN")
         .string("state_code", max_length=2)
         .string("address_line1", max_length=200)
         .string("address_line2", max_length=200)
         .string("city", max_length=100)
         .string("pincode", max_length=6, pattern=PINCODE_RE, message="Enter a 6-digit PIN code")
         .string("notes", max_length=2000)
         .boolean("is_active")
         .decimal("opening_balance", minimum=-999999999, maximum=999999999))
    if creating:
        v.date("opening_date")
    if kind == "customer":
        v.decimal("credit_limit", minimum=0, maximum=999999999)
    if kind == "agent":
        v.decimal("commission_percent", minimum=0, maximum=100)
    resolve_state(v)
    data = v.validate()
    if kind == "agent" and "commission_percent" in data and data["commission_percent"] is None:
        data.pop("commission_percent")  # blank means "leave as is" (0 on a new agent)
    return data


def _show_balance(kind):
    """Balances are visible only with the matching ledger permission (not to e.g. inventory staff)."""
    if kind in ("supplier", "agent"):
        return has_permission("supplier_ledger.view")
    return has_permission("ledger.view")


def _register(kind, model, base, view_perm, manage_perm, extra_view=()):
    def list_view():
        stmt = db.select(model).where(model.business_id == g.business_id)
        sortable = {"name": model.name, "code": model.code, "city": model.city,
                    "created_at": model.created_at, "is_active": model.is_active}
        show_balance = _show_balance(kind)
        if show_balance:
            stmt = stmt.options(db.undefer(model.balance))
            sortable["balance"] = model.balance
        filters = {
            "is_active": lambda s, raw: s.where(model.is_active.is_(parse_bool(raw, "is_active"))),
            "state_code": lambda s, raw: s.where(model.state_code == raw),
        }
        if show_balance:
            filters["has_balance"] = lambda s, raw: s.where(
                (model.balance != 0) if parse_bool(raw, "has_balance") else (model.balance == 0))
        return jsonify(paginate(
            stmt, sortable=sortable, default_sort="name",
            searchable=(model.name, model.code, model.phone, model.contact_person, model.gstin, model.city),
            filters=filters,
            serialize=lambda p: party_service.serialize_party(kind, p, with_balance=show_balance),
        ))

    def create_view():
        party = party_service.create_party(kind, g.business_id, g.user, _party_validator(kind, json_body(), True))
        return ok(party_service.serialize_party(kind, party, with_balance=_show_balance(kind)), 201)

    def get_view(party_id):
        return ok(party_service.serialize_party(kind, party_service.get_party(kind, g.business_id, party_id),
                                                with_balance=_show_balance(kind)))

    def update_view(party_id):
        party = party_service.update_party(kind, g.business_id, party_id, _party_validator(kind, json_body(), False))
        return ok(party_service.serialize_party(kind, party, with_balance=_show_balance(kind)))

    perms = (view_perm,) + tuple(extra_view)
    api_v1.add_url_rule(base, f"list_{kind}s", require_permission(*perms)(list_view), methods=["GET"])
    api_v1.add_url_rule(base, f"create_{kind}", require_permission(manage_perm)(create_view), methods=["POST"])
    api_v1.add_url_rule(f"{base}/<int:party_id>", f"get_{kind}", require_permission(*perms)(get_view), methods=["GET"])
    api_v1.add_url_rule(f"{base}/<int:party_id>", f"update_{kind}", require_permission(manage_perm)(update_view),
                        methods=["PATCH"])


_register("supplier", Supplier, "/suppliers", "suppliers.view", "suppliers.manage",
          extra_view=("purchases.view", "supplier_ledger.view"))
_register("customer", Customer, "/customers", "customers.view", "customers.manage")
# Agents share the supplier permissions: whoever manages suppliers manages the agents they buy through.
_register("agent", Agent, "/agents", "suppliers.view", "suppliers.manage",
          extra_view=("purchases.view", "supplier_ledger.view"))
