"""Suppliers, customers and agents (shared rules)."""
from decimal import Decimal

from models import Agent, AgentLedgerEntry, Customer, Supplier, SupplierLedgerEntry, db
from utils.http import Conflict, NotFound, ValidationError

from . import audit
from .catalog_service import _diff, _iso
from .clock import business_today
from .sequences import next_number

COMMON_FIELDS = ("code", "name", "contact_person", "phone", "alt_phone", "email", "gstin", "address_line1",
                 "address_line2", "city", "state", "state_code", "pincode", "notes", "is_active")

KINDS = {
    "supplier": {"model": Supplier, "label": "Supplier", "fields": COMMON_FIELDS},
    "customer": {"model": Customer, "label": "Customer", "fields": COMMON_FIELDS + ("credit_limit",)},
    # Agents (brokers) the shop buys through; commission is owed to them (decision Q19).
    "agent": {"model": Agent, "label": "Agent", "fields": COMMON_FIELDS + ("commission_percent",)},
}


def serialize_party(kind, party, with_balance=False):
    data = {field: getattr(party, field) for field in KINDS[kind]["fields"]}
    data.update({"id": party.id, "created_at": _iso(party.created_at)})
    if kind == "customer" or with_balance:
        data["opening_balance"] = party.opening_balance
    if with_balance:
        data["balance"] = Decimal(party.balance or 0).quantize(Decimal("0.01"))
    return data


def get_party(kind, business_id, party_id):
    model = KINDS[kind]["model"]
    party = db.session.execute(model.for_business(business_id).where(model.id == party_id)).scalar_one_or_none()
    if party is None:
        raise NotFound(f"{KINDS[kind]['label']} not found.")
    return party


def _ensure_unique(kind, business_id, data, exclude_id=None):
    model = KINDS[kind]["model"]
    label = KINDS[kind]["label"].lower()
    checks = [("code", model.code), ("gstin", model.gstin)]
    for field, column in checks:
        value = data.get(field)
        if not value:
            continue
        stmt = db.select(model.id).where(model.business_id == business_id, db.func.upper(column) == value.upper())
        if exclude_id:
            stmt = stmt.where(model.id != exclude_id)
        if db.session.execute(stmt).first():
            raise Conflict(f"Another {label} already uses this {field.upper() if field == 'gstin' else field}.",
                           {field: f"Already used by another {label}"})


def create_party(kind, business_id, actor, data):
    model = KINDS[kind]["model"]
    _ensure_unique(kind, business_id, data)
    if not data.get("code"):
        data["code"] = next_number(business_id, kind)
    fields = KINDS[kind]["fields"]
    party = model(business_id=business_id, opening_balance=data.get("opening_balance") or Decimal("0.00"),
                  **{k: v for k, v in data.items() if k in fields})
    db.session.add(party)
    db.session.flush()
    if kind == "supplier" and party.opening_balance != 0:
        amount = party.opening_balance
        db.session.add(SupplierLedgerEntry(
            business_id=business_id, supplier_id=party.id, entry_date=data.get("opening_date") or business_today(business_id),
            entry_type="opening", reference_type="supplier", reference_id=party.id,
            credit=amount if amount > 0 else 0, debit=-amount if amount < 0 else 0,
            narration="Opening balance", created_by_id=actor.id))
    if kind == "agent" and party.opening_balance != 0:
        amount = party.opening_balance
        db.session.add(AgentLedgerEntry(
            business_id=business_id, agent_id=party.id, entry_date=data.get("opening_date") or business_today(business_id),
            entry_type="opening", reference_type="agent", reference_id=party.id,
            credit=amount if amount > 0 else 0, debit=-amount if amount < 0 else 0,
            narration="Opening balance", created_by_id=actor.id))
    if kind == "customer" and party.opening_balance != 0:
        from . import customer_account_service
        customer_account_service.post_opening(party, actor, data.get("opening_date") or business_today(business_id))
    audit.record(f"{kind}.created", entity_type=kind, entity_id=party.id,
                 details={"code": party.code, "name": party.name, "opening_balance": str(party.opening_balance)})
    db.session.commit()
    return party


def update_party(kind, business_id, party_id, data):
    party = get_party(kind, business_id, party_id)
    if "opening_balance" in data and data["opening_balance"] != party.opening_balance:
        raise ValidationError("The opening balance can't be changed after the record is created.",
                              {"opening_balance": "Set once when the record is created"})
    for required in ("name", "code"):
        if required in data and not data[required]:
            raise ValidationError(f"{required.title()} is required.", {required: "This field is required"})
    _ensure_unique(kind, business_id, data, exclude_id=party.id)
    changes = _diff(party, data, KINDS[kind]["fields"])
    if party.gstin and party.state_code != party.gstin[:2]:
        raise ValidationError("The state must match the GSTIN.", {"state_code": "Doesn't match the GSTIN"})
    if changes:
        audit.record(f"{kind}.updated", entity_type=kind, entity_id=party.id, details=changes)
    db.session.commit()
    return party
