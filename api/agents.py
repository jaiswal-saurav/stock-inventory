"""Agent commission account, statement and payments (decision Q19). The agent master itself is in parties.py."""
from flask import g, jsonify, request

from models import Agent, AgentPayment, Business, db
from services import agent_service as svc, party_service
from services.clock import business_today
from utils.auth import require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


@api_v1.get("/agents/<int:agent_id>/summary")
@require_permission("supplier_ledger.view")
def agent_summary(agent_id):
    party_service.get_party("agent", g.business_id, agent_id)
    return ok(svc.agent_summary(g.business_id, agent_id))


@api_v1.get("/agents/<int:agent_id>/ledger")
@require_permission("supplier_ledger.view")
def agent_ledger(agent_id):
    """GET /agents/<id>/ledger?page&page_size&sort=entry_date&order&entry_type&date_from&date_to"""
    party_service.get_party("agent", g.business_id, agent_id)
    sq = svc.ledger_statement(g.business_id, agent_id)
    return jsonify(paginate(
        db.select(sq),
        sortable={"entry_date": sq.c.entry_date},
        default_sort="-entry_date",
        searchable=(sq.c.reference_no, sq.c.narration),
        filters={"entry_type": lambda stmt, raw: stmt.where(sq.c.entry_type == raw),
                 "date_from": date_filter(sq.c.entry_date, "date_from", ">="),
                 "date_to": date_filter(sq.c.entry_date, "date_to", "<=")},
        serialize=svc.serialize_entry, tiebreak=sq.c.id, rows=True,
    ))


@api_v1.get("/agents/<int:agent_id>/statement")
@require_permission("supplier_ledger.view")
def agent_statement(agent_id):
    """Printable statement: ?date_from&date_to (default: this financial year to today)."""
    agent = party_service.get_party("agent", g.business_id, agent_id)
    data = Validator(dict(request.args)).date("date_from").date("date_to").validate()
    today = business_today(g.business_id)
    date_to = data.get("date_to") or today
    fy_start = today.replace(month=4, day=1) if today.month >= 4 else today.replace(year=today.year - 1, month=4, day=1)
    date_from = data.get("date_from") or fy_start
    if date_from > date_to:
        raise ValidationError("'From' is after 'To'.", {"date_from": "After the end date"})
    business = db.session.get(Business, g.business_id)
    return ok({
        "business": {"name": business.name, "gstin": business.gstin, "phone": business.phone,
                     "address": ", ".join(filter(None, [business.address_line1, business.address_line2, business.city,
                                                       business.state, business.pincode]))},
        "agent": party_service.serialize_party("agent", agent),
        "date_from": date_from.isoformat(), "date_to": date_to.isoformat(), "generated_on": today.isoformat(),
        **svc.statement(g.business_id, agent_id, date_from, date_to),
    })


@api_v1.get("/agent-payments")
@require_permission("supplier_ledger.view")
def list_agent_payments():
    """GET /agent-payments?page&page_size&q&sort&order&status&agent_id&payment_method_id&date_from&date_to"""
    def status_filter(stmt, raw):
        if raw not in ("posted", "reversed"):
            raise ValidationError("Unknown status", {"status": "invalid"})
        return stmt.where(AgentPayment.status == raw)

    return jsonify(paginate(
        db.select(AgentPayment).join(Agent, Agent.id == AgentPayment.agent_id)
        .where(AgentPayment.business_id == g.business_id),
        sortable={"payment_date": AgentPayment.payment_date, "number": AgentPayment.id,
                  "amount": AgentPayment.amount, "agent": Agent.name, "status": AgentPayment.status},
        default_sort="-payment_date",
        searchable=(AgentPayment.number, AgentPayment.reference_no, Agent.name, Agent.code),
        filters={"status": status_filter,
                 "agent_id": int_filter(AgentPayment.agent_id, "agent_id"),
                 "payment_method_id": int_filter(AgentPayment.payment_method_id, "payment_method_id"),
                 "date_from": date_filter(AgentPayment.payment_date, "date_from", ">="),
                 "date_to": date_filter(AgentPayment.payment_date, "date_to", "<=")},
        serialize=svc.serialize_payment,
    ))


@api_v1.post("/agent-payments")
@require_permission("supplier_payments.create")
@atomic_idempotent
def create_agent_payment():
    data = (Validator(json_body())
            .ref("agent_id", required=True)
            .ref("payment_method_id", required=True)
            .decimal("amount", required=True, minimum=0.01, maximum=999999999)
            .date("payment_date")
            .string("reference_no", max_length=50)
            .string("notes", max_length=255)
            .validate())
    data["payment_date"] = data.get("payment_date") or business_today(g.business_id)
    if data["payment_date"] > business_today(g.business_id):
        raise ValidationError("Payment date can't be in the future.", {"payment_date": "Can't be in the future"})
    return ok(svc.serialize_payment(svc.create_payment(g.business_id, g.user, data)), 201)


@api_v1.get("/agent-payments/<int:payment_id>")
@require_permission("supplier_ledger.view")
def get_agent_payment(payment_id):
    return ok(svc.serialize_payment(svc.get_payment(g.business_id, payment_id)))


@api_v1.post("/agent-payments/<int:payment_id>/reverse")
@require_permission("supplier_payments.reverse")
@atomic_idempotent
def reverse_agent_payment(payment_id):
    data = Validator(json_body()).string("reason", required=True, max_length=200).validate()
    return ok(svc.serialize_payment(svc.reverse_payment(g.business_id, g.user, payment_id, data["reason"])))
