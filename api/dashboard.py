"""Dashboard KPIs. Each block is included only if the user may see that module."""
from decimal import Decimal

from flask import g
from sqlalchemy import func

from models import OPEN_BUNDLE_STATUSES, Bundle, Invoice, Product, Purchase, SupplierLedgerEntry, User, db
from services import catalog_service
from utils.auth import has_permission, require_permission
from utils.http import ok

from . import api_v1


@api_v1.get("/dashboard/summary")
@require_permission("dashboard.view")
def dashboard_summary():
    bid = g.business_id
    data = {}
    scalar = lambda stmt: db.session.execute(stmt).scalar_one()  # noqa: E731
    if has_permission("products.view") or has_permission("bundles.view"):
        data["stock"] = {
            "products": scalar(db.select(func.count(Product.id)).where(Product.business_id == bid, Product.is_active.is_(True))),
            "bundles": scalar(db.select(func.count(Bundle.id)).where(Bundle.business_id == bid, Bundle.pieces_available > 0)),
            "pieces": int(scalar(db.select(func.coalesce(func.sum(Bundle.pieces_available), 0)).where(Bundle.business_id == bid))),
            # Open bundles whose QR label was never printed
            "unlabelled": scalar(db.select(func.count(Bundle.id)).where(
                Bundle.business_id == bid, Bundle.status.in_(OPEN_BUNDLE_STATUSES), Bundle.print_count == 0)),
            # Active products at or below their reorder level
            "low_stock": scalar(db.select(func.count(Product.id)).where(
                Product.business_id == bid, Product.is_active.is_(True),
                catalog_service.low_stock_clause(Product.available_pieces))),
        }
    if has_permission("inventory.view"):
        from services import inventory_service
        buckets = inventory_service.bucket_totals(bid)
        data["inventory"] = {"reserved": buckets["reserved"], "set_aside": buckets["damaged"] + buckets["quarantined"],
                             "pending_adjustments": inventory_service.pending_adjustments(bid)}
    if has_permission("purchases.view"):
        data["purchases"] = {
            "drafts": scalar(db.select(func.count(Purchase.id)).where(Purchase.business_id == bid, Purchase.status == "draft")),
            "posted": scalar(db.select(func.count(Purchase.id)).where(Purchase.business_id == bid, Purchase.status == "posted")),
        }
    if has_permission("supplier_ledger.view"):
        payable = scalar(db.select(func.coalesce(func.sum(SupplierLedgerEntry.credit - SupplierLedgerEntry.debit), 0))
                         .where(SupplierLedgerEntry.business_id == bid))
        data["payable"] = Decimal(payable).quantize(Decimal("0.01"))
    if has_permission("invoices.view"):
        from services.clock import business_today
        today = business_today(bid)
        billed = db.select(func.count(Invoice.id), func.coalesce(func.sum(Invoice.total), 0)).where(
            Invoice.business_id == bid, Invoice.invoice_date == today,
            Invoice.order_status.in_(("confirmed", "processing", "completed")))
        count, total = db.session.execute(billed).one()
        data["sales"] = {
            "today_bills": count, "today_total": Decimal(total).quantize(Decimal("0.01")),
            "drafts": scalar(db.select(func.count(Invoice.id)).where(Invoice.business_id == bid,
                                                                     Invoice.order_status == "draft")),
        }
    if has_permission("orders.view"):
        open_orders = (Invoice.business_id == bid, Invoice.order_status.in_(("confirmed", "processing")))
        data["orders"] = {
            "to_dispatch": scalar(db.select(func.count(Invoice.id)).where(
                *open_orders, Invoice.delivery_status.in_(("in_shop", "ready_for_dispatch")))),
            "in_transit": scalar(db.select(func.count(Invoice.id)).where(
                *open_orders, Invoice.delivery_status.in_(("dispatched", "on_the_way", "reached_destination")))),
        }
    if has_permission("ledger.view"):
        from services import customer_account_service
        sq = customer_account_service.receivables_select(bid)
        receivable, overdue, owing = db.session.execute(db.select(
            func.coalesce(func.sum(sq.c.balance).filter(sq.c.balance > 0), 0),
            func.coalesce(func.sum(sq.c.overdue), 0), func.count(sq.c.id).filter(sq.c.overdue > 0))).one()
        data["receivables"] = {"total": Decimal(receivable).quantize(Decimal("0.01")),
                               "overdue": Decimal(overdue).quantize(Decimal("0.01")), "overdue_customers": owing}
    if has_permission("payments.view"):
        from models import CustomerPayment, PaymentMethod
        from services.clock import business_today
        rows = db.session.execute(
            db.select(PaymentMethod.kind == "cash", func.coalesce(func.sum(CustomerPayment.amount), 0))
            .join(PaymentMethod, PaymentMethod.id == CustomerPayment.payment_method_id)
            .where(CustomerPayment.business_id == bid, CustomerPayment.status == "posted",
                   CustomerPayment.payment_date == business_today(bid))
            .group_by(PaymentMethod.kind == "cash")).all()
        by = {bool(k): Decimal(v).quantize(Decimal("0.01")) for k, v in rows}
        cash, other = by.get(True, Decimal("0.00")), by.get(False, Decimal("0.00"))
        data["collections"] = {"today": cash + other, "cash": cash, "online": other}
    if has_permission("cashbook.view"):
        from services import cash_service
        data["cash"] = {"in_hand": cash_service.cash_in_hand(bid),
                        "unclosed_day": (lambda d: d.isoformat() if d else None)(cash_service.last_unclosed_day(bid))}
    if has_permission("returns.view"):
        from models import GoodsReturn, GoodsReturnLine
        pending = db.select(GoodsReturnLine.id).where(GoodsReturnLine.goods_return_id == GoodsReturn.id,
                                                      GoodsReturnLine.condition == "pending").exists()
        drafts = (GoodsReturn.business_id == bid, GoodsReturn.status == "draft")
        data["returns"] = {
            "to_inspect": scalar(db.select(func.count(GoodsReturn.id)).where(*drafts, pending)),
            "to_approve": scalar(db.select(func.count(GoodsReturn.id)).where(*drafts, ~pending)),
        }
    if has_permission("users.view"):
        data["users"] = {"active": scalar(db.select(func.count(User.id)).where(User.business_id == bid, User.is_active.is_(True)))}
    return ok(data)
