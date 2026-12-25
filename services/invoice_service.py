"""Sales invoices (GST tax invoices and estimates), orders and delivery.

Lifecycle
  draft      editable; no number; no effect on stock.
  confirm    number (INV- or EST-), customer details copied, every line's pieces reserved
             (available -> reserved). Idempotent.
  dispatch   reserved pieces become sold. Customer pickup = delivered at once.
  cancel     before dispatch only: reservations released. After dispatch, goods come back
             through a return / credit note (Phase 6).
  edit       (decision Q18) Owner / Manager (invoices.edit), at any stage, even after dispatch: a
             draft copy linked to the bill. Confirming it with a reason applies the changes to the
             bill itself, which keeps its number; the version it replaces is kept (InvoiceRevision).
             Stock moves by the difference (reservations before dispatch, sold pieces after), the
             customer ledger re-posts the bill and money already on it moves to the new total.
             Pieces already returned can't be removed. The original stays valid until then.

Pricing (decisions 25 Dec 2026)
  * Rates are per piece. A line's list amount is the bundle selling price / pieces in the bundle
    x pieces sold, so a full bundle costs exactly its price.
  * Billing staff may discount up to business_settings.max_staff_discount_percent (per line and
    for the whole bill). A changed rate, or a bigger discount, needs prices.override and a
    reason, which is recorded on the invoice with the approver. Others may then edit the bill
    (pieces, other lines) without losing the approval, but not go beyond it.
  * Order: amount -> line discount -> bill discount (spread over lines in proportion) ->
    taxable value -> CGST+SGST (same state) or IGST -> round-off to the rupee -> total.
  * Estimates carry no GST and are numbered in their own EST- series.
  * Pieces only; a line covering a whole bundle prints as "1 bundle of N pcs".
"""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

import json

from models import (
    DELIVERY_STATUSES, Bundle, Business, BusinessSettings, Customer, GoodsReturn, GoodsReturnLine, Invoice,
    InvoiceEvent, InvoiceLine, InvoiceRevision, db, utcnow,
)
from utils.http import BusinessRuleError, Conflict, Forbidden, NotFound, ValidationError
from utils.india import STATES, rupees_in_words

from . import audit, customer_account_service, inventory_service, stock
from .catalog_service import _iso
from .clock import business_today
from .sequences import next_number

CENT = Decimal("0.01")
RUPEE = Decimal("1")
ZERO = Decimal("0.00")
MAX_LINES = 300

OPEN_ORDER = ("confirmed", "processing")
EDITABLE_ORDER = ("confirmed", "processing", "completed")
BEFORE_DISPATCH = ("in_shop", "ready_for_dispatch")
AFTER_DISPATCH = ("dispatched", "on_the_way", "reached_destination")
DOC_LABELS = {"tax_invoice": "Tax invoice", "estimate": "Estimate"}


def _round(value, unit=CENT):
    return Decimal(value).quantize(unit, rounding=ROUND_HALF_UP)


# --- serialisation ----------------------------------------------------------------------

def _name(user):
    return user.full_name if user else None


def serialize_line(line, with_cost=False):
    bundle, product = line.bundle, line.product
    data = {
        "id": line.id, "line_no": line.line_no,
        "bundle_id": line.bundle_id, "bundle_code": bundle.code,
        "product_id": line.product_id,
        "product": {"id": product.id, "sku": product.sku, "name": product.name, "design_no": product.design_no,
                    "color": product.color, "fabric": product.fabric, "gst_rate": product.gst_rate},
        "pieces": line.pieces, "bundle_pieces_total": line.bundle_pieces_total,
        "is_full_bundle": line.pieces == line.bundle_pieces_total,
        "list_price_per_bundle": line.list_price_per_bundle, "list_amount": line.list_amount,
        "list_rate_per_piece": _round(line.list_amount / line.pieces) if line.pieces else ZERO,
        "rate_per_piece": line.rate_per_piece, "rate_overridden": line.rate_overridden,
        "amount": line.amount, "discount_percent": line.discount_percent, "discount_amount": line.discount_amount,
        "bill_discount_share": line.bill_discount_share, "taxable_amount": line.taxable_amount,
        "hsn_code": line.hsn_code, "gst_rate": line.gst_rate,
        "cgst_amount": line.cgst_amount, "sgst_amount": line.sgst_amount, "igst_amount": line.igst_amount,
        "tax_amount": line.tax_amount, "line_total": line.line_total,
        "reservation_id": line.reservation_id,
    }
    if with_cost:
        data["cost_amount"] = line.cost_amount
        data["margin"] = line.taxable_amount - line.cost_amount
    return data


def _customer_block(invoice):
    c = invoice.customer
    if invoice.order_status != "draft" and invoice.customer_name:
        return {"id": invoice.customer_id, "code": c.code if c else None, "name": invoice.customer_name,
                "phone": invoice.customer_phone, "gstin": invoice.customer_gstin,
                "address": invoice.customer_address, "state_code": invoice.place_of_supply}
    if c is None:
        return None
    return {"id": c.id, "code": c.code, "name": c.name, "phone": c.phone, "gstin": c.gstin,
            "address": _address(c), "state_code": c.state_code, "credit_limit": c.credit_limit}


def _address(party):
    parts = [party.address_line1, party.address_line2, party.city,
             " - ".join(p for p in (party.state, party.pincode) if p)]
    return ", ".join(p for p in parts if p) or None


def serialize_invoice(invoice, with_lines=False, with_cost=False):
    data = {
        "id": invoice.id, "doc_type": invoice.doc_type, "doc_label": DOC_LABELS[invoice.doc_type],
        "number": invoice.number, "invoice_date": _iso(invoice.invoice_date), "due_date": _iso(invoice.due_date),
        "order_status": invoice.order_status, "delivery_status": invoice.delivery_status,
        "payment_status": invoice.payment_status,
        "customer_id": invoice.customer_id, "customer": _customer_block(invoice),
        "place_of_supply": invoice.place_of_supply,
        "place_of_supply_name": STATES.get(invoice.place_of_supply) if invoice.place_of_supply else None,
        "is_interstate": invoice.is_interstate,
        "gross_total": invoice.gross_total, "line_discount_total": invoice.line_discount_total,
        "bill_discount": invoice.bill_discount, "subtotal": invoice.subtotal,
        "cgst_total": invoice.cgst_total, "sgst_total": invoice.sgst_total, "igst_total": invoice.igst_total,
        "tax_total": invoice.tax_total, "round_off": invoice.round_off, "total": invoice.total,
        "amount_paid": invoice.amount_paid, "balance_due": invoice.total - invoice.amount_paid,
        "discount_percent": _discount_percent(invoice),
        "override_reason": invoice.override_reason, "override_by": _name(invoice.override_by),
        "credit_override_reason": invoice.credit_override_reason,
        "credit_override_by": _name(invoice.credit_override_by),
        "line_count": len(invoice.lines), "total_pieces": sum(line.pieces for line in invoice.lines),
        "delivery": {
            "method": invoice.delivery_method, "transporter": invoice.transporter, "tracking_no": invoice.tracking_no,
            "vehicle_no": invoice.vehicle_no, "address": invoice.delivery_address,
            "dispatch_date": _iso(invoice.dispatch_date), "expected_delivery_date": _iso(invoice.expected_delivery_date),
            "delivered_at": _iso(invoice.delivered_at),
        },
        "notes": invoice.notes, "cancel_reason": invoice.cancel_reason,
        "replaces_invoice_id": invoice.replaces_invoice_id,
        "replaces_number": invoice.replaces.number if invoice.replaces_invoice_id else None,
        "revision_no": invoice.revision_no, "revised_at": _iso(invoice.revised_at),
        "revised_by": _name(invoice.revised_by),
        "created_at": _iso(invoice.created_at), "updated_at": _iso(invoice.updated_at),
        "created_by": _name(invoice.created_by),
        "confirmed_at": _iso(invoice.confirmed_at), "confirmed_by": _name(invoice.confirmed_by),
        "dispatched_at": _iso(invoice.dispatched_at), "dispatched_by": _name(invoice.dispatched_by),
        "cancelled_at": _iso(invoice.cancelled_at), "cancelled_by": _name(invoice.cancelled_by),
    }
    if with_lines:
        data["lines"] = [serialize_line(line, with_cost) for line in invoice.lines]
        if with_cost:
            data["cost_total"] = sum((line.cost_amount for line in invoice.lines), ZERO)
    return data


def invoice_detail(business_id, invoice, with_cost=False):
    """Everything the invoice screen and the printed bill need."""
    data = serialize_invoice(invoice, with_lines=True, with_cost=with_cost)
    data["hsn_summary"] = hsn_summary(invoice)
    data["amount_in_words"] = rupees_in_words(invoice.total)
    data["print_format"] = _settings(business_id).bill_print_format
    business = db.session.get(Business, business_id)
    data["seller"] = {
        "name": business.name, "legal_name": business.legal_name, "gstin": business.gstin, "phone": business.phone,
        "email": business.email, "address": _address(business), "state": business.state,
        "state_code": business.state_code,
    }
    data["events"] = [serialize_event(e) for e in db.session.execute(
        db.select(InvoiceEvent).where(InvoiceEvent.invoice_id == invoice.id).order_by(InvoiceEvent.id)).scalars()]
    replaced_by = db.session.execute(
        db.select(Invoice.id, Invoice.number, Invoice.order_status)
        .where(Invoice.replaces_invoice_id == invoice.id, Invoice.order_status != "cancelled")).first()
    data["replaced_by"] = ({"id": replaced_by.id, "number": replaced_by.number, "status": replaced_by.order_status}
                           if replaced_by else None)
    if invoice.order_status == "draft" and invoice.replaces_invoice_id:
        original = invoice.replaces
        data["editing"] = {"id": original.id, "number": original.number, "revision_no": original.revision_no,
                           "total": original.total, "invoice_date": _iso(original.invoice_date),
                           "dispatched": original.delivery_status not in BEFORE_DISPATCH,
                           "returned_pieces": {str(k): int(v) for k, v in _returned_by_bundle(original).items()}}
    data["revisions"] = [serialize_revision(r) for r in revisions(invoice.id)] if invoice.revision_no > 1 else []
    # Phase 6: what settled the bill, and goods returned against it.
    data["settlements"], data["returns"] = [], []
    if invoice.order_status != "draft":
        from . import return_service
        bill = customer_account_service.invoice_entry(invoice)
        if bill is not None:
            data["settlements"] = [a for a in customer_account_service.allocations_for_entry(bill.id, "bill")
                                   if not a["voided"] and a["entry_type"] not in ("invoice_cancel", "invoice_revision")]
        returned = return_service.approved_pieces(invoice.id)
        for line in data["lines"]:
            line["returned_pieces"] = int(returned.get(line["id"], 0))
        data["returns"] = [return_service.serialize_return(gr) for gr in return_service.invoice_returns(invoice.id)]
        data["returnable"] = (invoice.delivery_status in return_service.RETURNABLE_DELIVERY
                              and invoice.order_status != "cancelled"
                              and any(line["pieces"] > line["returned_pieces"] for line in data["lines"]))
    return data


def serialize_event(e):
    return {"id": e.id, "kind": e.kind, "from_status": e.from_status, "to_status": e.to_status, "note": e.note,
            "details": e.details or {}, "created_by": _name(e.created_by), "created_at": _iso(e.created_at)}


def hsn_summary(invoice):
    rows = {}
    for line in invoice.lines:
        key = (line.hsn_code or "", line.gst_rate)
        row = rows.setdefault(key, {"hsn_code": line.hsn_code, "gst_rate": line.gst_rate, "pieces": 0,
                                    "taxable_amount": ZERO, "cgst_amount": ZERO, "sgst_amount": ZERO,
                                    "igst_amount": ZERO, "tax_amount": ZERO})
        row["pieces"] += line.pieces
        for field in ("taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "tax_amount"):
            row[field] += getattr(line, field)
    return [rows[k] for k in sorted(rows, key=lambda k: (k[0], k[1]))]


def _discount_percent(invoice):
    if not invoice.gross_total:
        return ZERO
    return _round((invoice.line_discount_total + invoice.bill_discount) * 100 / invoice.gross_total)


# --- lookups ----------------------------------------------------------------------------

def get_invoice(business_id, invoice_id, for_update=False):
    stmt = Invoice.for_business(business_id).where(Invoice.id == invoice_id)
    if for_update:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Invoice)
    invoice = db.session.execute(stmt).unique().scalar_one_or_none()
    if invoice is None:
        raise NotFound("Invoice not found.")
    return invoice


def _customer(business_id, customer_id):
    customer = db.session.execute(
        Customer.for_business(business_id).where(Customer.id == customer_id)).scalar_one_or_none()
    if customer is None:
        raise ValidationError("Customer not found.", {"customer_id": "Choose a valid customer"})
    if not customer.is_active:
        raise ValidationError("This customer is deactivated.", {"customer_id": "Customer is deactivated"})
    return customer


def _settings(business_id):
    return db.session.execute(
        db.select(BusinessSettings).where(BusinessSettings.business_id == business_id)).scalar_one()


def _held_by(invoice_id):
    """Pieces per bundle a bill being edited already holds: reserved before dispatch, sold after
    (those can stay on the edited bill without taking more stock)."""
    if not invoice_id:
        return {}
    original = db.session.get(Invoice, invoice_id)
    dispatched = original.delivery_status not in BEFORE_DISPATCH
    held = {}
    for line in db.session.execute(db.select(InvoiceLine).where(InvoiceLine.invoice_id == invoice_id)).scalars():
        if dispatched:
            held[line.bundle_id] = held.get(line.bundle_id, 0) + line.pieces
        elif line.reservation is not None and line.reservation.status == "active":
            held[line.bundle_id] = held.get(line.bundle_id, 0) + line.reservation.pieces
    return held


def _kept_prices(invoice_id):
    """Bundle price each line of the bill being edited was sold at: an edit keeps it for those bundles."""
    if not invoice_id:
        return {}
    return dict(db.session.execute(db.select(InvoiceLine.bundle_id, InvoiceLine.list_price_per_bundle)
                                   .where(InvoiceLine.invoice_id == invoice_id)).all())


def _returned_by_bundle(invoice):
    """Approved returned pieces per bundle of a bill."""
    from . import return_service
    returned = return_service.approved_pieces(invoice.id)
    out = {}
    for line in invoice.lines:
        if returned.get(line.id):
            out[line.bundle_id] = out.get(line.bundle_id, 0) + int(returned[line.id])
    return out


# --- lines and amounts ------------------------------------------------------------------

def _list_amount(price_per_bundle, pieces, pieces_total):
    return _round(Decimal(price_per_bundle) * pieces / pieces_total)


def _build_lines(business_id, invoice, lines_data, lock=False, held=None):
    """Replace the invoice's lines from validated input; snapshot bundle price, cost, HSN and GST.
    held: pieces per bundle already held for this bill (default: what the bill being edited holds)."""
    if len(lines_data) > MAX_LINES:
        raise ValidationError(f"An invoice can have at most {MAX_LINES} lines.", {"lines": "too_many"})
    ids = [line["bundle_id"] for line in lines_data]
    errors = {}
    seen = set()
    for i, bid in enumerate(ids):
        if bid in seen:
            errors[f"lines.{i}.bundle_id"] = "This bundle is already on the bill"
        seen.add(bid)
    stmt = Bundle.for_business(business_id).where(Bundle.id.in_(ids or [0])).order_by(Bundle.id)
    if lock:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Bundle)
    bundles = {b.id: b for b in db.session.execute(stmt).unique().scalars()}
    held = _held_by(invoice.replaces_invoice_id) if held is None else held
    kept = _kept_prices(invoice.replaces_invoice_id)
    for i, line in enumerate(lines_data):
        bundle = bundles.get(line["bundle_id"])
        if bundle is None:
            errors[f"lines.{i}.bundle_id"] = "Bundle not found"
            continue
        can_sell = bundle.pieces_available + held.get(bundle.id, 0)
        if not bundle.product.is_active:
            errors[f"lines.{i}.bundle_id"] = f"Product {bundle.product.name} is deactivated"
        elif line["pieces"] > bundle.pieces_total:
            errors[f"lines.{i}.pieces"] = f"Bundle {bundle.code} has only {bundle.pieces_total} pieces"
        elif line["pieces"] > can_sell:
            errors[f"lines.{i}.pieces"] = f"Only {can_sell} pieces of bundle {bundle.code} are available"
    if errors:
        raise ValidationError("Please correct the highlighted lines.", errors)

    invoice.lines.clear()
    db.session.flush()
    for i, line in enumerate(lines_data, start=1):
        bundle = bundles[line["bundle_id"]]
        new = InvoiceLine(business_id=business_id, line_no=i, bundle_id=bundle.id, bundle=bundle,
                          product_id=bundle.product_id, product=bundle.product, pieces=line["pieces"],
                          discount_percent=line.get("discount_percent") or ZERO)
        _snapshot(new, bundle)
        if bundle.id in kept:  # editing a bill: bundles already on it keep the price they were sold at
            new.list_price_per_bundle = kept[bundle.id]
            new.list_amount = _list_amount(kept[bundle.id], new.pieces, bundle.pieces_total)
        list_rate = _round(new.list_amount / new.pieces)
        rate = line.get("rate_per_piece")
        new.rate_overridden = rate is not None and rate != list_rate
        new.rate_per_piece = rate if new.rate_overridden else list_rate
        invoice.lines.append(new)
    recalculate(invoice)


def _snapshot(line, bundle):
    """Copy the bundle's current price, cost and the product's HSN / GST onto a line."""
    line.bundle_pieces_total = bundle.pieces_total
    line.list_price_per_bundle = bundle.selling_price_per_bundle
    line.list_amount = _list_amount(bundle.selling_price_per_bundle, line.pieces, bundle.pieces_total)
    line.cost_amount = _list_amount(bundle.purchase_price_per_bundle, line.pieces, bundle.pieces_total)
    line.hsn_code = bundle.product.hsn_code
    line.gst_rate = bundle.product.gst_rate


def recalculate(invoice):
    estimate = invoice.doc_type == "estimate"
    nets = []
    for line in invoice.lines:
        line.amount = line.list_amount if not line.rate_overridden else _round(line.rate_per_piece * line.pieces)
        if not line.rate_overridden:
            line.rate_per_piece = _round(line.list_amount / line.pieces)
        line.discount_amount = _round(line.amount * line.discount_percent / 100)
        nets.append(line.amount - line.discount_amount)
    net_total = sum(nets, ZERO)
    bill_discount = invoice.bill_discount or ZERO
    if bill_discount > net_total:
        raise ValidationError("The bill discount is more than the bill.", {"bill_discount": "More than the bill"})

    # Spread the bill discount over the lines in proportion; the last line takes the rounding.
    remaining = bill_discount
    last = max((i for i, n in enumerate(nets) if n > 0), default=None)
    totals = dict(gross=ZERO, line_disc=ZERO, taxable=ZERO, cgst=ZERO, sgst=ZERO, igst=ZERO)
    for i, line in enumerate(invoice.lines):
        if i == last:
            share = remaining
        else:
            share = _round(bill_discount * nets[i] / net_total) if net_total else ZERO
            share = min(share, remaining)
        remaining -= share
        line.bill_discount_share = share
        line.taxable_amount = nets[i] - share
        line.gst_rate = ZERO if estimate else line.product.gst_rate
        line.hsn_code = line.product.hsn_code
        tax = _round(line.taxable_amount * line.gst_rate / 100)
        if invoice.is_interstate:
            cgst, sgst, igst = ZERO, ZERO, tax
        else:
            cgst = _round(tax / 2)
            cgst, sgst, igst = cgst, tax - cgst, ZERO
        line.cgst_amount, line.sgst_amount, line.igst_amount, line.tax_amount = cgst, sgst, igst, tax
        line.line_total = line.taxable_amount + tax
        totals["gross"] += line.amount
        totals["line_disc"] += line.discount_amount
        totals["taxable"] += line.taxable_amount
        totals["cgst"] += cgst
        totals["sgst"] += sgst
        totals["igst"] += igst
    invoice.gross_total, invoice.line_discount_total = totals["gross"], totals["line_disc"]
    invoice.subtotal = totals["taxable"]
    invoice.cgst_total, invoice.sgst_total, invoice.igst_total = totals["cgst"], totals["sgst"], totals["igst"]
    invoice.tax_total = totals["cgst"] + totals["sgst"] + totals["igst"]
    exact = invoice.subtotal + invoice.tax_total
    invoice.total = _round(exact, RUPEE).quantize(CENT)
    invoice.round_off = invoice.total - exact


def override_needs(business_id, invoice):
    """Why this bill needs a price override (empty list = within billing staff limits)."""
    limit = _settings(business_id).max_staff_discount_percent
    reasons = []
    changed = [line.line_no for line in invoice.lines if line.rate_overridden]
    if changed:
        reasons.append("rate changed on line " + ", ".join(str(n) for n in changed))
    over = [line.line_no for line in invoice.lines if line.discount_percent > limit]
    if over:
        reasons.append(f"discount above {limit}% on line " + ", ".join(str(n) for n in over))
    if _discount_percent(invoice) > limit:
        reasons.append(f"total discount {_discount_percent(invoice)}% is above {limit}%")
    return reasons


def _approved_terms(invoice):
    """What a price override approved: each line's changed rate and discount, and the bill's discount %."""
    if not invoice.override_by_id:
        return None
    return {"lines": {line.bundle_id: (line.rate_per_piece if line.rate_overridden else None, line.discount_percent)
                      for line in invoice.lines},
            "discount": _discount_percent(invoice)}


def _within_approval(business_id, invoice, approved):
    """True if the bill goes no further than the approved override (pieces and other lines may change)."""
    if approved is None:
        return False
    limit = _settings(business_id).max_staff_discount_percent
    for line in invoice.lines:
        rate, discount = approved["lines"].get(line.bundle_id, (None, None))
        if line.rate_overridden and line.rate_per_piece != rate:
            return False
        if line.discount_percent > limit and (discount is None or line.discount_percent > discount):
            return False
    total = _discount_percent(invoice)
    return not (total > limit and total > approved["discount"])


def _apply_override(business_id, invoice, actor, can_override, approved):
    """approved: _approved_terms() taken before this change (None for a new bill)."""
    reasons = override_needs(business_id, invoice)
    if not reasons:
        invoice.override_by_id = None
        return
    if _within_approval(business_id, invoice, approved):
        return  # the earlier approval still covers it
    if not can_override:
        raise Forbidden("This needs a price override (" + "; ".join(reasons) + "). Ask the owner.",
                        details={"reasons": reasons}, code="override_required")
    if not invoice.override_reason:
        raise ValidationError("Give a reason for the price override.",
                              {"override_reason": "Required for a changed rate or a discount above the limit"})
    invoice.override_by_id = actor.id


def _is_interstate(business_id, customer):
    business = db.session.get(Business, business_id)
    if customer is not None and business.state_code and customer.state_code:
        return business.state_code != customer.state_code
    return False


# --- drafts -----------------------------------------------------------------------------

HEADER_FIELDS = ("doc_type", "invoice_date", "due_date", "bill_discount", "notes", "override_reason",
                 "delivery_address")


def create_draft(business_id, actor, data, can_override):
    customer = _customer(business_id, data["customer_id"]) if data.get("customer_id") else None
    invoice = Invoice(business_id=business_id, customer=customer, customer_id=customer.id if customer else None,
                      order_status="draft", created_by_id=actor.id,
                      is_interstate=_is_interstate(business_id, customer),
                      **{k: v for k, v in data.items() if k in HEADER_FIELDS and v is not None})
    invoice.doc_type = data.get("doc_type") or "tax_invoice"
    invoice.bill_discount = data.get("bill_discount") or ZERO
    invoice.invoice_date = data.get("invoice_date") or business_today(business_id)
    db.session.add(invoice)
    _build_lines(business_id, invoice, data.get("lines", []))
    _apply_override(business_id, invoice, actor, can_override, None)
    db.session.flush()
    audit.record("invoice.draft_created", entity_type="invoice", entity_id=invoice.id,
                 details={"doc_type": invoice.doc_type, "total": str(invoice.total)})
    db.session.commit()
    return invoice


def _require_draft(invoice):
    if invoice.order_status != "draft":
        raise Conflict(f"This bill is {invoice.order_status} and can no longer be edited.", code="not_draft")


def update_draft(business_id, actor, invoice_id, data, can_override):
    invoice = get_invoice(business_id, invoice_id, for_update=True)
    _require_draft(invoice)
    approved = _approved_terms(invoice)
    if "customer_id" in data:
        invoice.customer = _customer(business_id, data["customer_id"]) if data["customer_id"] else None
        invoice.customer_id = invoice.customer.id if invoice.customer else None
    invoice.is_interstate = _is_interstate(business_id, invoice.customer)
    for field in HEADER_FIELDS:
        if field in data:
            value = data[field]
            if field == "doc_type":
                value = value or "tax_invoice"
                if invoice.replaces_invoice_id and value != invoice.doc_type:
                    raise ValidationError("An edited bill keeps its type.",
                                          {"doc_type": "Can't change the type of a confirmed bill"})
            elif field == "bill_discount":
                value = value or ZERO
            elif field == "invoice_date" and value is None:
                raise ValidationError("Bill date is required.", {"invoice_date": "This field is required"})
            setattr(invoice, field, value)
    if "lines" in data:
        _build_lines(business_id, invoice, data["lines"])
    else:
        recalculate(invoice)
    _apply_override(business_id, invoice, actor, can_override, approved)
    audit.record("invoice.draft_updated", entity_type="invoice", entity_id=invoice.id,
                 details={"total": str(invoice.total)})
    db.session.commit()
    return invoice


def delete_draft(business_id, invoice_id):
    invoice = get_invoice(business_id, invoice_id, for_update=True)
    _require_draft(invoice)
    audit.record("invoice.draft_deleted", entity_type="invoice", entity_id=invoice.id,
                 details={"total": str(invoice.total), "replaces": invoice.replaces_invoice_id})
    db.session.delete(invoice)
    db.session.commit()


# --- status changes (nothing below commits; endpoints use atomic_idempotent) ---------------

def _event(invoice, actor, kind, from_status, to_status, note=None, details=None):
    db.session.add(InvoiceEvent(business_id=invoice.business_id, invoice_id=invoice.id, kind=kind,
                                from_status=from_status, to_status=to_status, note=note,
                                details={k: v for k, v in (details or {}).items() if v not in (None, "")},
                                created_by_id=actor.id))


def _set_order(invoice, actor, status, note=None):
    if invoice.order_status != status:
        _event(invoice, actor, "order", invoice.order_status, status, note)
        invoice.order_status = status


def _set_delivery(invoice, actor, status, note=None, details=None):
    _event(invoice, actor, "delivery", invoice.delivery_status, status, note, details)
    invoice.delivery_status = status


def _release_all(business_id, actor, invoice, note):
    for line in sorted(invoice.lines, key=lambda line: line.bundle_id):
        if line.reservation is not None and line.reservation.status == "active":
            inventory_service.release(business_id, actor, line.reservation_id, note=note)


def _confirm_checks(business_id, invoice):
    if not invoice.lines:
        raise BusinessRuleError("Add at least one bundle before confirming.")
    if invoice.customer_id is None:
        raise BusinessRuleError("Choose the customer before confirming.", code="customer_required")
    if not invoice.customer.is_active:
        raise BusinessRuleError("The customer is deactivated. Reactivate it or choose another customer.")
    business = db.session.get(Business, business_id)
    if invoice.doc_type == "tax_invoice" and any(line.product.gst_rate > 0 for line in invoice.lines) \
            and not business.state_code:
        raise BusinessRuleError("Set your business's GST state in Business settings before issuing tax invoices.",
                                code="business_state_missing")
    return business


def _credit_terms(business_id, invoice, customer, new_amount, released, can_credit_override, credit_reason, actor):
    """Credit limit check for a bill being confirmed (bundles are locked; the customer next)."""
    over = customer_account_service.credit_check(business_id, customer, new_amount, released=released)
    if over is not None:
        if not can_credit_override:
            raise Forbidden(f"This bill takes {customer.name} over their credit limit of ₹{customer.credit_limit:,.2f} "
                            f"by ₹{Decimal(over['over_by']):,.2f}. Take a payment, or ask the owner or manager.",
                            details=over, code="credit_limit_exceeded")
        if not credit_reason:
            # Same code as the staff block, with the figures, so the screen can show them and ask for the reason.
            raise ValidationError("Give a reason for going over the credit limit.",
                                  {**over, "credit_override_reason": "Required when over the credit limit"},
                                  code="credit_limit_exceeded")
        invoice.credit_override_reason, invoice.credit_override_by_id = credit_reason, actor.id
    else:
        invoice.credit_override_reason = invoice.credit_override_by_id = None


def _copy_customer(business_id, invoice, customer, business):
    invoice.customer_name, invoice.customer_phone = customer.name, customer.phone
    invoice.customer_gstin, invoice.customer_address = customer.gstin, _address(customer)
    invoice.place_of_supply = customer.state_code or business.state_code


def confirm(business_id, actor, invoice_id, can_override, can_edit=False, can_credit_override=False,
            credit_reason=None, payment=None, edit_reason=None):
    """payment: optional money taken at the counter {amount, payment_method_id, reference_no} (needs
    payments.create, checked by the API). It counts against the credit limit check.
    A draft made by edit() is applied to the bill it edits (see _confirm_edit) and that bill is returned."""
    invoice = get_invoice(business_id, invoice_id, for_update=True)
    if invoice.order_status != "draft":
        raise Conflict(f"This bill was already confirmed as {invoice.number}.", code="already_confirmed")
    if invoice.replaces_invoice_id:
        return _confirm_edit(business_id, actor, invoice, can_override, can_edit, can_credit_override,
                             credit_reason, payment, edit_reason)
    business = _confirm_checks(business_id, invoice)
    customer = invoice.customer

    # Re-read bundle prices and stock under lock; amounts are frozen from here on.
    invoice.is_interstate = _is_interstate(business_id, customer)
    lines_data = [{"bundle_id": line.bundle_id, "pieces": line.pieces, "discount_percent": line.discount_percent,
                   "rate_per_piece": line.rate_per_piece if line.rate_overridden else None}
                  for line in invoice.lines]
    approved = _approved_terms(invoice)
    _build_lines(business_id, invoice, lines_data, lock=True)
    _apply_override(business_id, invoice, actor, can_override, approved)

    invoice.number = next_number(business_id, "invoice" if invoice.doc_type == "tax_invoice" else "estimate")
    _copy_customer(business_id, invoice, customer, business)
    if invoice.due_date is None:
        invoice.due_date = invoice.invoice_date + timedelta(days=_settings(business_id).default_invoice_due_days)
    for line in sorted(invoice.lines, key=lambda line: line.bundle_id):
        res = inventory_service.reserve(business_id, actor, line.bundle_id, line.pieces, "invoice", invoice.id,
                                        note=f"Bill {invoice.number}")
        line.reservation_id = res.id
    now = utcnow()
    invoice.confirmed_at, invoice.confirmed_by_id = now, actor.id
    _event(invoice, actor, "order", "draft", "confirmed", f"{DOC_LABELS[invoice.doc_type]} {invoice.number}")
    invoice.order_status = "confirmed"

    # Money: the bill is owed from now. Credit limit first (bundles are locked; the customer next).
    customer_account_service.lock_customer(business_id, customer.id)
    received = payment["amount"] if payment else Decimal("0")
    if payment and received > invoice.total:
        raise ValidationError("The amount received is more than the bill.", {"payment.amount": "More than the bill"})
    _credit_terms(business_id, invoice, customer, invoice.total - received, ZERO, can_credit_override,
                  credit_reason, actor)
    customer_account_service.post_invoice(invoice, actor)
    if payment:
        customer_account_service.create_payment(business_id, actor, {
            "customer_id": customer.id, "amount": received, "payment_method_id": payment["payment_method_id"],
            "payment_date": business_today(business_id), "reference_no": payment.get("reference_no"),
            "invoice_id": invoice.id, "notes": f"Received at the counter with {invoice.number}"})
    else:
        customer_account_service.settle(business_id, customer.id, actor)
    audit.record("invoice.confirmed", entity_type="invoice", entity_id=invoice.id,
                 details={"number": invoice.number, "total": str(invoice.total),
                          "override": invoice.override_reason if invoice.override_by_id else None})
    db.session.flush()
    return invoice


# --- editing a confirmed bill (same number) -----------------------------------------------

LINE_COPY = ("line_no", "pieces", "bundle_pieces_total", "list_price_per_bundle", "list_amount", "rate_per_piece",
             "rate_overridden", "discount_percent", "hsn_code", "gst_rate", "cost_amount")
HEADER_COPY = ("invoice_date", "due_date", "bill_discount", "notes", "override_reason", "override_by_id",
               "delivery_address", "is_interstate")


def _jsonable(data):
    return json.loads(json.dumps(data, default=str))


def _open_return(invoice_id):
    return db.session.execute(db.select(GoodsReturn.number).where(
        GoodsReturn.invoice_id == invoice_id, GoodsReturn.status == "draft").limit(1)).scalar_one_or_none()


def _editable(original):
    if original.order_status not in EDITABLE_ORDER:
        raise Conflict(f"This bill is {original.order_status} and can't be edited.", code="not_editable")
    open_return = _open_return(original.id)
    if open_return:
        raise Conflict(f"Goods return {open_return} on this bill is still open. Approve or cancel it first.",
                       details={"return": open_return}, code="return_open")


def _confirm_edit(business_id, actor, draft, can_override, can_edit, can_credit_override, credit_reason, payment,
                  reason):
    if not can_edit:
        raise Forbidden("Editing a confirmed bill needs the owner or a manager.", code="edit_not_allowed")
    if payment:
        raise ValidationError("Take money with a receipt after saving the edit.", {"payment": "Not on an edit"})
    if not reason:
        raise ValidationError("Give a reason for editing the bill.", {"edit_reason": "Required to edit a bill"})
    original = get_invoice(business_id, draft.replaces_invoice_id, for_update=True)
    _editable(original)
    if draft.doc_type != original.doc_type:
        raise ValidationError("An edited bill keeps its type.", {"doc_type": "Can't change the type"})
    business = _confirm_checks(business_id, draft)
    customer = draft.customer
    dispatched = original.delivery_status not in BEFORE_DISPATCH

    # Returned pieces stay on the bill: a line with returns can't go below what was returned.
    returned = _returned_by_bundle(original)
    wanted = {line.bundle_id: line.pieces for line in draft.lines}
    errors = {}
    for bundle_id, pieces in returned.items():
        if wanted.get(bundle_id, 0) < pieces:
            code = next(line.bundle.code for line in original.lines if line.bundle_id == bundle_id)
            errors[f"bundle.{bundle_id}"] = f"{pieces} pieces of bundle {code} were returned; keep at least {pieces}"
    if errors:
        raise ValidationError("Pieces already returned can't be taken off the bill.", errors, code="returned_pieces")
    removed = [line for line in original.lines if line.bundle_id not in wanted]
    if removed:
        on_return = db.session.execute(db.select(GoodsReturnLine.invoice_line_id).where(
            GoodsReturnLine.invoice_line_id.in_([line.id for line in removed])).limit(1)).first()
        if on_return:
            raise ValidationError("A bundle that was on a goods return (even a cancelled one) can't be removed.",
                                  {"lines": "Keep that bundle on the bill"}, code="returned_pieces")

    # Lock every bundle involved, in id order, before moving any stock.
    for bundle_id in sorted(set(wanted) | {line.bundle_id for line in original.lines}):
        inventory_service.get_bundle(business_id, bundle_id, for_update=True)
    snapshot = _jsonable({**serialize_invoice(original, with_lines=True, with_cost=True),
                          "hsn_summary": hsn_summary(original)})
    old_total, old_customer_id = original.total, original.customer_id
    old_pieces = {}
    for line in original.lines:
        old_pieces[line.bundle_id] = old_pieces.get(line.bundle_id, 0) + line.pieces
    if not dispatched:
        _release_all(business_id, actor, original, note=f"Bill {original.number} edited")

    # Re-check the draft against stock under lock: what the bill already holds can stay on it.
    draft.is_interstate = _is_interstate(business_id, customer)
    lines_data = [{"bundle_id": line.bundle_id, "pieces": line.pieces, "discount_percent": line.discount_percent,
                   "rate_per_piece": line.rate_per_piece if line.rate_overridden else None}
                  for line in draft.lines]
    approved = _approved_terms(draft)
    _build_lines(business_id, draft, lines_data, lock=True, held=old_pieces if dispatched else {})
    _apply_override(business_id, draft, actor, can_override, approved)

    # Apply the draft to the bill: header, customer, then lines matched by bundle (returns point at lines).
    for field in HEADER_COPY:
        setattr(original, field, getattr(draft, field))
    if original.due_date is None:
        original.due_date = original.invoice_date + timedelta(days=_settings(business_id).default_invoice_due_days)
    original.customer_id, original.customer = customer.id, customer
    _copy_customer(business_id, original, customer, business)
    by_bundle = {line.bundle_id: line for line in original.lines}
    for line in removed:
        original.lines.remove(line)
    db.session.flush()
    for src in draft.lines:
        line = by_bundle.get(src.bundle_id)
        if line is None:
            line = InvoiceLine(business_id=business_id, bundle_id=src.bundle_id, bundle=src.bundle,
                               product_id=src.product_id, product=src.product)
            original.lines.append(line)
        for field in LINE_COPY:
            setattr(line, field, getattr(src, field))
    original.lines.sort(key=lambda line: line.line_no)
    recalculate(original)
    db.session.flush()

    # Stock by the difference.
    note = f"Bill {original.number} edited"
    if dispatched:
        for bundle_id in sorted(set(wanted) | set(old_pieces)):
            delta = wanted.get(bundle_id, 0) - old_pieces.get(bundle_id, 0)
            if delta == 0:
                continue
            bundle = inventory_service.get_bundle(business_id, bundle_id, for_update=True)
            from_bucket, to_bucket = ("available", "sold") if delta > 0 else ("sold", "available")
            stock.move(bundle, from_bucket, to_bucket, abs(delta), movement_type="bill_edit", actor=actor,
                       reference_type="invoice", reference_id=original.id, note=note)
        for line in original.lines:
            if line.reservation is None or line.reservation.status != "consumed":
                line.reservation_id = None
    else:
        for line in sorted(original.lines, key=lambda line: line.bundle_id):
            res = inventory_service.reserve(business_id, actor, line.bundle_id, line.pieces, "invoice", original.id,
                                            note=note)
            line.reservation_id = res.id

    # Money: lock both customers (id order), check the credit limit, re-post the bill.
    for customer_id in sorted({old_customer_id, customer.id}):
        customer_account_service.lock_customer(business_id, customer_id)
    released = old_total if old_customer_id == customer.id else ZERO
    _credit_terms(business_id, original, customer, original.total, released, can_credit_override, credit_reason,
                  actor)

    db.session.add(InvoiceRevision(business_id=business_id, invoice_id=original.id, revision_no=original.revision_no,
                                   snapshot=snapshot, total_before=old_total, total_after=original.total,
                                   reason=reason, created_by_id=actor.id))
    original.revision_no += 1
    original.revised_at, original.revised_by_id = utcnow(), actor.id
    customer_account_service.revise_invoice(original, actor, reason)
    _event(original, actor, "edit", original.order_status, original.order_status,
           f"Edited (version {original.revision_no}): {reason}",
           {"total_before": str(old_total), "total_after": str(original.total),
            "customer_before": old_customer_id if old_customer_id != customer.id else None})
    audit.record("invoice.edited", entity_type="invoice", entity_id=original.id,
                 details={"number": original.number, "version": original.revision_no, "reason": reason,
                          "total_before": str(old_total), "total_after": str(original.total),
                          "dispatched": dispatched})
    db.session.delete(draft)
    db.session.flush()
    return original


def revisions(invoice_id):
    return db.session.execute(db.select(InvoiceRevision).where(InvoiceRevision.invoice_id == invoice_id)
                              .order_by(InvoiceRevision.revision_no)).scalars().all()


def serialize_revision(r, with_snapshot=False):
    data = {"id": r.id, "revision_no": r.revision_no, "total_before": r.total_before, "total_after": r.total_after,
            "reason": r.reason, "created_at": _iso(r.created_at), "created_by": _name(r.created_by)}
    if with_snapshot:
        data["snapshot"] = r.snapshot
    return data


def get_revision(business_id, invoice_id, revision_no):
    r = db.session.execute(db.select(InvoiceRevision).where(
        InvoiceRevision.business_id == business_id, InvoiceRevision.invoice_id == invoice_id,
        InvoiceRevision.revision_no == revision_no)).scalar_one_or_none()
    if r is None:
        raise NotFound("That version of the bill was not found.")
    return r


DISPATCH_FIELDS = ("transporter", "tracking_no", "vehicle_no", "delivery_address", "expected_delivery_date")


def dispatch(business_id, actor, invoice_id, data):
    invoice = get_invoice(business_id, invoice_id, for_update=True)
    if invoice.order_status == "draft":
        raise Conflict("Confirm the bill before dispatching it.", code="not_confirmed")
    if invoice.order_status == "cancelled":
        raise Conflict("This bill is cancelled.", code="cancelled")
    if invoice.delivery_status not in BEFORE_DISPATCH:
        raise Conflict("This bill was already dispatched.", code="already_dispatched")
    for line in sorted(invoice.lines, key=lambda line: line.bundle_id):
        inventory_service.consume(business_id, actor, line.reservation_id, note=f"Bill {invoice.number}")
    method = data["delivery_method"]
    invoice.delivery_method = method
    for field in DISPATCH_FIELDS:
        if data.get(field) is not None:
            setattr(invoice, field, data[field])
    invoice.dispatch_date = data.get("dispatch_date") or business_today(business_id)
    now = utcnow()
    invoice.dispatched_at, invoice.dispatched_by_id = now, actor.id
    details = {"method": method, **{f: str(data[f]) if data.get(f) is not None else None for f in DISPATCH_FIELDS}}
    if method == "pickup":
        _set_delivery(invoice, actor, "delivered", data.get("note") or "Collected by the customer", details)
        invoice.delivered_at = now
        _set_order(invoice, actor, "completed")
    else:
        _set_delivery(invoice, actor, "dispatched", data.get("note"), details)
        _set_order(invoice, actor, "processing")
    audit.record("invoice.dispatched", entity_type="invoice", entity_id=invoice.id,
                 details={"number": invoice.number, "method": method})
    db.session.flush()
    return invoice


def _open_amendment(invoice_id):
    return db.session.execute(db.select(Invoice).where(
        Invoice.replaces_invoice_id == invoice_id, Invoice.order_status == "draft")).scalar_one_or_none()


def cancel(business_id, actor, invoice_id, reason):
    invoice = get_invoice(business_id, invoice_id, for_update=True)
    if invoice.order_status == "draft":
        raise Conflict("Drafts are deleted, not cancelled.", code="is_draft")
    if invoice.order_status == "cancelled":
        raise Conflict("This bill is already cancelled.", code="already_cancelled")
    if invoice.delivery_status not in BEFORE_DISPATCH:
        raise Conflict("Goods on this bill were already dispatched. Take them back with a goods return instead.",
                       code="already_dispatched")
    _release_all(business_id, actor, invoice, note=f"Bill {invoice.number} cancelled")
    amendment = _open_amendment(invoice.id)
    if amendment is not None:
        db.session.delete(amendment)
    invoice.cancel_reason = reason
    invoice.cancelled_at, invoice.cancelled_by_id = utcnow(), actor.id
    _set_order(invoice, actor, "cancelled", reason)
    customer_account_service.lock_customer(business_id, invoice.customer_id)
    customer_account_service.cancel_invoice(invoice, actor, reason)
    audit.record("invoice.cancelled", entity_type="invoice", entity_id=invoice.id,
                 details={"number": invoice.number, "reason": reason})
    db.session.flush()
    return invoice


def edit(business_id, actor, invoice_id):
    """Start editing a confirmed bill: a draft copy linked to it. The bill stays as it is until the
    draft is confirmed with a reason (then it keeps its number). Any stage, even after dispatch."""
    original = get_invoice(business_id, invoice_id, for_update=True)
    _editable(original)
    existing = _open_amendment(original.id)
    if existing is not None:
        raise Conflict("This bill is already being edited.", details={"invoice_id": existing.id},
                       code="edit_open")
    draft = Invoice(business_id=business_id, doc_type=original.doc_type, customer_id=original.customer_id,
                    customer=original.customer, order_status="draft", invoice_date=original.invoice_date,
                    due_date=original.due_date, bill_discount=original.bill_discount, notes=original.notes,
                    override_reason=original.override_reason, override_by_id=original.override_by_id,
                    delivery_address=original.delivery_address, is_interstate=original.is_interstate,
                    replaces_invoice_id=original.id, created_by_id=actor.id)
    db.session.add(draft)
    for line in original.lines:
        draft.lines.append(InvoiceLine(
            business_id=business_id, line_no=line.line_no, bundle_id=line.bundle_id, bundle=line.bundle,
            product_id=line.product_id, product=line.product, pieces=line.pieces,
            bundle_pieces_total=line.bundle_pieces_total, list_price_per_bundle=line.list_price_per_bundle,
            list_amount=line.list_amount, rate_per_piece=line.rate_per_piece, rate_overridden=line.rate_overridden,
            discount_percent=line.discount_percent, hsn_code=line.hsn_code, gst_rate=line.gst_rate,
            cost_amount=line.cost_amount))
    recalculate(draft)
    db.session.flush()
    audit.record("invoice.edit_started", entity_type="invoice", entity_id=draft.id,
                 details={"invoice": original.number})
    return draft


# --- delivery tracking ------------------------------------------------------------------

def add_delivery_event(business_id, actor, invoice_id, data):
    """Move the delivery along (or just record a note / tracking update)."""
    invoice = get_invoice(business_id, invoice_id, for_update=True)
    if invoice.order_status in ("draft", "cancelled"):
        raise Conflict(f"This bill is {invoice.order_status}.", code="not_open")
    current, status = invoice.delivery_status, data.get("status") or invoice.delivery_status
    if status == "dispatched" and current in BEFORE_DISPATCH:
        raise BusinessRuleError("Use Dispatch: it also moves the stock out.", code="use_dispatch")
    if status != current:
        allowed = _next_delivery(current)
        if status not in allowed:
            raise BusinessRuleError(
                f"Delivery can't go from {current.replace('_', ' ')} to {status.replace('_', ' ')}.",
                details={"allowed": allowed}, code="invalid_transition")
    for field in DISPATCH_FIELDS:
        if data.get(field) is not None:
            setattr(invoice, field, data[field])
    details = {f: str(data[f]) for f in DISPATCH_FIELDS if data.get(f) is not None}
    if status == current and not details and not data.get("note"):
        raise ValidationError("Nothing to record.", {"status": "Choose a new status or add a note"})
    _set_delivery(invoice, actor, status, data.get("note"), details)
    if status == "ready_for_dispatch":
        _set_order(invoice, actor, "processing")
    elif status == "in_shop" and current == "ready_for_dispatch":
        _set_order(invoice, actor, "confirmed")
    elif status == "delivered":
        invoice.delivered_at = utcnow()
        _set_order(invoice, actor, "completed")
    audit.record("invoice.delivery_updated", entity_type="invoice", entity_id=invoice.id,
                 details={"from": current, "to": status})
    db.session.flush()
    return invoice


def _next_delivery(current):
    if current == "in_shop":
        return ["ready_for_dispatch"]
    if current == "ready_for_dispatch":
        return ["in_shop"]
    if current in AFTER_DISPATCH:
        later = DELIVERY_STATUSES[DELIVERY_STATUSES.index(current) + 1:]
        return [s for s in later if s != "dispatched"]
    return []  # delivered / failed_returned are final
