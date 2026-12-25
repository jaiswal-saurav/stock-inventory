"""Phase 4: stock buckets, reservations, adjustments with approval, supplier returns, stock counts,
summary and reconciliation."""
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from models import Bundle, StockMovement, User, db
from services import inventory_service as inv
from utils.http import BusinessRuleError

from .conftest import PASSWORD, login
from .test_bundles import _detail, _received


def _client(app, email):
    c = app.test_client()
    assert login(c, email).status_code == 200
    return c


def _add_user(owner_client, email, role_name, permissions=None):
    roles = {r["name"]: r["id"] for r in owner_client.get("/api/v1/roles?page_size=50").get_json()["items"]}
    if role_name not in roles:
        res = owner_client.post("/api/v1/roles", json={"name": role_name, "permissions": permissions})
        assert res.status_code == 201, res.get_json()
        roles[role_name] = res.get_json()["data"]["id"]
    res = owner_client.post("/api/v1/users", json={"email": email, "first_name": role_name.split()[0],
                                                   "password": PASSWORD, "role_ids": [roles[role_name]]})
    assert res.status_code == 201, res.get_json()


@pytest.fixture
def stocked(app, gst_shop, owner_client):
    """5 bundles x 10 pieces (cost 3,000 / sell 4,500 per bundle, GST 5%), plus inventory staff and a
    non-owner approver."""
    draft, product, items = _received(owner_client)
    _add_user(owner_client, "stock@a.test", "Inventory Staff")
    _add_user(owner_client, "approver@a.test", "Stock approver",
              ["inventory.view", "inventory.adjust", "inventory.approve", "bundles.view"])
    return {"purchase": draft, "product": product, "bundles": items}


def _adjust(client, bundle_id, action, pieces, reason="Test", **extra):
    return client.post("/api/v1/inventory/adjustments",
                       json={"bundle_id": bundle_id, "action": action, "pieces": pieces, "reason": reason, **extra})


def _reconciles(client):
    data = client.get("/api/v1/inventory/reconcile").get_json()["data"]
    assert data["ok"], data["mismatches"]
    return data


# --- database guarantees ------------------------------------------------------------------

def test_database_refuses_negative_or_unbalanced_buckets(app, stocked):
    bid = stocked["bundles"][0]["id"]
    with app.app_context():
        for sql in (f"UPDATE bundles SET pieces_available = pieces_available + 1 WHERE id = {bid}",
                    f"UPDATE bundles SET pieces_available = -1, pieces_damaged = 11 WHERE id = {bid}"):
            with pytest.raises(IntegrityError):
                db.session.execute(text(sql))
                db.session.flush()
            db.session.rollback()


# --- reservations (service level; invoices use them in Phase 5) ---------------------------

def _actor(app, email="owner@a.test"):
    return db.session.execute(db.select(User).where(User.email == email)).scalar_one()


def test_reserve_then_dispatch_and_release(app, stocked, owner_client):
    """Spec acceptance: sell 3 pieces from a 10-piece bundle; 7 remain."""
    b1, b2 = stocked["bundles"][0]["id"], stocked["bundles"][1]["id"]
    with app.test_request_context():
        owner = _actor(app)
        r1 = inv.reserve(stocked_business(app), owner, b1, 3, "invoice", 101)
        r2 = inv.reserve(stocked_business(app), owner, b2, 4, "invoice", 102)
        db.session.commit()
        bundle = db.session.get(Bundle, b1)
        assert (bundle.pieces_available, bundle.pieces_reserved) == (7, 3)
        inv.consume(bundle.business_id, owner, r1.id)
        inv.release(bundle.business_id, owner, r2.id)
        db.session.commit()
        with pytest.raises(Exception):
            inv.consume(bundle.business_id, owner, r1.id)  # already consumed
        db.session.rollback()
        bundle = db.session.get(Bundle, b1)
        assert (bundle.pieces_available, bundle.pieces_reserved, bundle.pieces_sold, bundle.status) == \
            (7, 0, 3, "partially_sold")
        other = db.session.get(Bundle, b2)
        assert (other.pieces_available, other.pieces_reserved, other.status) == (10, 0, "available")
    assert _detail(owner_client, b1)["pieces_available"] == 7
    assert owner_client.get(f"/api/v1/products/{stocked['product']['id']}").get_json()["data"]["available_pieces"] == 47
    statuses = [r["status"] for r in owner_client.get("/api/v1/inventory/reservations").get_json()["items"]]
    assert sorted(statuses) == ["consumed", "released"]
    _reconciles(owner_client)


def stocked_business(app):
    return db.session.execute(db.select(User.business_id).where(User.email == "owner@a.test")).scalar_one()


def test_reserving_more_than_available_is_refused(app, stocked):
    bid = stocked["bundles"][0]["id"]
    with app.test_request_context():
        with pytest.raises(BusinessRuleError) as err:
            inv.reserve(stocked_business(app), _actor(app), bid, 11, "invoice", 1)
        assert err.value.code == "insufficient_stock"
        db.session.rollback()


def test_concurrent_reservations_never_oversell(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    results, barrier = [], threading.Barrier(3)

    def worker(n):
        with app.test_request_context():
            business_id, actor = stocked_business(app), _actor(app)
            barrier.wait()
            try:
                inv.reserve(business_id, actor, bid, 6, "invoice", n)
                db.session.commit()
                results.append("ok")
            except BusinessRuleError:
                db.session.rollback()
                results.append("refused")

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["ok", "refused", "refused"]
    assert _detail(owner_client, bid)["pieces_reserved"] == 6
    _reconciles(owner_client)


# --- adjustments and approval -------------------------------------------------------------

def test_staff_request_waits_for_approval(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    staff = _client(app, "stock@a.test")
    res = _adjust(staff, bid, "mark_damaged", 3, "Torn in transit")
    assert res.status_code == 201, res.get_json()
    adj = res.get_json()["data"]
    assert adj["status"] == "pending" and adj["number"] == "ADJ-00001" and adj["from_bucket"] == "available"
    assert _detail(owner_client, bid)["pieces_available"] == 10  # nothing moves before approval
    assert staff.post(f"/api/v1/inventory/adjustments/{adj['id']}/approve", json={}).status_code == 403

    res = owner_client.post(f"/api/v1/inventory/adjustments/{adj['id']}/approve", json={"note": "Seen the pieces"})
    assert res.status_code == 200 and res.get_json()["data"]["status"] == "approved"
    detail = _detail(owner_client, bid)
    assert (detail["pieces_available"], detail["pieces_damaged"], detail["status"]) == (7, 3, "available")
    moves = [(m["bucket"], m["quantity"]) for m in detail["movements"] if m["movement_type"] == "adjust_mark_damaged"]
    assert moves == [("available", -3), ("damaged", 3)]
    again = owner_client.post(f"/api/v1/inventory/adjustments/{adj['id']}/approve", json={})
    assert again.status_code == 409
    _reconciles(owner_client)


def test_approver_cannot_approve_own_request(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    approver = _client(app, "approver@a.test")
    adj = _adjust(approver, bid, "write_off", 1, "Lost").get_json()["data"]
    assert adj["status"] == "pending"
    res = approver.post(f"/api/v1/inventory/adjustments/{adj['id']}/approve", json={})
    assert res.status_code == 403 and res.get_json()["error"]["code"] == "own_request"
    # Another approver (here a staff request) is fine.
    staff = _client(app, "stock@a.test")
    other = _adjust(staff, bid, "quarantine", 2, "Check colour").get_json()["data"]
    assert approver.post(f"/api/v1/inventory/adjustments/{other['id']}/approve", json={}).status_code == 200


def test_owner_adjustment_applies_at_once(stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    adj = _adjust(owner_client, bid, "quarantine", 2, "Colour check").get_json()["data"]
    assert adj["status"] == "approved" and adj["decided_by"]
    detail = _detail(owner_client, bid)
    assert (detail["pieces_available"], detail["pieces_quarantined"]) == (8, 2)
    _adjust(owner_client, bid, "release", 1, "Colour fine")
    _adjust(owner_client, bid, "mark_damaged", 1, "Stain", from_bucket="quarantined")
    detail = _detail(owner_client, bid)
    assert (detail["pieces_available"], detail["pieces_quarantined"], detail["pieces_damaged"]) == (9, 0, 1)


def test_reject_and_cancel(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    staff = _client(app, "stock@a.test")
    a = _adjust(staff, bid, "write_off", 2).get_json()["data"]
    b = _adjust(staff, bid, "write_off", 1).get_json()["data"]
    assert owner_client.post(f"/api/v1/inventory/adjustments/{a['id']}/reject", json={}).status_code == 400
    rej = owner_client.post(f"/api/v1/inventory/adjustments/{a['id']}/reject", json={"note": "Found them"})
    assert rej.get_json()["data"]["status"] == "rejected"
    assert staff.post(f"/api/v1/inventory/adjustments/{b['id']}/cancel", json={}).get_json()["data"]["status"] == "cancelled"
    assert _detail(owner_client, bid)["pieces_available"] == 10


def test_adjustment_validation(stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    assert _adjust(owner_client, bid, "teleport", 1).status_code == 400
    assert _adjust(owner_client, bid, "write_off", 11).status_code == 400
    assert _adjust(owner_client, bid, "release", 1, from_bucket="available").status_code == 400
    assert _adjust(owner_client, bid, "write_off", 1, reason="  ").status_code == 400


def test_approval_rechecks_stock(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    staff = _client(app, "stock@a.test")
    pending = _adjust(staff, bid, "write_off", 8, "Missing").get_json()["data"]
    _adjust(owner_client, bid, "mark_damaged", 5, "Water damage")  # applied: 5 available left
    res = owner_client.post(f"/api/v1/inventory/adjustments/{pending['id']}/approve", json={})
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "insufficient_stock"
    assert owner_client.get(f"/api/v1/inventory/adjustments/{pending['id']}").get_json()["data"]["status"] == "pending"
    assert _detail(owner_client, bid)["pieces_available"] == 5


def test_found_pieces_and_closing_statuses(stocked, owner_client):
    b1, b2, b3 = (b["id"] for b in stocked["bundles"][:3])
    _adjust(owner_client, b1, "found", 2, "Extra pieces in packet")
    d = _detail(owner_client, b1)
    assert (d["pieces_available"], d["pieces_found"], d["pieces_total"]) == (12, 2, 10)
    _adjust(owner_client, b2, "write_off", 10, "Stolen")
    assert _detail(owner_client, b2)["status"] == "written_off"
    _adjust(owner_client, b3, "mark_damaged", 10, "Flood")
    assert _detail(owner_client, b3)["status"] == "damaged"
    _adjust(owner_client, b3, "return_to_supplier", 10, "Defective lot", from_bucket="damaged")
    assert _detail(owner_client, b3)["status"] == "returned"
    _reconciles(owner_client)


# --- supplier returns ---------------------------------------------------------------------

def test_return_to_supplier_debits_supplier_ledger(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    supplier_id = stocked["bundles"][0]["supplier_id"]
    before = owner_client.get(f"/api/v1/suppliers/{supplier_id}/summary").get_json()["data"]
    staff = _client(app, "stock@a.test")
    adj = _adjust(staff, bid, "return_to_supplier", 2, "Weaving defect").get_json()["data"]
    assert adj["status"] == "pending" and adj["debit_amount_preview"] == "630.00"  # 2 x 300 + 5% GST
    approved = owner_client.post(f"/api/v1/inventory/adjustments/{adj['id']}/approve", json={}).get_json()["data"]
    assert approved["debit_amount"] == "630.00"

    after = owner_client.get(f"/api/v1/suppliers/{supplier_id}/summary").get_json()["data"]
    assert after["returned"] == "630.00"
    from decimal import Decimal
    assert Decimal(before["balance"]) - Decimal(after["balance"]) == Decimal("630.00")
    ledger = owner_client.get(f"/api/v1/suppliers/{supplier_id}/ledger?entry_type=supplier_return").get_json()["items"]
    assert len(ledger) == 1 and ledger[0]["debit"] == "630.00" and ledger[0]["reference_no"] == adj["number"]
    d = _detail(owner_client, bid)
    assert (d["pieces_available"], d["pieces_supplier_returned"]) == (8, 2)
    assert d["purchase_gst_rate"] == "5.00"
    assert [(a["number"], a["status"]) for a in d["adjustments"]] == [(adj["number"], "approved")]
    billing = _client(app, "billing@a.test")
    seen = billing.get(f"/api/v1/bundles/{bid}").get_json()["data"]
    assert "purchase_gst_rate" not in seen and "debit_amount" not in seen["adjustments"][0]


# --- stock counts -------------------------------------------------------------------------

def test_stock_count_raises_adjustments_for_differences(app, stocked, owner_client):
    b = stocked["bundles"]
    staff = _client(app, "stock@a.test")
    count = staff.post("/api/v1/inventory/counts", json={"product_id": stocked["product"]["id"]}).get_json()["data"]
    assert count["number"] == "SC-00001" and len(count["not_counted"]) == 5
    assert staff.post("/api/v1/inventory/counts", json={}).status_code == 409  # one open count at a time

    token = _detail(owner_client, b[0]["id"])["qr_token"]
    res = staff.post(f"/api/v1/inventory/counts/{count['id']}/lines", json={"token": token, "counted_pieces": 8})
    assert res.status_code == 200, res.get_json()
    staff.post(f"/api/v1/inventory/counts/{count['id']}/lines", json={"bundle_id": b[1]["id"], "counted_pieces": 11})
    data = staff.post(f"/api/v1/inventory/counts/{count['id']}/lines",
                      json={"bundle_id": b[2]["id"], "counted_pieces": 10}).get_json()["data"]
    assert data["counted_bundles"] == 3 and data["differences"] == 2 and len(data["not_counted"]) == 2
    assert {(line["bundle_code"], line["difference"]) for line in data["lines"]} == \
        {(b[0]["code"], -2), (b[1]["code"], 1), (b[2]["code"], 0)}

    finished = staff.post(f"/api/v1/inventory/counts/{count['id']}/finish", json={}).get_json()["data"]
    assert finished["status"] == "finished"
    adjs = {(a["action"], a["pieces"], a["status"]) for a in finished["adjustments"]}
    assert adjs == {("write_off", 2, "pending"), ("found", 1, "pending")}
    assert staff.post(f"/api/v1/inventory/counts/{count['id']}/lines",
                      json={"bundle_id": b[3]["id"], "counted_pieces": 1}).status_code == 409
    for a in finished["adjustments"]:
        assert owner_client.post(f"/api/v1/inventory/adjustments/{a['id']}/approve", json={}).status_code == 200
    assert _detail(owner_client, b[0]["id"])["pieces_available"] == 8
    assert _detail(owner_client, b[1]["id"])["pieces_available"] == 11
    _reconciles(owner_client)


def test_count_scope_and_cancel(app, stocked, owner_client):
    other = owner_client.post("/api/v1/products", json={"name": "Other", "gst_rate": "5"}).get_json()["data"]
    count = owner_client.post("/api/v1/inventory/counts", json={"product_id": other["id"]}).get_json()["data"]
    res = owner_client.post(f"/api/v1/inventory/counts/{count['id']}/lines",
                            json={"bundle_id": stocked["bundles"][0]["id"], "counted_pieces": 1})
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "out_of_scope"
    assert owner_client.post(f"/api/v1/inventory/counts/{count['id']}/cancel", json={}).get_json()["data"]["status"] \
        == "cancelled"
    assert owner_client.post("/api/v1/inventory/counts", json={}).status_code == 201


def test_owner_finishing_count_applies_adjustments(stocked, owner_client):
    count = owner_client.post("/api/v1/inventory/counts", json={}).get_json()["data"]
    owner_client.post(f"/api/v1/inventory/counts/{count['id']}/lines",
                      json={"bundle_id": stocked["bundles"][0]["id"], "counted_pieces": 9})
    done = owner_client.post(f"/api/v1/inventory/counts/{count['id']}/finish", json={}).get_json()["data"]
    assert [a["status"] for a in done["adjustments"]] == ["approved"]
    assert _detail(owner_client, stocked["bundles"][0]["id"])["pieces_written_off"] == 1


# --- summary, ledger, access ------------------------------------------------------------------

def test_summary_totals_and_movements(app, stocked, owner_client):
    bid = stocked["bundles"][0]["id"]
    _adjust(owner_client, bid, "mark_damaged", 2, "Stain")
    owner_client.post(f"/api/v1/bundles/{stocked['bundles'][1]['id']}/split", json={"pieces": 4})
    rows = owner_client.get("/api/v1/inventory/summary").get_json()["items"]
    row = next(r for r in rows if r["product_id"] == stocked["product"]["id"])
    assert (row["available"], row["damaged"], row["on_hand"], row["bundles"]) == (48, 2, 50, 6)
    assert row["value_at_cost"] == "14400.00"  # 48 pieces x 300
    totals = owner_client.get("/api/v1/inventory/totals").get_json()["data"]
    assert totals["buckets"]["available"] == 48 and totals["buckets"]["split_out"] == 4
    assert owner_client.get("/api/v1/inventory/summary?stock=set_aside").get_json()["total"] == 1
    moves = owner_client.get(f"/api/v1/inventory/movements?bundle_id={bid}").get_json()
    assert moves["total"] == 3 and moves["items"][0]["user"]
    assert owner_client.get("/api/v1/inventory/movements?bucket=nope").status_code == 400
    _reconciles(owner_client)


def test_inventory_access(app, stocked):
    billing = _client(app, "billing@a.test")
    assert billing.get("/api/v1/inventory/summary").status_code == 403
    assert billing.post("/api/v1/inventory/adjustments", json={}).status_code == 403
    staff = _client(app, "stock@a.test")
    assert "value_at_cost" in staff.get("/api/v1/inventory/totals").get_json()["data"]  # staff can see purchases
    dash = staff.get("/api/v1/dashboard/summary").get_json()["data"]
    assert dash["inventory"] == {"reserved": 0, "set_aside": 0, "pending_adjustments": 0}


def test_ledger_rows_are_append_only(app, stocked):
    with app.app_context():
        with pytest.raises(Exception):
            db.session.execute(text("UPDATE stock_movements SET bucket = 'sold'"))
        db.session.rollback()
        assert db.session.execute(db.select(db.func.count(StockMovement.id))).scalar_one() == 5
