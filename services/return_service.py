"""Goods returns (GR) and credit notes (decision Q15, 25 Dec 2026).

  create   staff with returns.create pick lines and pieces of a dispatched bill, with a reason.
           Pieces per bill line may not exceed what was sold less earlier returns (approved or open).
  inspect  returns.inspect sets each line's condition: good / damaged / supplier_return.
  approve  returns.approve (Owner, Manager), every line inspected. In one transaction:
           sold pieces move to available (good), damaged, or quarantined (for the supplier);
           credit note number (CN-) and date; customer ledger credited: first the return's own
           bill, then the oldest open bills, the rest is the customer's credit (refund: Owner).
  cancel   drafts only.
Value = the original bill line's taxable value and GST in proportion to pieces returned
(a whole line returns exactly what was charged), total rounded to the rupee like the bill.
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func

from models import (
    CONDITION_BUCKETS, RETURN_CONDITIONS, Bundle, GoodsReturn, GoodsReturnLine, Invoice, InvoiceEvent, db, utcnow,
)
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError
from utils.india import rupees_in_words

from . import audit, customer_account_service, stock
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
RETURNABLE_DELIVERY = ("dispatched", "on_the_way", "reached_destination", "delivered", "failed_returned")
CONDITION_LABELS = {"pending": "Pending inspection", "good": "Good, back to stock", "damaged": "Damaged",
                    "supplier_return": "Return to supplier"}


def _round(value, unit=CENT):
    return Decimal(value).quantize(unit, rounding=ROUND_HALF_UP)


def _name(user):
    return user.full_name if user else None


# --- reading -----------------------------------------------------------------------------

def get_return(business_id, return_id, for_update=False):
    stmt = GoodsReturn.for_business(business_id).where(GoodsReturn.id == return_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=GoodsReturn)
    gr = db.session.execute(stmt).unique().scalar_one_or_none()
    if gr is None:
        raise NotFound("Goods return not found.")
    return gr


def returned_pieces(invoice_id, exclude_return_id=None):
    """Pieces per invoice line already on approved or open returns."""
    stmt = (db.select(GoodsReturnLine.invoice_line_id, func.sum(GoodsReturnLine.pieces))
            .join(GoodsReturn, GoodsReturn.id == GoodsReturnLine.goods_return_id)
            .where(GoodsReturn.invoice_id == invoice_id, GoodsReturn.status.in_(("draft", "approved")))
            .group_by(GoodsReturnLine.invoice_line_id))
    if exclude_return_id is not None:
        stmt = stmt.where(GoodsReturn.id != exclude_return_id)
    return dict(db.session.execute(stmt).all())


def approved_pieces(invoice_id):
    stmt = (db.select(GoodsReturnLine.invoice_line_id, func.sum(GoodsReturnLine.pieces))
            .join(GoodsReturn, GoodsReturn.id == GoodsReturnLine.goods_return_id)
            .where(GoodsReturn.invoice_id == invoice_id, GoodsReturn.status == "approved")
            .group_by(GoodsReturnLine.invoice_line_id))
    return dict(db.session.execute(stmt).all())


def returnable(invoice, exclude_return_id=None):
    """For the return screen: each bill line with what can still be returned."""
    taken = returned_pieces(invoice.id, exclude_return_id)
    return [{"invoice_line_id": line.id, "line_no": line.line_no, "bundle_id": line.bundle_id,
             "bundle_code": line.bundle.code, "product_name": line.product.name, "design_no": line.product.design_no,
             "sold_pieces": line.pieces, "returned_pieces": int(taken.get(line.id, 0)),
             "returnable_pieces": line.pieces - int(taken.get(line.id, 0)),
             "rate_per_piece": line.rate_per_piece,
             "value_per_piece": _round(line.line_total / line.pieces) if line.pieces else ZERO}
            for line in invoice.lines]


def serialize_line(line, with_cost=False):
    data = {"id": line.id, "invoice_line_id": line.invoice_line_id, "bundle_id": line.bundle_id,
            "bundle_code": line.bundle.code, "product_id": line.product_id, "product_name": line.product.name,
            "design_no": line.product.design_no, "hsn_code": line.invoice_line.hsn_code,
            "gst_rate": line.invoice_line.gst_rate, "sold_pieces": line.invoice_line.pieces, "pieces": line.pieces,
            "rate_per_piece": line.invoice_line.rate_per_piece, "condition": line.condition,
            "condition_label": CONDITION_LABELS[line.condition], "inspection_note": line.inspection_note,
            "inspected_at": _iso(line.inspected_at), "inspected_by": _name(line.inspected_by),
            "taxable_amount": line.taxable_amount, "cgst_amount": line.cgst_amount, "sgst_amount": line.sgst_amount,
            "igst_amount": line.igst_amount, "tax_amount": line.tax_amount, "line_total": line.line_total}
    if with_cost:
        data["cost_amount"] = line.cost_amount
    return data


def serialize_return(gr, with_lines=False, with_cost=False):
    inv = gr.invoice
    data = {
        "id": gr.id, "number": gr.number, "status": gr.status, "return_date": _iso(gr.return_date),
        "reason": gr.reason, "notes": gr.notes, "credit_note_no": gr.credit_note_no,
        "credit_note_date": _iso(gr.credit_note_date),
        "invoice": {"id": inv.id, "number": inv.number, "doc_type": inv.doc_type, "invoice_date": _iso(inv.invoice_date),
                    "is_interstate": inv.is_interstate, "total": inv.total},
        "customer": {"id": gr.customer.id, "name": gr.customer.name, "phone": gr.customer.phone,
                     "gstin": inv.customer_gstin, "address": inv.customer_address,
                     "place_of_supply": inv.place_of_supply},
        "pieces": sum(line.pieces for line in gr.lines), "line_count": len(gr.lines),
        "pending_inspection": sum(1 for line in gr.lines if line.condition == "pending"),
        "taxable_amount": gr.taxable_amount, "cgst_amount": gr.cgst_amount, "sgst_amount": gr.sgst_amount,
        "igst_amount": gr.igst_amount, "tax_amount": gr.tax_amount, "round_off": gr.round_off, "total": gr.total,
        "created_at": _iso(gr.created_at), "created_by": _name(gr.created_by),
        "approved_at": _iso(gr.approved_at), "approved_by": _name(gr.approved_by),
        "cancelled_at": _iso(gr.cancelled_at), "cancelled_by": _name(gr.cancelled_by), "cancel_reason": gr.cancel_reason,
    }
    if with_lines:
        data["lines"] = [serialize_line(line, with_cost) for line in gr.lines]
    return data


def return_detail(business_id, gr, with_cost=False):
    data = serialize_return(gr, with_lines=True, with_cost=with_cost)
    data["settlement"] = None
    if gr.status == "approved":
        entry = customer_account_service.credit_note_entry(gr.id)
        allocations = [a for a in customer_account_service.allocations_for_entry(entry.id, "credit") if not a["voided"]]
        applied_own = sum((a["amount"] for a in allocations if a["reference_type"] == "invoice"
                           and a["reference_id"] == gr.invoice_id), ZERO)
        refunded = sum((a["amount"] for a in allocations if a["entry_type"] == "refund"), ZERO)
        data["settlement"] = {
            "allocations": allocations, "applied_to_bill": applied_own,
            "applied_to_other_bills": sum((a["amount"] for a in allocations), ZERO) - applied_own - refunded,
            "refunded": refunded, "credit_left": customer_account_service.unallocated_of(entry.id),
        }
    if gr.status == "draft":
        data["returnable"] = returnable(gr.invoice, exclude_return_id=gr.id)
    data["seller"] = _seller(business_id)
    data["amount_in_words"] = rupees_in_words(gr.total)
    return data


def _seller(business_id):
    from models import Business
    b = db.session.get(Business, business_id)
    return {"name": b.name, "legal_name": b.legal_name, "gstin": b.gstin, "phone": b.phone, "email": b.email,
            "address": ", ".join(filter(None, [b.address_line1, b.address_line2, b.city, b.state, b.pincode])),
            "state": b.state, "state_code": b.state_code}


# --- values ------------------------------------------------------------------------------

def _price_line(line):
    inv_line, n = line.invoice_line, line.pieces
    if n == inv_line.pieces:
        parts = (inv_line.taxable_amount, inv_line.cgst_amount, inv_line.sgst_amount, inv_line.igst_amount,
                 inv_line.cost_amount)
    else:
        share = Decimal(n) / Decimal(inv_line.pieces)
        parts = tuple(_round(v * share) for v in (inv_line.taxable_amount, inv_line.cgst_amount, inv_line.sgst_amount,
                                                   inv_line.igst_amount, inv_line.cost_amount))
    line.taxable_amount, line.cgst_amount, line.sgst_amount, line.igst_amount, line.cost_amount = parts
    line.tax_amount = line.cgst_amount + line.sgst_amount + line.igst_amount
    line.line_total = line.taxable_amount + line.tax_amount


def _recalculate(gr):
    for line in gr.lines:
        _price_line(line)
    gr.taxable_amount = sum((line.taxable_amount for line in gr.lines), ZERO)
    gr.cgst_amount = sum((line.cgst_amount for line in gr.lines), ZERO)
    gr.sgst_amount = sum((line.sgst_amount for line in gr.lines), ZERO)
    gr.igst_amount = sum((line.igst_amount for line in gr.lines), ZERO)
    gr.tax_amount = gr.cgst_amount + gr.sgst_amount + gr.igst_amount
    exact = gr.taxable_amount + gr.tax_amount
    gr.total = _round(exact, Decimal("1")).quantize(CENT)
    gr.round_off = gr.total - exact


# --- writing -----------------------------------------------------------------------------

def _invoice(business_id, invoice_id):
    invoice = db.session.execute(Invoice.for_business(business_id).where(Invoice.id == invoice_id)
                                 .execution_options(populate_existing=True).with_for_update(of=Invoice)
                                 ).unique().scalar_one_or_none()
    if invoice is None:
        raise ValidationError("Bill not found.", {"invoice_id": "Choose a valid bill"})
    if invoice.order_status in ("draft", "cancelled"):
        raise BusinessRuleError(f"This bill is {invoice.order_status}; there is nothing to return.",
                                code="not_returnable")
    if invoice.delivery_status not in RETURNABLE_DELIVERY:
        raise BusinessRuleError(f"{invoice.number} hasn't been dispatched yet. Amend or cancel the bill instead.",
                                code="not_dispatched")
    return invoice


def _set_lines(gr, invoice, lines_data):
    if not lines_data:
        raise ValidationError("Choose at least one item to return.", {"lines": "Required"})
    by_id = {line.id: line for line in invoice.lines}
    taken = returned_pieces(invoice.id, exclude_return_id=gr.id)
    existing = {line.invoice_line_id: line for line in gr.lines}
    errors, keep = {}, set()
    for i, item in enumerate(lines_data):
        inv_line = by_id.get(item["invoice_line_id"])
        if inv_line is None:
            errors[f"lines.{i}.invoice_line_id"] = "Not a line of this bill"
            continue
        if inv_line.id in keep:
            errors[f"lines.{i}.invoice_line_id"] = "Listed twice"
            continue
        left = inv_line.pieces - int(taken.get(inv_line.id, 0))
        if item["pieces"] > left:
            errors[f"lines.{i}.pieces"] = f"At most {left} pieces can be returned"
            continue
        keep.add(inv_line.id)
        line = existing.get(inv_line.id)
        if line is None:
            gr.lines.append(GoodsReturnLine(business_id=gr.business_id, invoice_line_id=inv_line.id,
                                            invoice_line=inv_line, bundle_id=inv_line.bundle_id, bundle=inv_line.bundle,
                                            product_id=inv_line.product_id, product=inv_line.product,
                                            pieces=item["pieces"], condition="pending"))
        elif line.pieces != item["pieces"]:
            line.pieces, line.condition = item["pieces"], "pending"
            line.inspected_at = line.inspected_by_id = line.inspection_note = None
    if errors:
        raise ValidationError("Please correct the highlighted items.", errors, code="return_exceeds_sold")
    for line in list(gr.lines):
        if line.invoice_line_id not in keep:
            gr.lines.remove(line)
    _recalculate(gr)


def create_return(business_id, actor, data):
    invoice = _invoice(business_id, data["invoice_id"])
    if data["return_date"] < invoice.invoice_date:
        raise ValidationError("The return can't be before the bill date.", {"return_date": "Before the bill"})
    gr = GoodsReturn(business_id=business_id, number=next_number(business_id, "return"), invoice_id=invoice.id,
                     invoice=invoice, customer_id=invoice.customer_id, customer=invoice.customer,
                     return_date=data["return_date"], reason=data["reason"], notes=data.get("notes"), status="draft",
                     created_by_id=actor.id)
    db.session.add(gr)
    db.session.flush()
    _set_lines(gr, invoice, data["lines"])
    db.session.flush()
    audit.record("goods_return.created", entity_type="goods_return", entity_id=gr.id,
                 details={"number": gr.number, "invoice": invoice.number, "pieces": sum(x.pieces for x in gr.lines)})
    return gr


def _require_draft(gr):
    if gr.status != "draft":
        raise Conflict(f"Return {gr.number} is {gr.status}.", code=f"return_{gr.status}")


def update_return(business_id, actor, return_id, data):
    gr = get_return(business_id, return_id, for_update=True)
    _require_draft(gr)
    invoice = _invoice(business_id, gr.invoice_id)
    for field in ("reason", "notes", "return_date"):
        if field in data and data[field] is not None:
            setattr(gr, field, data[field])
    if data.get("lines") is not None:
        _set_lines(gr, invoice, data["lines"])
    db.session.flush()
    return gr


def inspect(business_id, actor, return_id, items):
    """items: [{line_id, condition, note}]"""
    gr = get_return(business_id, return_id, for_update=True)
    _require_draft(gr)
    by_id = {line.id: line for line in gr.lines}
    now = utcnow()
    for i, item in enumerate(items):
        line = by_id.get(item["line_id"])
        if line is None:
            raise ValidationError("That item is not on this return.", {f"lines.{i}.line_id": "Not on this return"})
        if item["condition"] not in RETURN_CONDITIONS or item["condition"] == "pending":
            raise ValidationError("Choose good, damaged or return to supplier.", {f"lines.{i}.condition": "Invalid"})
        line.condition, line.inspection_note = item["condition"], item.get("note")
        line.inspected_at, line.inspected_by_id = now, actor.id
    db.session.flush()
    audit.record("goods_return.inspected", entity_type="goods_return", entity_id=gr.id,
                 details={"number": gr.number, "lines": [{"id": x["line_id"], "condition": x["condition"]} for x in items]})
    return gr


def approve(business_id, actor, return_id):
    gr = get_return(business_id, return_id, for_update=True)
    if gr.status == "approved":
        raise Conflict(f"Return {gr.number} was already approved ({gr.credit_note_no}).", code="already_approved")
    _require_draft(gr)
    pending = [line for line in gr.lines if line.condition == "pending"]
    if pending:
        raise BusinessRuleError(f"Inspect every item first ({len(pending)} pending).", code="inspection_pending")
    invoice = _invoice(business_id, gr.invoice_id)
    # Re-check the limit against other returns under the bill's lock.
    taken = returned_pieces(invoice.id, exclude_return_id=gr.id)
    for line in gr.lines:
        if line.pieces > line.invoice_line.pieces - int(taken.get(line.invoice_line_id, 0)):
            raise BusinessRuleError(f"{line.bundle.code}: more pieces than are left to return on {invoice.number}.",
                                    code="return_exceeds_sold")
    _recalculate(gr)
    bundles = {b.id: b for b in db.session.execute(
        Bundle.for_business(business_id).where(Bundle.id.in_([line.bundle_id for line in gr.lines]))
        .order_by(Bundle.id).execution_options(populate_existing=True).with_for_update(of=Bundle)).scalars()}
    now = utcnow()
    for line in sorted(gr.lines, key=lambda x: x.bundle_id):
        stock.move(bundles[line.bundle_id], "sold", CONDITION_BUCKETS[line.condition], line.pieces,
                   movement_type="customer_return", actor=actor, reference_type="goods_return", reference_id=gr.id,
                   note=f"Return {gr.number} ({CONDITION_LABELS[line.condition].lower()})", now=now)
    today = business_today(business_id)
    gr.credit_note_no, gr.credit_note_date = next_number(business_id, "credit_note"), today
    gr.status, gr.approved_at, gr.approved_by_id = "approved", now, actor.id
    db.session.flush()
    customer_account_service.lock_customer(business_id, gr.customer_id)
    customer_account_service.post_credit_note(gr, actor)
    db.session.add(InvoiceEvent(business_id=business_id, invoice_id=invoice.id, kind="order",
                                from_status=invoice.order_status, to_status=invoice.order_status,
                                note=f"Goods return {gr.number} approved: {sum(x.pieces for x in gr.lines)} pcs, "
                                     f"credit note {gr.credit_note_no} ₹{gr.total:,.2f}", created_by_id=actor.id))
    audit.record("goods_return.approved", entity_type="goods_return", entity_id=gr.id,
                 details={"number": gr.number, "credit_note": gr.credit_note_no, "total": str(gr.total)})
    db.session.flush()
    return gr


def cancel(business_id, actor, return_id, reason):
    gr = get_return(business_id, return_id, for_update=True)
    _require_draft(gr)
    gr.status, gr.cancelled_at, gr.cancelled_by_id, gr.cancel_reason = "cancelled", utcnow(), actor.id, reason
    db.session.flush()
    audit.record("goods_return.cancelled", entity_type="goods_return", entity_id=gr.id,
                 details={"number": gr.number, "reason": reason})
    return gr


def invoice_returns(invoice_id):
    return db.session.execute(db.select(GoodsReturn).where(GoodsReturn.invoice_id == invoice_id)
                              .order_by(GoodsReturn.id)).unique().scalars().all()

