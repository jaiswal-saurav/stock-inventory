"""Design QR: one QR per supplier ("company") + design code (decision Q17, 25 Dec 2026).

* A purchase posts bundles; each bundle is linked to the design QR of its supplier and its
  product's design code (the design no., or the SKU when there is none). The first bundle of a
  new supplier + design creates the QR; later purchases reuse it.
* Design codes match without regard to case or spaces ("AJ 101" and "aj101" are the same design;
  "AJ-101" is a different one).
* Billing scans the design QR, picks the colour (product) when the design has stock in more than
  one, and takes pieces from the oldest open bundle first (FIFO by received date). Each bundle keeps
  its own purchase price, selling price and stock history.
* Bundles keep their own code and QR for stock work (split, adjust, count).
"""
import re
import secrets

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from models import OPEN_BUNDLE_STATUSES, Bundle, DesignQr, Product, QrPrintLog, Supplier, db, utcnow
from utils.http import NotFound, ValidationError

from . import audit
from .catalog_service import _iso

MAX_LABELS = 200


def design_key(code):
    return re.sub(r"\s+", "", code or "").upper()[:50]


def design_code_for(product):
    return ((product.design_no or "").strip() or product.sku)[:50]


def get_or_create(business_id, supplier_id, product, actor=None):
    """The design QR for this supplier + the product's design code; created on first use.
    INSERT ... ON CONFLICT DO NOTHING, so two purchases posting at once get the same row."""
    code = design_code_for(product)
    key = design_key(code)
    db.session.execute(insert(DesignQr).values(
        business_id=business_id, supplier_id=supplier_id, design_code=code, design_key=key,
        token=secrets.token_urlsafe(24), print_count=0, created_by_id=actor.id if actor else None,
        created_at=utcnow(), updated_at=utcnow(),
    ).on_conflict_do_nothing(constraint="uq_design_qrs_supplier_design"))
    return db.session.execute(DesignQr.for_business(business_id).where(
        DesignQr.supplier_id == supplier_id, DesignQr.design_key == key)).unique().scalar_one()


def get_design(business_id, design_id):
    design = db.session.execute(
        DesignQr.for_business(business_id).where(DesignQr.id == design_id)).unique().scalar_one_or_none()
    if design is None:
        raise NotFound("Design not found.")
    return design


def by_token(business_id, token):
    return db.session.execute(
        DesignQr.for_business(business_id).where(DesignQr.token == token)).unique().scalar_one_or_none()


# --- listing and detail ----------------------------------------------------------------

def list_select(business_id):
    """Designs with their stock: colours, open bundles and available pieces."""
    stock = (db.select(Bundle.design_qr_id.label("design_qr_id"),
                       func.count(func.distinct(Bundle.product_id)).label("colours"),
                       func.count(Bundle.id).filter(Bundle.pieces_available > 0).label("open_bundles"),
                       func.coalesce(func.sum(Bundle.pieces_available), 0).label("available_pieces"),
                       func.max(Bundle.received_at).label("last_received"))
             .where(Bundle.business_id == business_id, Bundle.design_qr_id.is_not(None))
             .group_by(Bundle.design_qr_id).subquery())
    return (db.select(DesignQr, stock.c.colours, stock.c.open_bundles, stock.c.available_pieces,
                      stock.c.last_received)
            .join(Supplier, Supplier.id == DesignQr.supplier_id)
            .outerjoin(stock, stock.c.design_qr_id == DesignQr.id)
            .where(DesignQr.business_id == business_id))


def serialize_design(design, stock=None):
    data = {"id": design.id, "design_code": design.design_code, "token": design.token,
            "supplier": {"id": design.supplier.id, "code": design.supplier.code, "name": design.supplier.name},
            "supplier_id": design.supplier_id, "print_count": design.print_count,
            "last_printed_at": _iso(design.last_printed_at), "created_at": _iso(design.created_at)}
    if stock is not None:
        data["colours"] = int(stock.get("colours") or 0)
        data["open_bundles"] = int(stock.get("open_bundles") or 0)
        data["available_pieces"] = int(stock.get("available_pieces") or 0)
        data["last_received"] = _iso(stock.get("last_received"))
    return data


def open_bundles(business_id, design_id, product_id=None, lock=False):
    """Open bundles of the design with pieces available, oldest first (the order billing takes them)."""
    stmt = (Bundle.for_business(business_id)
            .where(Bundle.design_qr_id == design_id, Bundle.status.in_(OPEN_BUNDLE_STATUSES),
                   Bundle.pieces_available > 0)
            .order_by(Bundle.received_at, Bundle.id))
    if product_id is not None:
        stmt = stmt.where(Bundle.product_id == product_id)
    if lock:
        stmt = stmt.execution_options(populate_existing=True).with_for_update(of=Bundle)
    return db.session.execute(stmt).unique().scalars().all()


def design_detail(business_id, design, with_cost=False):
    """For the scan / billing picker: the design and, per colour, its open bundles oldest first."""
    from .bundle_service import per_piece
    data = serialize_design(design)
    colours = {}
    for b in open_bundles(business_id, design.id):
        p = b.product
        c = colours.setdefault(p.id, {
            "product": {"id": p.id, "sku": p.sku, "name": p.name, "design_no": p.design_no, "color": p.color,
                        "fabric": p.fabric, "gst_rate": p.gst_rate, "is_active": p.is_active,
                        "reorder_level": p.reorder_level},
            "available_pieces": 0, "bundles": []})
        c["available_pieces"] += b.pieces_available
        row = {"id": b.id, "code": b.code, "pieces_available": b.pieces_available, "pieces_total": b.pieces_total,
               "selling_price_per_bundle": b.selling_price_per_bundle,
               "selling_rate_per_piece": per_piece(b.selling_price_per_bundle, b.pieces_total),
               "received_at": _iso(b.received_at)}
        if with_cost:
            row["purchase_price_per_bundle"] = b.purchase_price_per_bundle
        c["bundles"].append(row)
    data["colours"] = sorted(colours.values(), key=lambda c: (c["product"]["color"] or "", c["product"]["name"]))
    data["available_pieces"] = sum(c["available_pieces"] for c in data["colours"])
    return data


def pick(business_id, design_id, product_id, pieces, taken=None):
    """Plan which bundles give `pieces` of one colour, oldest first. taken: {bundle_id: pieces already
    on the bill}. Returns [(bundle, pieces)]; raises when there are not enough."""
    taken = taken or {}
    plan, left = [], pieces
    for b in open_bundles(business_id, design_id, product_id):
        free = b.pieces_available - taken.get(b.id, 0)
        if free <= 0:
            continue
        use = min(free, left)
        plan.append((b, use))
        left -= use
        if left == 0:
            break
    if left:
        have = pieces - left
        raise ValidationError(f"Only {have} pieces of this design and colour are available.",
                              {"pieces": f"Only {have} available"})
    return plan


# --- labels ----------------------------------------------------------------------------

def _printable(business_id, design_ids):
    if not design_ids:
        raise ValidationError("Choose at least one design.", {"design_ids": "Choose at least one design"})
    if len(design_ids) > MAX_LABELS:
        raise ValidationError(f"Print at most {MAX_LABELS} labels at a time.", {"design_ids": "Too many"})
    designs = db.session.execute(DesignQr.for_business(business_id).where(DesignQr.id.in_(design_ids))
                                 .order_by(DesignQr.id)).unique().scalars().all()
    if len(designs) != len(set(design_ids)):
        raise NotFound("Some designs were not found.")
    return designs


def serialize_label(design):
    colours = db.session.execute(
        db.select(func.distinct(Product.color)).join(Bundle, Bundle.product_id == Product.id)
        .where(Bundle.design_qr_id == design.id, Product.color.is_not(None))).scalars().all()
    name = db.session.execute(
        db.select(Product.name).join(Bundle, Bundle.product_id == Product.id)
        .where(Bundle.design_qr_id == design.id).order_by(Bundle.id).limit(1)).scalar()
    return {"design_qr_id": design.id, "token": design.token, "design_code": design.design_code,
            "supplier_name": design.supplier.name, "product_name": name, "colors": sorted(c for c in colours if c),
            "print_count": design.print_count}


def labels(business_id, design_ids):
    return [serialize_label(d) for d in _printable(business_id, design_ids)]


def record_print(business_id, actor, design_ids, layout, copies=1):
    """Log design labels printed on their own (not tied to a bundle). Does not commit."""
    designs = _printable(business_id, design_ids)
    now = utcnow()
    reprints = 0
    for d in designs:
        is_reprint = d.print_count > 0
        reprints += is_reprint
        db.session.add(QrPrintLog(business_id=business_id, design_qr_id=d.id, qr_kind="design", layout=layout,
                                  copies=copies, is_reprint=is_reprint, printed_by_id=actor.id, printed_at=now))
        d.print_count += 1
        d.last_printed_at = now
    audit.record("design.labels_printed", entity_type="design_qr", entity_id=designs[0].id if len(designs) == 1 else None,
                 details={"designs": len(designs), "layout": layout, "copies": copies,
                          "codes": [d.design_code for d in designs[:50]]})
    db.session.flush()
    return {"printed": len(designs), "reprints": reprints}
