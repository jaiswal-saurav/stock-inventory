"""Purchases: draft -> posted.

A draft can be edited or deleted freely; it has no effect on stock or balances.
Posting (one transaction, row-locked):
  * assigns the purchase number,
  * creates `bundle_count` bundles per line, each with `pieces_per_bundle` pieces, a bundle code
    and an opaque QR token,
  * writes one +pieces 'purchase' stock movement per bundle,
  * credits the supplier ledger with the purchase total,
  * credits the agent (if bought through one) with the commission: commission_percent of the
    value before GST (decision Q19).
A posted purchase is never edited. (Corrections come with purchase returns / adjustments.)

Tax: prices exclude GST. Same state (business vs supplier GST state code) -> CGST + SGST,
different state -> IGST. Amounts are rounded half-up to paise per line.
"""
import secrets
from decimal import ROUND_HALF_UP, Decimal

from models import (
    Bundle, BundleQrCode, Business, Product, Purchase, PurchaseLine, StockMovement, Supplier, SupplierLedgerEntry, db,
    utcnow,
)
from utils.http import BusinessRuleError, Conflict, NotFound, ValidationError

from . import audit
from .catalog_service import _iso
from .sequences import next_number

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_LINES = 200
MAX_BUNDLES_PER_LINE = 500
MAX_PIECES_PER_BUNDLE = 1000


def _round(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


# --- serialisation ----------------------------------------------------------------------

def serialize_line(line):
    return {
        "id": line.id,
        "line_no": line.line_no,
        "product": {"id": line.product.id, "sku": line.product.sku, "name": line.product.name,
                    "design_no": line.product.design_no},
        "product_id": line.product_id,
        "bundle_count": line.bundle_count,
        "pieces_per_bundle": line.pieces_per_bundle,
        "total_pieces": line.bundle_count * line.pieces_per_bundle,
        "purchase_price_per_bundle": line.purchase_price_per_bundle,
        "selling_price_per_bundle": line.selling_price_per_bundle,
        "hsn_code": line.hsn_code,
        "gst_rate": line.gst_rate,
        "taxable_amount": line.taxable_amount,
        "cgst_amount": line.cgst_amount,
        "sgst_amount": line.sgst_amount,
        "igst_amount": line.igst_amount,
        "tax_amount": line.tax_amount,
        "line_total": line.line_total,
    }


def serialize_purchase(purchase, with_lines=False):
    data = {
        "id": purchase.id,
        "number": purchase.number,
        "status": purchase.status,
        "supplier": {"id": purchase.supplier.id, "code": purchase.supplier.code, "name": purchase.supplier.name,
                     "state_code": purchase.supplier.state_code, "gstin": purchase.supplier.gstin},
        "supplier_id": purchase.supplier_id,
        "supplier_invoice_no": purchase.supplier_invoice_no,
        "supplier_invoice_date": _iso(purchase.supplier_invoice_date),
        "purchase_date": _iso(purchase.purchase_date),
        "is_interstate": purchase.is_interstate,
        "subtotal": purchase.subtotal,
        "cgst_total": purchase.cgst_total,
        "sgst_total": purchase.sgst_total,
        "igst_total": purchase.igst_total,
        "tax_total": purchase.tax_total,
        "round_off": purchase.round_off,
        "total": purchase.total,
        "agent": ({"id": purchase.agent.id, "code": purchase.agent.code, "name": purchase.agent.name}
                  if purchase.agent else None),
        "agent_id": purchase.agent_id,
        "commission_percent": purchase.commission_percent,
        "commission_amount": purchase.commission_amount,
        "bundle_count": sum(line.bundle_count for line in purchase.lines),
        "total_pieces": sum(line.bundle_count * line.pieces_per_bundle for line in purchase.lines),
        "line_count": len(purchase.lines),
        "notes": purchase.notes,
        "created_at": _iso(purchase.created_at),
        "posted_at": _iso(purchase.posted_at),
        "created_by": purchase.created_by.full_name if purchase.created_by else None,
        "posted_by": purchase.posted_by.full_name if purchase.posted_by else None,
    }
    if with_lines:
        data["lines"] = [serialize_line(line) for line in purchase.lines]
    return data


# --- helpers ----------------------------------------------------------------------------

def get_purchase(business_id, purchase_id, for_update=False):
    stmt = Purchase.for_business(business_id).where(Purchase.id == purchase_id)
    if for_update:
        # Lock only the purchase row (the joined supplier must not be locked by FOR UPDATE).
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Purchase)
    purchase = db.session.execute(stmt).unique().scalar_one_or_none()
    if purchase is None:
        raise NotFound("Purchase not found.")
    return purchase


def _supplier(business_id, supplier_id):
    supplier = db.session.execute(Supplier.for_business(business_id).where(Supplier.id == supplier_id)).scalar_one_or_none()
    if supplier is None:
        raise ValidationError("Supplier not found.", {"supplier_id": "Choose a valid supplier"})
    if not supplier.is_active:
        raise ValidationError("This supplier is deactivated.", {"supplier_id": "Supplier is deactivated"})
    return supplier


def _is_interstate(business_id, supplier):
    business = db.session.get(Business, business_id)
    if business.state_code and supplier.state_code:
        return business.state_code != supplier.state_code
    return False


def _check_duplicate_bill(business_id, supplier_id, bill_no, exclude_id=None):
    if not bill_no:
        return
    stmt = db.select(Purchase.id, Purchase.number).where(
        Purchase.business_id == business_id, Purchase.supplier_id == supplier_id,
        db.func.lower(Purchase.supplier_invoice_no) == bill_no.lower(), Purchase.status != "cancelled")
    if exclude_id:
        stmt = stmt.where(Purchase.id != exclude_id)
    found = db.session.execute(stmt).first()
    if found:
        ref = found.number or f"draft #{found.id}"
        raise Conflict(f"This supplier bill is already entered ({ref}).",
                       {"supplier_invoice_no": f"Already entered in {ref}"})


def _build_lines(business_id, purchase, lines_data):
    """Replace the purchase's lines from validated input and recompute every amount."""
    if len(lines_data) > MAX_LINES:
        raise ValidationError(f"A purchase can have at most {MAX_LINES} lines.", {"lines": "too_many"})
    product_ids = {line["product_id"] for line in lines_data}
    products = {p.id: p for p in db.session.execute(
        Product.for_business(business_id).where(Product.id.in_(product_ids))).scalars()} if product_ids else {}
    errors = {}
    for i, line in enumerate(lines_data):
        product = products.get(line["product_id"])
        if product is None:
            errors[f"lines.{i}.product_id"] = "Product not found"
        elif not product.is_active:
            errors[f"lines.{i}.product_id"] = "Product is deactivated"
    if errors:
        raise ValidationError("Please correct the highlighted lines.", errors)

    purchase.lines.clear()
    db.session.flush()
    for i, line in enumerate(lines_data, start=1):
        product = products[line["product_id"]]
        gst_rate = line["gst_rate"] if line.get("gst_rate") is not None else product.gst_rate
        purchase.lines.append(PurchaseLine(
            business_id=business_id, line_no=i, product_id=product.id, product=product,
            bundle_count=line["bundle_count"], pieces_per_bundle=line["pieces_per_bundle"],
            purchase_price_per_bundle=line["purchase_price_per_bundle"],
            selling_price_per_bundle=line["selling_price_per_bundle"],
            hsn_code=line.get("hsn_code") or product.hsn_code, gst_rate=gst_rate))
    recalculate(purchase)


def recalculate(purchase):
    totals = dict(subtotal=ZERO, cgst=ZERO, sgst=ZERO, igst=ZERO)
    for line in purchase.lines:
        taxable = _round(Decimal(line.bundle_count) * line.purchase_price_per_bundle)
        tax = _round(taxable * line.gst_rate / 100)
        if purchase.is_interstate:
            cgst, sgst, igst = ZERO, ZERO, tax
        else:
            cgst = _round(tax / 2)
            cgst, sgst, igst = cgst, tax - cgst, ZERO
        line.taxable_amount, line.cgst_amount, line.sgst_amount, line.igst_amount = taxable, cgst, sgst, igst
        line.tax_amount = tax
        line.line_total = taxable + tax
        totals["subtotal"] += taxable
        totals["cgst"] += cgst
        totals["sgst"] += sgst
        totals["igst"] += igst
    purchase.subtotal = totals["subtotal"]
    purchase.cgst_total, purchase.sgst_total, purchase.igst_total = totals["cgst"], totals["sgst"], totals["igst"]
    purchase.tax_total = totals["cgst"] + totals["sgst"] + totals["igst"]
    purchase.total = purchase.subtotal + purchase.tax_total + (purchase.round_off or ZERO)
    purchase.commission_amount = (_round(purchase.subtotal * (purchase.commission_percent or ZERO) / 100)
                                  if purchase.agent_id else ZERO)


def _apply_agent(business_id, purchase, data):
    """Set the agent and commission %. Choosing an agent without a % takes the agent's default;
    clearing the agent clears the commission."""
    if "agent_id" in data:
        if data["agent_id"] is None:
            purchase.agent_id, purchase.agent = None, None
        elif data["agent_id"] != purchase.agent_id:
            from . import agent_service
            agent = agent_service.get_agent(business_id, data["agent_id"], active_only=True)
            purchase.agent_id, purchase.agent = agent.id, agent
            if data.get("commission_percent") is None:
                purchase.commission_percent = agent.commission_percent
    if data.get("commission_percent") is not None:
        purchase.commission_percent = data["commission_percent"]
    if purchase.agent_id is None:
        purchase.commission_percent = ZERO


# --- drafts -----------------------------------------------------------------------------

HEADER_FIELDS = ("supplier_invoice_no", "supplier_invoice_date", "purchase_date", "round_off", "notes")


def create_draft(business_id, actor, data):
    supplier = _supplier(business_id, data["supplier_id"])
    _check_duplicate_bill(business_id, supplier.id, data.get("supplier_invoice_no"))
    purchase = Purchase(business_id=business_id, supplier_id=supplier.id, supplier=supplier, status="draft",
                        created_by_id=actor.id, is_interstate=_is_interstate(business_id, supplier),
                        **{k: v for k, v in data.items() if k in HEADER_FIELDS and v is not None})
    purchase.round_off = data.get("round_off") or ZERO
    purchase.commission_percent = ZERO
    _apply_agent(business_id, purchase, data)
    db.session.add(purchase)
    _build_lines(business_id, purchase, data.get("lines", []))
    db.session.flush()
    audit.record("purchase.draft_created", entity_type="purchase", entity_id=purchase.id,
                 details={"supplier_id": supplier.id, "total": str(purchase.total)})
    db.session.commit()
    return purchase


def _require_draft(purchase):
    if purchase.status != "draft":
        raise Conflict(f"This purchase is {purchase.status} and can no longer be changed.", code="not_draft")


def update_draft(business_id, purchase_id, data):
    purchase = get_purchase(business_id, purchase_id, for_update=True)
    _require_draft(purchase)
    if "supplier_id" in data and data["supplier_id"] != purchase.supplier_id:
        purchase.supplier = _supplier(business_id, data["supplier_id"])
    purchase.is_interstate = _is_interstate(business_id, purchase.supplier)
    bill_no = data.get("supplier_invoice_no", purchase.supplier_invoice_no)
    _check_duplicate_bill(business_id, purchase.supplier.id, bill_no, exclude_id=purchase.id)
    for field in HEADER_FIELDS:
        if field in data:
            if field == "purchase_date" and data[field] is None:
                raise ValidationError("Purchase date is required.", {"purchase_date": "This field is required"})
            setattr(purchase, field, data[field] if data[field] is not None or field != "round_off" else ZERO)
    _apply_agent(business_id, purchase, data)
    if "lines" in data:
        _build_lines(business_id, purchase, data["lines"])
    else:
        recalculate(purchase)
    audit.record("purchase.draft_updated", entity_type="purchase", entity_id=purchase.id,
                 details={"total": str(purchase.total)})
    db.session.commit()
    return purchase


def delete_draft(business_id, purchase_id):
    purchase = get_purchase(business_id, purchase_id, for_update=True)
    _require_draft(purchase)
    audit.record("purchase.draft_deleted", entity_type="purchase", entity_id=purchase.id,
                 details={"supplier_id": purchase.supplier_id, "total": str(purchase.total)})
    db.session.delete(purchase)
    db.session.commit()


# --- posting ----------------------------------------------------------------------------

def post_purchase(business_id, actor, purchase_id):
    """Post a draft. Does not commit: the caller (atomic_idempotent) commits once."""
    purchase = get_purchase(business_id, purchase_id, for_update=True)
    if purchase.status == "posted":
        raise Conflict(f"This purchase was already posted as {purchase.number}.", code="already_posted")
    _require_draft(purchase)

    if not purchase.lines:
        raise BusinessRuleError("Add at least one line before posting.")
    supplier = purchase.supplier
    if not supplier.is_active:
        raise BusinessRuleError("The supplier is deactivated. Reactivate it or choose another supplier.")
    inactive = [line.product.name for line in purchase.lines if not line.product.is_active]
    if inactive:
        raise BusinessRuleError(f"Deactivated products can't be received: {', '.join(inactive)}.")
    for line in purchase.lines:
        if line.bundle_count > MAX_BUNDLES_PER_LINE or line.pieces_per_bundle > MAX_PIECES_PER_BUNDLE:
            raise BusinessRuleError(f"Line {line.line_no} is too large to post.")

    taxed = any(line.gst_rate > 0 for line in purchase.lines)
    if taxed:
        business = db.session.get(Business, business_id)
        if not business.state_code:
            raise BusinessRuleError("Set your business's GST state in Business settings before posting taxed purchases.",
                                    code="business_state_missing")
        if not supplier.state_code:
            raise BusinessRuleError(f"Set the state (or GSTIN) for supplier {supplier.name} before posting, "
                                    "so CGST/SGST or IGST can be decided.", code="supplier_state_missing")
    _check_duplicate_bill(business_id, supplier.id, purchase.supplier_invoice_no, exclude_id=purchase.id)
    if purchase.agent is not None and not purchase.agent.is_active:
        raise BusinessRuleError("The agent is deactivated. Reactivate it or remove the agent from this purchase.")

    # Totals are recomputed from the lines at the moment of posting.
    purchase.is_interstate = _is_interstate(business_id, supplier)
    recalculate(purchase)

    now = utcnow()
    purchase.number = next_number(business_id, "purchase")
    purchase.status = "posted"
    purchase.posted_at = now
    purchase.posted_by_id = actor.id

    bundle_count = 0
    from . import design_service
    for line in purchase.lines:
        # Same supplier + design code -> the same Design QR, reused across purchases (decision Q17).
        design = design_service.get_or_create(business_id, supplier.id, line.product, actor)
        for _ in range(line.bundle_count):
            bundle = Bundle(
                business_id=business_id, code=next_number(business_id, "bundle"),
                qr_token=secrets.token_urlsafe(24), product_id=line.product_id, supplier_id=supplier.id,
                purchase_id=purchase.id, purchase_line_id=line.id, design_qr_id=design.id,
                pieces_total=line.pieces_per_bundle, pieces_available=line.pieces_per_bundle,
                purchase_price_per_bundle=line.purchase_price_per_bundle,
                selling_price_per_bundle=line.selling_price_per_bundle, status="available", received_at=now)
            db.session.add(bundle)
            db.session.flush()
            db.session.add(BundleQrCode(business_id=business_id, bundle_id=bundle.id, token=bundle.qr_token,
                                        status="active", created_by_id=actor.id))
            db.session.add(StockMovement(
                business_id=business_id, bundle_id=bundle.id, product_id=line.product_id,
                movement_type="purchase", quantity=line.pieces_per_bundle, balance_after=line.pieces_per_bundle,
                reference_type="purchase", reference_id=purchase.id, note=f"Received on {purchase.number}",
                created_by_id=actor.id, created_at=now))
            bundle_count += 1

    if purchase.total > 0:
        db.session.add(SupplierLedgerEntry(
            business_id=business_id, supplier_id=supplier.id, entry_date=purchase.purchase_date,
            entry_type="purchase", reference_type="purchase", reference_id=purchase.id,
            reference_no=purchase.number, credit=purchase.total, debit=ZERO,
            narration=f"Purchase {purchase.number}" + (f" (bill {purchase.supplier_invoice_no})"
                                                       if purchase.supplier_invoice_no else ""),
            created_by_id=actor.id))
        db.session.flush()
        from . import supplier_account_service
        supplier_account_service.auto_apply(business_id, supplier.id, actor)  # use any advance paid to this supplier

    if purchase.agent_id and purchase.commission_amount > 0:
        from . import agent_service
        agent_service.lock_agent(business_id, purchase.agent_id)
        agent_service.post_commission(purchase, actor)

    audit.record("purchase.posted", entity_type="purchase", entity_id=purchase.id,
                 details={"number": purchase.number, "bundles": bundle_count, "total": str(purchase.total),
                          "agent_id": purchase.agent_id, "commission": str(purchase.commission_amount)})
    db.session.flush()
    return purchase
