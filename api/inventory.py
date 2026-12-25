"""Inventory: stock summary, movement ledger, reconciliation, reservations, adjustments, stock counts."""
from flask import g, jsonify, request
from sqlalchemy import func
from sqlalchemy.orm import lazyload

from models import (
    ADJUSTMENT_ACTIONS, ADJUSTMENT_STATUSES, RESERVATION_STATUSES, STOCK_BUCKETS, Bundle, Product, StockAdjustment,
    StockCount, StockMovement, StockReservation, User, db,
)
from services import catalog_service, inventory_service as svc
from utils.auth import has_permission, require_permission
from utils.http import ValidationError, ok
from utils.idempotency import atomic_idempotent
from utils.listing import paginate
from utils.validation import Validator, json_body

from . import api_v1, date_filter, int_filter


def _choice_filter(column, name, options):
    def apply(stmt, raw):
        if raw not in options:
            raise ValidationError(f"Unknown {name}", {name: "invalid"})
        return stmt.where(column == raw)
    return apply


# --- summary ---------------------------------------------------------------------------

@api_v1.get("/inventory/totals")
@require_permission("inventory.view")
def inventory_totals():
    data = {"buckets": svc.bucket_totals(g.business_id), "pending_adjustments": svc.pending_adjustments(g.business_id)}
    if has_permission("purchases.view"):
        data["value_at_cost"] = svc.stock_value(g.business_id)
    return ok(data)


@api_v1.get("/inventory/summary")
@require_permission("inventory.view")
def inventory_summary():
    """Stock by product: GET /inventory/summary?q&category_id&stock=in_stock|out_of_stock|set_aside&sort&order"""
    sums = {name: func.coalesce(func.sum(getattr(Bundle, f"pieces_{name}")), 0).label(name)
            for name in ("available", "reserved", "damaged", "quarantined", "sold", "supplier_returned", "written_off")}
    open_bundles = func.count(Bundle.id).filter(Bundle.pieces_available + Bundle.pieces_reserved > 0).label("bundles")
    value = func.coalesce(func.sum(func.round(Bundle.purchase_price_per_bundle
                                              * (Bundle.pieces_available + Bundle.pieces_reserved)
                                              / Bundle.pieces_total, 2)), 0).label("value_at_cost")
    stmt = (db.select(Product, *sums.values(), open_bundles, value)
            .join(Bundle, Bundle.product_id == Product.id)
            .where(Product.business_id == g.business_id, Bundle.business_id == g.business_id)
            .group_by(Product.id)
            .options(lazyload(Product.category)))  # no eager join: it would break GROUP BY
    with_cost = has_permission("purchases.view")

    def stock_filter(stmt, raw):
        if raw == "in_stock":
            return stmt.having(func.sum(Bundle.pieces_available) > 0)
        if raw == "out_of_stock":
            return stmt.having(func.sum(Bundle.pieces_available) == 0)
        if raw == "set_aside":
            return stmt.having(func.sum(Bundle.pieces_damaged + Bundle.pieces_quarantined) > 0)
        if raw == "low":
            return stmt.having(catalog_service.low_stock_clause(func.sum(Bundle.pieces_available)))
        raise ValidationError("Unknown stock filter", {"stock": "invalid"})

    def serialize(row):
        product = row[0]
        data = {"product_id": product.id, "name": product.name, "sku": product.sku, "design_no": product.design_no,
                "color": product.color, "bundles": row.bundles, "reorder_level": product.reorder_level,
                **{name: int(getattr(row, name)) for name in sums}}
        data["on_hand"] = data["available"] + data["reserved"] + data["damaged"] + data["quarantined"]
        data["low_stock"] = catalog_service.is_low(product.reorder_level, data["available"])
        if with_cost:
            data["value_at_cost"] = row.value_at_cost
        return data

    sortable = {"name": Product.name, "sku": Product.sku, "available": sums["available"],
                "reserved": sums["reserved"], "damaged": sums["damaged"], "quarantined": sums["quarantined"],
                "sold": sums["sold"], "bundles": open_bundles}
    if with_cost:
        sortable["value_at_cost"] = value
    return jsonify(paginate(
        stmt, sortable=sortable, default_sort="name",
        searchable=(Product.name, Product.sku, Product.design_no, Product.color),
        filters={"category_id": int_filter(Product.category_id, "category_id"), "stock": stock_filter},
        serialize=serialize, tiebreak=Product.id, rows=True,
    ))


@api_v1.get("/inventory/reconcile")
@require_permission("inventory.view")
def inventory_reconcile():
    return ok(svc.reconcile(g.business_id))


# --- movement ledger -------------------------------------------------------------------

@api_v1.get("/inventory/movements")
@require_permission("inventory.view")
def list_movements():
    """GET /inventory/movements?q&bundle_id&product_id&movement_type&bucket&date_from&date_to"""
    def serialize(row):
        m, code, product_name, user_name = row
        return {"id": m.id, "created_at": m.created_at.isoformat(), "bundle_id": m.bundle_id, "bundle_code": code,
                "product_id": m.product_id, "product_name": product_name, "movement_type": m.movement_type,
                "bucket": m.bucket, "quantity": m.quantity, "balance_after": m.balance_after,
                "reference_type": m.reference_type, "reference_id": m.reference_id, "note": m.note,
                "user": user_name}

    user_name = func.concat_ws(" ", User.first_name, User.last_name)
    stmt = (db.select(StockMovement, Bundle.code, Product.name, user_name)
            .join(Bundle, Bundle.id == StockMovement.bundle_id)
            .join(Product, Product.id == StockMovement.product_id)
            .outerjoin(User, User.id == StockMovement.created_by_id)
            .where(StockMovement.business_id == g.business_id))
    return jsonify(paginate(
        stmt, sortable={"created_at": StockMovement.created_at, "quantity": StockMovement.quantity,
                        "bundle": Bundle.code, "product": Product.name},
        default_sort="-created_at", searchable=(Bundle.code, Product.name, Product.sku, StockMovement.note),
        filters={
            "bundle_id": int_filter(StockMovement.bundle_id, "bundle_id"),
            "product_id": int_filter(StockMovement.product_id, "product_id"),
            "bucket": _choice_filter(StockMovement.bucket, "bucket", STOCK_BUCKETS),
            "movement_type": lambda stmt, raw: stmt.where(StockMovement.movement_type == raw[:30]),
            "date_from": lambda stmt, raw: date_filter(func.date(StockMovement.created_at), "date_from", ">=")(stmt, raw),
            "date_to": lambda stmt, raw: date_filter(func.date(StockMovement.created_at), "date_to", "<=")(stmt, raw),
        },
        serialize=serialize, tiebreak=StockMovement.id, rows=True,
    ))


# --- reservations (read-only until invoices arrive in Phase 5) ----------------------------

@api_v1.get("/inventory/reservations")
@require_permission("inventory.view")
def list_reservations():
    return jsonify(paginate(
        db.select(StockReservation).join(Bundle, Bundle.id == StockReservation.bundle_id)
        .where(StockReservation.business_id == g.business_id),
        sortable={"created_at": StockReservation.created_at, "pieces": StockReservation.pieces},
        default_sort="-created_at", searchable=(Bundle.code,),
        filters={"status": _choice_filter(StockReservation.status, "status", RESERVATION_STATUSES),
                 "bundle_id": int_filter(StockReservation.bundle_id, "bundle_id")},
        serialize=svc.serialize_reservation,
    ))


# --- adjustments -----------------------------------------------------------------------

def _adj(a):
    return svc.serialize_adjustment(a, with_value=has_permission("purchases.view"))


@api_v1.get("/inventory/adjustments")
@require_permission("inventory.view")
def list_adjustments():
    """GET /inventory/adjustments?q&status&action&bundle_id&product_id&stock_count_id&mine=true"""
    def mine(stmt, raw):
        return stmt.where(StockAdjustment.requested_by_id == g.user.id) if raw == "true" else stmt

    return jsonify(paginate(
        db.select(StockAdjustment).join(Bundle, Bundle.id == StockAdjustment.bundle_id)
        .join(Product, Product.id == StockAdjustment.product_id)
        .where(StockAdjustment.business_id == g.business_id),
        sortable={"created_at": StockAdjustment.created_at, "number": StockAdjustment.id,
                  "pieces": StockAdjustment.pieces, "status": StockAdjustment.status},
        default_sort="-created_at",
        searchable=(StockAdjustment.number, Bundle.code, Product.name, StockAdjustment.reason),
        filters={
            "status": _choice_filter(StockAdjustment.status, "status", ADJUSTMENT_STATUSES),
            "action": _choice_filter(StockAdjustment.action, "action", tuple(ADJUSTMENT_ACTIONS)),
            "bundle_id": int_filter(StockAdjustment.bundle_id, "bundle_id"),
            "product_id": int_filter(StockAdjustment.product_id, "product_id"),
            "stock_count_id": int_filter(StockAdjustment.stock_count_id, "stock_count_id"),
            "mine": mine,
        },
        serialize=_adj,
    ))


@api_v1.get("/inventory/adjustments/<int:adjustment_id>")
@require_permission("inventory.view")
def get_adjustment(adjustment_id):
    return ok(_adj(svc.get_adjustment(g.business_id, adjustment_id)))


@api_v1.post("/inventory/adjustments")
@require_permission("inventory.adjust")
@atomic_idempotent
def create_adjustment():
    data = (Validator(json_body())
            .ref("bundle_id", required=True)
            .choice("action", tuple(ADJUSTMENT_ACTIONS), required=True)
            .choice("from_bucket", ("available", "damaged", "quarantined"))
            .integer("pieces", required=True, minimum=1, maximum=100000)
            .string("reason", required=True, max_length=255)
            .validate())
    adj = svc.request_adjustment(g.business_id, g.user, data["bundle_id"], data["action"], data["pieces"],
                                 data["reason"], from_bucket=data.get("from_bucket"))
    return ok(_adj(adj), 201)


@api_v1.post("/inventory/adjustments/<int:adjustment_id>/approve")
@require_permission("inventory.approve")
@atomic_idempotent
def approve_adjustment(adjustment_id):
    data = Validator(json_body()).string("note", max_length=255).validate()
    return ok(_adj(svc.approve_adjustment(g.business_id, g.user, adjustment_id, data.get("note"))))


@api_v1.post("/inventory/adjustments/<int:adjustment_id>/reject")
@require_permission("inventory.approve")
@atomic_idempotent
def reject_adjustment(adjustment_id):
    data = Validator(json_body()).string("note", required=True, max_length=255).validate()
    return ok(_adj(svc.reject_adjustment(g.business_id, g.user, adjustment_id, data["note"])))


@api_v1.post("/inventory/adjustments/<int:adjustment_id>/cancel")
@require_permission("inventory.adjust", "inventory.approve")
@atomic_idempotent
def cancel_adjustment(adjustment_id):
    adj = svc.cancel_adjustment(g.business_id, g.user, adjustment_id, has_permission("inventory.approve"))
    return ok(_adj(adj))


# --- stock counts ----------------------------------------------------------------------

@api_v1.get("/inventory/counts")
@require_permission("inventory.view")
def list_counts():
    return jsonify(paginate(
        db.select(StockCount).where(StockCount.business_id == g.business_id),
        sortable={"created_at": StockCount.created_at, "number": StockCount.id, "status": StockCount.status},
        default_sort="-created_at", searchable=(StockCount.number, StockCount.note),
        filters={"status": _choice_filter(StockCount.status, "status", ("open", "finished", "cancelled"))},
        serialize=svc.serialize_count,
    ))


@api_v1.post("/inventory/counts")
@require_permission("inventory.adjust")
@atomic_idempotent
def start_count():
    data = (Validator(json_body()).ref("category_id").ref("product_id").string("note", max_length=255).validate())
    if data.get("category_id") and data.get("product_id"):
        raise ValidationError("Choose a category or a product, not both.", {"product_id": "Choose one"})
    from models import ProductCategory
    if data.get("category_id") and not db.session.execute(db.select(ProductCategory.id).where(
            ProductCategory.business_id == g.business_id, ProductCategory.id == data["category_id"])).first():
        raise ValidationError("Category not found.", {"category_id": "invalid"})
    if data.get("product_id") and not db.session.execute(db.select(Product.id).where(
            Product.business_id == g.business_id, Product.id == data["product_id"])).first():
        raise ValidationError("Product not found.", {"product_id": "invalid"})
    count = svc.start_count(g.business_id, g.user, data.get("category_id"), data.get("product_id"), data.get("note"))
    return ok(svc.serialize_count(count, detail=True), 201)


@api_v1.get("/inventory/counts/<int:count_id>")
@require_permission("inventory.view")
def get_count(count_id):
    return ok(svc.serialize_count(svc.get_count(g.business_id, count_id), detail=True))


@api_v1.post("/inventory/counts/<int:count_id>/lines")
@require_permission("inventory.adjust")
def record_count_line(count_id):
    """{token | bundle_id, counted_pieces}: record or correct one bundle's count."""
    body = json_body()
    data = (Validator(body).ref("bundle_id").string("token", max_length=64)
            .integer("counted_pieces", required=True, minimum=0, maximum=100000).validate())
    if not data.get("bundle_id") and not data.get("token"):
        raise ValidationError("Scan a bundle or choose one.", {"token": "Required"})
    svc.record_count(g.business_id, g.user, count_id, data["counted_pieces"],
                     bundle_id=data.get("bundle_id"), token=data.get("token"))
    db.session.commit()
    return ok(svc.serialize_count(svc.get_count(g.business_id, count_id), detail=True))


@api_v1.delete("/inventory/counts/<int:count_id>/lines/<int:line_id>")
@require_permission("inventory.adjust")
def delete_count_line(count_id, line_id):
    svc.remove_count_line(g.business_id, count_id, line_id)
    db.session.commit()
    return ok(svc.serialize_count(svc.get_count(g.business_id, count_id), detail=True))


@api_v1.post("/inventory/counts/<int:count_id>/finish")
@require_permission("inventory.adjust")
@atomic_idempotent
def finish_count(count_id):
    count = svc.finish_count(g.business_id, g.user, count_id)
    return ok(svc.serialize_count(count, detail=True))


@api_v1.post("/inventory/counts/<int:count_id>/cancel")
@require_permission("inventory.adjust")
@atomic_idempotent
def cancel_count(count_id):
    return ok(svc.serialize_count(svc.cancel_count(g.business_id, g.user, count_id), detail=True))
