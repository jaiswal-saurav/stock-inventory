"""Phase 3: QR scan, label printing and reprint log, QR replacement, atomic bundle split with lineage."""
import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import InternalError

from models import Bundle, BundleQrCode, QrPrintLog, StockMovement, db

from .conftest import login, make_business, make_user
from .test_purchases import _draft, _setup


def _received(client, bundles=5, pieces=10, price="3000", selling="4500"):
    """Spec example: 5 bundles x 10 pieces bought at 3,000 and priced at 4,500 per bundle."""
    supplier, product = _setup(client)
    draft = _draft(client, supplier, product, bundles=bundles, pieces=pieces, price=price, selling=selling)
    assert client.post(f"/api/v1/purchases/{draft['id']}/post").status_code == 200
    items = client.get(f"/api/v1/bundles?purchase_id={draft['id']}&sort=code&order=asc").get_json()["items"]
    return draft, product, items


def _detail(client, bundle_id):
    return client.get(f"/api/v1/bundles/{bundle_id}").get_json()["data"]


def _product_pieces(client, product_id):
    return client.get(f"/api/v1/products/{product_id}").get_json()["data"]["available_pieces"]


# --- QR identity and scanning -----------------------------------------------------------

def test_posting_gives_each_bundle_one_unique_active_qr(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    tokens = {_detail(owner_client, b["id"])["qr_token"] for b in items}
    assert len(tokens) == 5 and all(len(t) >= 32 for t in tokens)
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(BundleQrCode.id))
                                  .where(BundleQrCode.status == "active")).scalar_one() == 5


def test_scan_returns_bundle_with_availability_and_rate(gst_shop, owner_client):
    _, _, items = _received(owner_client)
    token = _detail(owner_client, items[0]["id"])["qr_token"]
    res = owner_client.get(f"/api/v1/scan/{token}")
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["code"] == items[0]["code"] and data["pieces_available"] == 10
    assert data["selling_price_per_bundle"] == "4500.00" and data["selling_rate_per_piece"] == "450.00"
    assert data["purchase_rate_per_piece"] == "300.00"
    # The QR payload is opaque: it doesn't contain the code, id or prices.
    assert items[0]["code"] not in token and "4500" not in token


def test_scan_unknown_and_other_business(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    token = _detail(owner_client, items[0]["id"])["qr_token"]
    assert owner_client.get("/api/v1/scan/not-a-real-token").status_code == 404
    with app.test_request_context():
        make_business(name="Shop B", email="owner@b.test")
    other = app.test_client()
    login(other, "owner@b.test")
    assert other.get(f"/api/v1/scan/{token}").status_code == 404
    assert other.get(f"/api/v1/bundles/{items[0]['id']}").status_code == 404


def test_billing_staff_can_scan_but_not_see_cost_or_print(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    token = _detail(owner_client, items[0]["id"])["qr_token"]
    billing = app.test_client()
    login(billing, "billing@a.test")
    data = billing.get(f"/api/v1/scan/{token}").get_json()["data"]
    assert data["selling_rate_per_piece"] == "450.00"
    assert "purchase_price_per_bundle" not in data and "purchase_rate_per_piece" not in data
    listed = billing.get("/api/v1/bundles").get_json()["items"][0]
    assert "purchase_price_per_bundle" not in listed
    assert billing.get(f"/api/v1/bundles/labels?ids={items[0]['id']}").status_code == 403
    assert billing.post(f"/api/v1/bundles/{items[0]['id']}/split", json={"pieces": 2}).status_code == 403


def test_replace_qr_revokes_old_label_and_keeps_bundle(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    bid = items[0]["id"]
    old = _detail(owner_client, bid)["qr_token"]
    assert owner_client.post(f"/api/v1/bundles/{bid}/qr", json={}).status_code == 400  # reason required
    res = owner_client.post(f"/api/v1/bundles/{bid}/qr", json={"reason": "Label torn"})
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["id"] == bid and data["code"] == items[0]["code"] and data["qr_token"] != old
    assert [c["status"] for c in data["qr_codes"]] == ["revoked", "active"]
    assert data["qr_codes"][0]["revoke_reason"] == "Label torn" and data["qr_codes"][0]["token"] is None

    gone = owner_client.get(f"/api/v1/scan/{old}")
    assert gone.status_code == 410
    assert gone.get_json()["error"]["code"] == "qr_revoked"
    assert gone.get_json()["error"]["details"]["bundle_code"] == items[0]["code"]
    assert owner_client.get(f"/api/v1/scan/{data['qr_token']}").get_json()["data"]["id"] == bid


# --- labels and print log ---------------------------------------------------------------

def test_reading_labels_is_not_a_print_and_reprint_is_logged(app, gst_shop, owner_client):
    draft, _, items = _received(owner_client)
    res = owner_client.get(f"/api/v1/bundles/labels?purchase_id={draft['id']}")
    assert res.status_code == 200
    body = res.get_json()["data"]
    assert body["layout"] == "thermal_50x25" and len(body["labels"]) == 5
    label = body["labels"][0]
    assert label["code"] == items[0]["code"] and label["pieces"] == 10 and label["token"]
    assert owner_client.get("/api/v1/bundles?printed=false").get_json()["total"] == 5

    ids = [b["id"] for b in items]
    first = owner_client.post("/api/v1/bundles/print-log", json={"bundle_ids": ids, "layout": "a4_24"})
    assert first.status_code == 201 and first.get_json()["data"] == {"printed": 5, "reprints": 0}
    again = owner_client.post("/api/v1/bundles/print-log", json={"bundle_ids": ids[:1], "layout": "thermal_50x25",
                                                                 "copies": 2})
    assert again.get_json()["data"] == {"printed": 1, "reprints": 1}

    detail = _detail(owner_client, ids[0])
    assert detail["print_count"] == 2
    assert [(p["is_reprint"], p["copies"]) for p in detail["print_log"]] == [(True, 2), (False, 1)]
    # Reprinting reuses the same QR identity: no new bundle and no new token.
    assert len(detail["qr_codes"]) == 1
    assert owner_client.get("/api/v1/bundles?printed=false").get_json()["total"] == 0
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(Bundle.id))).scalar_one() == 5


def test_print_log_validation(gst_shop, owner_client):
    _, _, items = _received(owner_client)
    assert owner_client.post("/api/v1/bundles/print-log", json={"bundle_ids": [items[0]["id"]],
                                                                "layout": "postcard"}).status_code == 400
    assert owner_client.post("/api/v1/bundles/print-log", json={"bundle_ids": [99999],
                                                                "layout": "a4_24"}).status_code == 404
    assert owner_client.get("/api/v1/bundles/labels").status_code == 400


def test_print_log_is_append_only(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    owner_client.post("/api/v1/bundles/print-log", json={"bundle_ids": [items[0]["id"]], "layout": "a4_24"})
    with app.app_context():
        with pytest.raises(InternalError):
            db.session.execute(text("UPDATE qr_print_logs SET copies = 3"))
        db.session.rollback()


def test_label_layout_setting(gst_shop, owner_client):
    settings = owner_client.get("/api/v1/business/settings").get_json()["data"]
    settings["label_layout"] = "thermal_75x50"
    res = owner_client.put("/api/v1/business/settings", json=settings)
    assert res.status_code == 200 and res.get_json()["data"]["label_layout"] == "thermal_75x50"
    settings["label_layout"] = "huge"
    assert owner_client.put("/api/v1/business/settings", json=settings).status_code == 400


# --- split ------------------------------------------------------------------------------

def test_split_moves_pieces_into_child_with_proportional_prices(app, gst_shop, owner_client):
    """Spec acceptance: split remaining pieces into a child bundle; verify parent-child history and new QR."""
    _, product, items = _received(owner_client)
    parent_id = items[0]["id"]
    parent_token = _detail(owner_client, parent_id)["qr_token"]

    res = owner_client.post(f"/api/v1/bundles/{parent_id}/split", json={"pieces": 4, "note": "Customer sample"})
    assert res.status_code == 201, res.get_json()
    parent, child = res.get_json()["data"]["parent"], res.get_json()["data"]["child"]
    assert parent["pieces_available"] == 6 and parent["pieces_total"] == 10 and parent["status"] == "available"
    assert child["pieces_available"] == child["pieces_total"] == 4 and child["status"] == "available"
    assert child["code"] == "B-00006" and child["parent_bundle_id"] == parent_id and child["parent_code"] == "B-00001"
    # Same per-piece rates: 3,000/10 x 4 and 4,500/10 x 4
    assert (child["purchase_price_per_bundle"], child["selling_price_per_bundle"]) == ("1200.00", "1800.00")
    assert (child["purchase_rate_per_piece"], child["selling_rate_per_piece"]) == ("300.00", "450.00")
    assert (parent["purchase_price_per_bundle"], parent["selling_price_per_bundle"]) == ("3000.00", "4500.00")

    # Total stock is unchanged; the child has its own new QR; the parent's QR still works.
    assert _product_pieces(owner_client, product["id"]) == 50
    child_detail = _detail(owner_client, child["id"])
    assert child_detail["qr_token"] not in (parent_token, None)
    assert owner_client.get(f"/api/v1/scan/{child_detail['qr_token']}").get_json()["data"]["id"] == child["id"]
    assert owner_client.get(f"/api/v1/scan/{parent_token}").get_json()["data"]["pieces_available"] == 6

    parent_detail = _detail(owner_client, parent_id)
    assert [c["code"] for c in parent_detail["children"]] == ["B-00006"]
    assert [(m["movement_type"], m["bucket"], m["quantity"], m["balance_after"]) for m in parent_detail["movements"]] == \
        [("purchase", "available", 10, 10), ("split_out", "available", -4, 6), ("split_out", "split_out", 4, 4)]
    assert [(m["movement_type"], m["quantity"]) for m in child_detail["movements"]] == [("split_in", 4)]
    assert "Customer sample" in child_detail["movements"][0]["note"]
    assert owner_client.get(f"/api/v1/bundles?parent_id={parent_id}").get_json()["total"] == 1


def test_split_all_pieces_closes_parent(gst_shop, owner_client):
    _, product, items = _received(owner_client)
    pid = items[0]["id"]
    res = owner_client.post(f"/api/v1/bundles/{pid}/split", json={"pieces": 10})
    assert res.status_code == 201
    assert res.get_json()["data"]["parent"]["status"] == "split"
    assert res.get_json()["data"]["parent"]["pieces_available"] == 0
    assert _product_pieces(owner_client, product["id"]) == 50

    again = owner_client.post(f"/api/v1/bundles/{pid}/split", json={"pieces": 1})
    assert again.status_code == 422 and again.get_json()["error"]["code"] == "bundle_not_splittable"
    # A closed bundle has nothing to label.
    labels = owner_client.get(f"/api/v1/bundles/labels?ids={pid}")
    assert labels.status_code == 422
    assert owner_client.get("/api/v1/bundles?open=false").get_json()["total"] == 1


def test_split_validation(gst_shop, owner_client):
    _, _, items = _received(owner_client)
    pid = items[0]["id"]
    for pieces in (0, -1, 11, "two"):
        assert owner_client.post(f"/api/v1/bundles/{pid}/split", json={"pieces": pieces}).status_code == 400
    assert owner_client.post("/api/v1/bundles/99999/split", json={"pieces": 1}).status_code == 404
    assert _detail(owner_client, pid)["pieces_available"] == 10


def test_split_rounding_keeps_rate(gst_shop, owner_client):
    _, _, items = _received(owner_client, bundles=1, pieces=3, price="1000", selling="1000")
    res = owner_client.post(f"/api/v1/bundles/{items[0]['id']}/split", json={"pieces": 1})
    child = res.get_json()["data"]["child"]
    # 1000 / 3 = 333.333.. -> 333.33 (half-up, to the paisa)
    assert child["purchase_price_per_bundle"] == "333.33" and child["selling_price_per_bundle"] == "333.33"


def test_split_is_idempotent(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    pid = items[0]["id"]
    headers = {"Idempotency-Key": "split-abc"}
    first = owner_client.post(f"/api/v1/bundles/{pid}/split", json={"pieces": 3}, headers=headers)
    second = owner_client.post(f"/api/v1/bundles/{pid}/split", json={"pieces": 3}, headers=headers)
    assert first.status_code == second.status_code == 201
    assert second.headers.get("Idempotent-Replay") == "true"
    assert second.get_json() == first.get_json()
    assert _detail(owner_client, pid)["pieces_available"] == 7
    mismatch = owner_client.post(f"/api/v1/bundles/{pid}/split", json={"pieces": 2}, headers=headers)
    assert mismatch.status_code == 409


def test_concurrent_splits_never_oversell_a_bundle(app, gst_shop, owner_client):
    _, product, items = _received(owner_client)
    pid = items[0]["id"]
    results, barrier = [], threading.Barrier(3)

    def worker():
        c = app.test_client()
        login(c, "owner@a.test")
        barrier.wait()
        results.append(c.post(f"/api/v1/bundles/{pid}/split", json={"pieces": 6}).status_code)

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 400, 400]
    assert _detail(owner_client, pid)["pieces_available"] == 4
    assert _product_pieces(owner_client, product["id"]) == 50
    with app.app_context():
        moved = db.session.execute(db.select(db.func.sum(StockMovement.quantity))
                                   .where(StockMovement.bundle_id == pid, StockMovement.bucket == "available")).scalar_one()
        assert moved == 4


def test_inventory_staff_can_split_and_print(app, gst_shop, owner_client):
    _, _, items = _received(owner_client)
    with app.test_request_context():
        from models import Business, User
        business = db.session.get(Business, gst_shop["business_id"])
        owner = db.session.get(User, gst_shop["owner_id"])
        make_user(business, owner, "stock@a.test", "inventory")
        db.session.commit()
    staff = app.test_client()
    login(staff, "stock@a.test")
    assert staff.post(f"/api/v1/bundles/{items[0]['id']}/split", json={"pieces": 2}).status_code == 201
    assert staff.post("/api/v1/bundles/print-log", json={"bundle_ids": [items[1]["id"]],
                                                         "layout": "a4_24"}).status_code == 201
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(QrPrintLog.id))).scalar_one() == 1
