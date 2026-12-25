"""Purchases: drafts, GST, posting into bundles + stock movements + supplier ledger."""
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import InternalError

from models import Bundle, StockMovement, SupplierLedgerEntry, db

from .conftest import login, make_user

GJ_GSTIN = "24AAACB1234C1Z5"
MH_GSTIN = "27AAACM5678D1Z2"


def _setup(client, gstin=GJ_GSTIN, gst_rate="5"):
    supplier = client.post("/api/v1/suppliers", json={"name": "Surat Silk Mills", "gstin": gstin}).get_json()["data"]
    product = client.post("/api/v1/products", json={
        "name": "Banarasi Red", "gst_rate": gst_rate, "hsn_code": "5007"}).get_json()["data"]
    return supplier, product


def _draft(client, supplier, product, bundles=5, pieces=10, price="1000", selling="1400", **extra):
    body = {"supplier_id": supplier["id"], "purchase_date": "2026-12-20", "supplier_invoice_no": "SSM/889",
            "lines": [{"product_id": product["id"], "bundle_count": bundles, "pieces_per_bundle": pieces,
                       "purchase_price_per_bundle": price, "selling_price_per_bundle": selling}], **extra}
    res = client.post("/api/v1/purchases", json=body)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]


def test_draft_intra_state_gst(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    p = _draft(owner_client, supplier, product)
    assert p["status"] == "draft" and p["number"] is None
    assert p["is_interstate"] is False
    assert (p["subtotal"], p["cgst_total"], p["sgst_total"], p["igst_total"], p["total"]) == \
        ("5000.00", "125.00", "125.00", "0.00", "5250.00")
    assert p["bundle_count"] == 5 and p["total_pieces"] == 50
    assert p["lines"][0]["hsn_code"] == "5007" and p["lines"][0]["gst_rate"] == "5.00"


def test_draft_inter_state_gst_and_round_off(gst_shop, owner_client):
    supplier, product = _setup(owner_client, gstin=MH_GSTIN)
    p = _draft(owner_client, supplier, product, bundles=3, price="999.99", round_off="-0.49")
    # 3 x 999.99 = 2999.97; IGST 5% = 149.9985 -> 150.00; total 3149.97 - 0.49
    assert p["is_interstate"] is True
    assert (p["subtotal"], p["igst_total"], p["cgst_total"], p["total"]) == ("2999.97", "150.00", "0.00", "3149.48")


def test_draft_validation(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    res = owner_client.post("/api/v1/purchases", json={"supplier_id": supplier["id"], "lines": [
        {"product_id": product["id"], "bundle_count": 0, "pieces_per_bundle": 10,
         "purchase_price_per_bundle": "abc", "selling_price_per_bundle": "1"},
        {"product_id": 99999, "bundle_count": 1, "pieces_per_bundle": 1,
         "purchase_price_per_bundle": "1", "selling_price_per_bundle": "1"}]})
    assert res.status_code == 400
    details = res.get_json()["error"]["details"]
    assert "lines.0.bundle_count" in details and "lines.0.purchase_price_per_bundle" in details
    assert owner_client.post("/api/v1/purchases", json={"supplier_id": 4242}).status_code == 400


def test_duplicate_supplier_bill_is_rejected(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _draft(owner_client, supplier, product)
    res = owner_client.post("/api/v1/purchases", json={"supplier_id": supplier["id"], "supplier_invoice_no": "ssm/889"})
    assert res.status_code == 409


def test_posting_creates_bundles_stock_and_ledger(app, gst_shop, owner_client):
    """Spec Phase 2 exit: posting 5 x 10-piece bundles creates 5 bundles and 50 available pieces."""
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    res = owner_client.post(f"/api/v1/purchases/{draft['id']}/post")
    assert res.status_code == 200, res.get_json()
    posted = res.get_json()["data"]
    assert posted["status"] == "posted" and posted["number"] == "PUR-00001" and posted["posted_by"]

    bundles = owner_client.get(f"/api/v1/bundles?purchase_id={draft['id']}&sort=code&order=asc").get_json()
    assert bundles["total"] == 5
    assert [b["code"] for b in bundles["items"]] == [f"B-0000{i}" for i in range(1, 6)]
    assert all(b["pieces_available"] == 10 and b["status"] == "available" for b in bundles["items"])

    prod = owner_client.get(f"/api/v1/products/{product['id']}").get_json()["data"]
    assert prod["available_pieces"] == 50 and prod["available_bundles"] == 5

    detail = owner_client.get(f"/api/v1/bundles/{bundles['items'][0]['id']}").get_json()["data"]
    assert [(m["movement_type"], m["quantity"], m["balance_after"]) for m in detail["movements"]] == [("purchase", 10, 10)]

    with app.app_context():
        assert db.session.execute(db.select(db.func.sum(StockMovement.quantity))).scalar_one() == 50
        tokens = db.session.execute(db.select(Bundle.qr_token)).scalars().all()
        assert len(set(tokens)) == 5 and all(len(t) >= 32 for t in tokens)
        ledger = db.session.execute(db.select(SupplierLedgerEntry)).scalars().all()
        assert [(e.entry_type, str(e.credit), e.reference_no) for e in ledger] == [("purchase", "5250.00", "PUR-00001")]

    sup = owner_client.get(f"/api/v1/suppliers/{supplier['id']}").get_json()["data"]
    assert sup["balance"] == "5250.00"


def test_posted_purchase_is_locked(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    owner_client.post(f"/api/v1/purchases/{draft['id']}/post")
    again = owner_client.post(f"/api/v1/purchases/{draft['id']}/post")
    assert again.status_code == 409 and again.get_json()["error"]["code"] == "already_posted"
    assert owner_client.patch(f"/api/v1/purchases/{draft['id']}", json={"notes": "x"}).status_code == 409
    assert owner_client.delete(f"/api/v1/purchases/{draft['id']}").status_code == 409
    assert owner_client.get("/api/v1/bundles").get_json()["total"] == 5


def test_idempotent_post_replays_the_first_response(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    headers = {"Idempotency-Key": "post-abc-1"}
    first = owner_client.post(f"/api/v1/purchases/{draft['id']}/post", headers=headers)
    second = owner_client.post(f"/api/v1/purchases/{draft['id']}/post", headers=headers)
    assert first.status_code == second.status_code == 200
    assert second.headers.get("Idempotent-Replay") == "true"
    assert first.get_json() == second.get_json()
    assert owner_client.get("/api/v1/bundles").get_json()["total"] == 5


def test_concurrent_posting_creates_stock_once(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    results, barrier = [], threading.Barrier(3)

    def worker():
        c = app.test_client()
        login(c, "owner@a.test")
        barrier.wait()
        results.append(c.post(f"/api/v1/purchases/{draft['id']}/post").status_code)

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200, 409, 409]
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(Bundle.id))).scalar_one() == 5
        assert db.session.execute(db.select(db.func.count(SupplierLedgerEntry.id))).scalar_one() == 1


def test_posting_requires_gst_states(app, shop, owner_client):
    # Business state not set yet
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    res = owner_client.post(f"/api/v1/purchases/{draft['id']}/post")
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "business_state_missing"

    from .conftest import set_business_state
    set_business_state(app, shop["business_id"], "24")
    nostate = owner_client.post("/api/v1/suppliers", json={"name": "No GST Weaver"}).get_json()["data"]
    d2 = _draft(owner_client, nostate, product, supplier_invoice_no="W-1")
    res = owner_client.post(f"/api/v1/purchases/{d2['id']}/post")
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "supplier_state_missing"
    assert owner_client.get("/api/v1/bundles").get_json()["total"] == 0, "failed posts leave no stock"


def test_zero_rated_purchase_posts_without_states(shop, owner_client):
    supplier = owner_client.post("/api/v1/suppliers", json={"name": "Weaver"}).get_json()["data"]
    product = owner_client.post("/api/v1/products", json={"name": "Handloom", "gst_rate": "0"}).get_json()["data"]
    draft = _draft(owner_client, supplier, product, bundles=2, pieces=8)
    res = owner_client.post(f"/api/v1/purchases/{draft['id']}/post")
    assert res.status_code == 200 and res.get_json()["data"]["total"] == "2000.00"


def test_draft_edit_replaces_lines_and_delete(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    res = owner_client.patch(f"/api/v1/purchases/{draft['id']}", json={"lines": [
        {"product_id": product["id"], "bundle_count": 2, "pieces_per_bundle": 12,
         "purchase_price_per_bundle": "2000", "selling_price_per_bundle": "2600", "gst_rate": "12"}]})
    assert res.status_code == 200
    p = res.get_json()["data"]
    assert len(p["lines"]) == 1 and p["subtotal"] == "4000.00" and p["tax_total"] == "480.00"
    assert owner_client.delete(f"/api/v1/purchases/{draft['id']}").status_code == 204
    assert owner_client.get(f"/api/v1/purchases/{draft['id']}").status_code == 404


def test_purchase_list_filters(gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    other = owner_client.post("/api/v1/suppliers", json={"name": "Kolkata Tant", "state_code": "19"}).get_json()["data"]
    a = _draft(owner_client, supplier, product, supplier_invoice_no="A1", purchase_date="2026-12-01")
    _draft(owner_client, other, product, supplier_invoice_no="B1", purchase_date="2026-12-15")
    owner_client.post(f"/api/v1/purchases/{a['id']}/post")
    assert owner_client.get("/api/v1/purchases?status=posted").get_json()["total"] == 1
    assert owner_client.get(f"/api/v1/purchases?supplier_id={other['id']}").get_json()["total"] == 1
    assert owner_client.get("/api/v1/purchases?date_from=2026-12-10").get_json()["total"] == 1
    assert owner_client.get("/api/v1/purchases?q=kolkata").get_json()["total"] == 1
    assert owner_client.get("/api/v1/purchases?q=PUR-00001").get_json()["total"] == 1
    assert owner_client.get("/api/v1/purchases?date_from=bad").status_code == 400


def test_purchase_permissions(app, gst_shop, owner_client, client):
    from models import Business, User
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product)
    with app.test_request_context():
        business = db.session.get(Business, gst_shop["business_id"])
        owner = db.session.get(User, gst_shop["owner_id"])
        make_user(business, owner, "inv@a.test", "inventory")
    login(client, "inv@a.test")
    assert client.post("/api/v1/purchases", json={"supplier_id": supplier["id"]}).status_code == 403
    assert client.post(f"/api/v1/purchases/{draft['id']}/post").status_code == 200, "inventory staff receive stock"
    client.post("/api/v1/auth/logout")
    login(client, "billing@a.test")
    assert client.get("/api/v1/purchases").status_code == 403


def test_stock_movements_and_ledger_are_append_only(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    draft = _draft(owner_client, supplier, product, bundles=1)
    owner_client.post(f"/api/v1/purchases/{draft['id']}/post")
    with app.app_context():
        for sql in ("UPDATE stock_movements SET quantity = 99", "DELETE FROM stock_movements",
                    "UPDATE supplier_ledger_entries SET credit = 1", "DELETE FROM supplier_ledger_entries"):
            with pytest.raises(InternalError, match="append-only"):
                db.session.execute(text(sql))
            db.session.rollback()
