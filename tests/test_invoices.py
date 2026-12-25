"""Phase 5: bills (tax invoices and estimates), price limits, stock reservation on confirm, dispatch,
cancel, editing a confirmed bill (same number), delivery tracking."""
import threading

import pytest

from .conftest import login
from .test_bundles import _detail, _received
from .test_inventory import _add_user, _client, _reconciles

MH_GSTIN = "27AAACM1234B1Z5"


@pytest.fixture
def billing(app, gst_shop, owner_client):
    """5 bundles x 10 pieces at 4,500 a bundle (cost 3,000, GST 5%), a Gujarat and a Maharashtra customer,
    and a billing-staff client."""
    _, product, items = _received(owner_client)
    local = owner_client.post("/api/v1/customers", json={"name": "Lakshmi Sarees", "phone": "9876543210",
                                                         "state_code": "24"}).get_json()["data"]
    other = owner_client.post("/api/v1/customers", json={"name": "Mumbai Fashions",
                                                         "gstin": MH_GSTIN}).get_json()["data"]
    staff = _client(app, "billing@a.test")
    return {"product": product, "bundles": [b["id"] for b in items], "local": local, "other": other, "staff": staff}


def _bill(client, customer, lines, expect=201, **extra):
    res = client.post("/api/v1/invoices", json={"customer_id": customer["id"] if customer else None,
                                                "lines": lines, **extra})
    assert res.status_code == expect, res.get_json()
    return res.get_json().get("data") or res.get_json()


def _confirm(client, invoice_id, expect=200, key=None):
    res = client.post(f"/api/v1/invoices/{invoice_id}/confirm", headers={"Idempotency-Key": key} if key else {})
    assert res.status_code == expect, res.get_json()
    return res.get_json().get("data") or res.get_json()


# --- amounts -----------------------------------------------------------------------------

def test_part_bundle_priced_in_proportion_with_gst_and_round_off(billing, owner_client):
    b1 = billing["bundles"][0]
    inv = _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 3}])
    line = inv["lines"][0]
    assert inv["order_status"] == "draft" and inv["number"] is None
    assert (line["list_amount"], line["rate_per_piece"], line["is_full_bundle"]) == ("1350.00", "450.00", False)
    assert (inv["subtotal"], inv["cgst_total"], inv["sgst_total"], inv["igst_total"]) == \
        ("1350.00", "33.75", "33.75", "0.00")
    assert (inv["round_off"], inv["total"]) == ("0.50", "1418.00")
    assert inv["amount_in_words"] == "Rupees One Thousand Four Hundred Eighteen Only"
    assert line["cost_amount"] == "900.00"  # owner sees cost
    # A draft does not touch stock.
    assert _detail(owner_client, b1)["pieces_reserved"] == 0


def test_bill_discount_is_spread_over_lines_and_interstate_uses_igst(billing, owner_client):
    b1, b2 = billing["bundles"][:2]
    inv = _bill(owner_client, billing["other"], [{"bundle_id": b1, "pieces": 10}, {"bundle_id": b2, "pieces": 3}],
                bill_discount="100")
    assert inv["is_interstate"] is True
    assert [l["bill_discount_share"] for l in inv["lines"]] == ["76.92", "23.08"]
    assert inv["lines"][0]["is_full_bundle"] is True
    assert (inv["gross_total"], inv["subtotal"], inv["igst_total"], inv["cgst_total"]) == \
        ("5850.00", "5750.00", "287.50", "0.00")
    assert (inv["total"], inv["round_off"]) == ("6038.00", "0.50")
    assert inv["hsn_summary"] == [{"hsn_code": "5007", "gst_rate": "5.00", "pieces": 13, "taxable_amount": "5750.00",
                                   "cgst_amount": "0.00", "sgst_amount": "0.00", "igst_amount": "287.50",
                                   "tax_amount": "287.50"}]


def test_estimate_has_no_gst_and_its_own_series(billing, owner_client):
    est = _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][0], "pieces": 2}],
                doc_type="estimate")
    assert (est["tax_total"], est["total"]) == ("0.00", "900.00")
    assert _confirm(owner_client, est["id"])["number"] == "EST-00001"
    inv = _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][1], "pieces": 2}])
    assert _confirm(owner_client, inv["id"])["number"] == "INV-00001"


# --- price limits --------------------------------------------------------------------------

def test_staff_discount_limit_and_override(billing, owner_client):
    staff, b1 = billing["staff"], billing["bundles"][0]
    ok = _bill(staff, billing["local"], [{"bundle_id": b1, "pieces": 10, "discount_percent": "5"}])
    assert ok["discount_percent"] == "5.00" and ok["override_by"] is None
    assert "cost_amount" not in ok["lines"][0]  # billing staff don't see cost

    over = _bill(staff, billing["local"], [{"bundle_id": b1, "pieces": 10, "discount_percent": "6"}], expect=403)
    assert over["error"]["code"] == "override_required"
    rate = _bill(staff, billing["local"], [{"bundle_id": b1, "pieces": 10, "rate_per_piece": "400"}], expect=403)
    assert rate["error"]["code"] == "override_required"
    big_bill_discount = _bill(staff, billing["local"], [{"bundle_id": b1, "pieces": 10}], bill_discount="500",
                              expect=403)
    assert big_bill_discount["error"]["code"] == "override_required"

    # The owner may, but must give a reason.
    no_reason = _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 10, "rate_per_piece": "400"}],
                      expect=400)
    assert "override_reason" in no_reason["error"]["details"]
    inv = _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 10, "rate_per_piece": "400"}],
                override_reason="Old customer, festival rate")
    assert inv["lines"][0]["rate_overridden"] is True and inv["subtotal"] == "4000.00"
    assert inv["override_by"] and inv["override_reason"] == "Old customer, festival rate"

    # Staff can still edit notes on the approved draft, and confirm it, but not change its prices.
    res = staff.patch(f"/api/v1/invoices/{inv['id']}", json={"notes": "Deliver Monday"})
    assert res.status_code == 200, res.get_json()
    res = staff.patch(f"/api/v1/invoices/{inv['id']}",
                      json={"lines": [{"bundle_id": b1, "pieces": 10, "rate_per_piece": "390"}]})
    assert res.status_code == 403
    assert _confirm(staff, inv["id"])["override_by"]


def test_owner_sets_staff_discount_limit(billing, owner_client):
    res = owner_client.put("/api/v1/business/settings", json={"name": "Shop A", "max_staff_discount_percent": "10"})
    assert res.status_code == 200 and res.get_json()["data"]["max_staff_discount_percent"] == "10.00"
    _bill(billing["staff"], billing["local"], [{"bundle_id": billing["bundles"][0], "pieces": 10,
                                                "discount_percent": "8"}])


# --- confirm / dispatch / cancel -------------------------------------------------------------

def test_confirm_reserves_dispatch_sells(billing, owner_client):
    b1 = billing["bundles"][0]
    inv = _bill(billing["staff"], billing["local"], [{"bundle_id": b1, "pieces": 3}])
    done = _confirm(billing["staff"], inv["id"], key="confirm-1")
    assert done["number"] == "INV-00001" and done["order_status"] == "confirmed"
    assert done["customer"]["name"] == "Lakshmi Sarees" and done["place_of_supply"] == "24"
    assert done["due_date"] == done["invoice_date"]
    # Repeating with the same key replays; without a key it's refused.
    assert _confirm(billing["staff"], inv["id"], key="confirm-1")["number"] == "INV-00001"
    assert _confirm(billing["staff"], inv["id"], expect=409)["error"]["code"] == "already_confirmed"
    b = _detail(owner_client, b1)
    assert (b["pieces_available"], b["pieces_reserved"]) == (7, 3)
    assert billing["staff"].patch(f"/api/v1/invoices/{inv['id']}", json={"notes": "x"}).status_code == 409

    # Billing staff can't dispatch by default.
    assert billing["staff"].post(f"/api/v1/invoices/{inv['id']}/dispatch",
                                 json={"delivery_method": "pickup"}).status_code == 403
    res = owner_client.post(f"/api/v1/invoices/{inv['id']}/dispatch", json={"delivery_method": "pickup"})
    assert res.status_code == 200, res.get_json()
    done = res.get_json()["data"]
    assert (done["delivery_status"], done["order_status"]) == ("delivered", "completed")
    b = _detail(owner_client, b1)
    assert (b["pieces_available"], b["pieces_reserved"], b["pieces_sold"]) == (7, 0, 3)
    assert owner_client.post(f"/api/v1/invoices/{inv['id']}/dispatch",
                             json={"delivery_method": "pickup"}).status_code == 409
    assert owner_client.post(f"/api/v1/invoices/{inv['id']}/cancel", json={"reason": "x"}).status_code == 409
    _reconciles(owner_client)


def test_confirm_needs_customer_and_stock(billing, owner_client):
    b1 = billing["bundles"][0]
    walk_in = _bill(owner_client, None, [{"bundle_id": b1, "pieces": 3}])
    assert _confirm(owner_client, walk_in["id"], expect=422)["error"]["code"] == "customer_required"
    assert _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 11}], expect=400)
    first = _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 8}])
    second = _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 8}])
    _confirm(owner_client, first["id"])
    assert _confirm(owner_client, second["id"], expect=400)["error"]["details"]["lines.0.pieces"] \
        .startswith("Only 2 pieces")


def test_cancel_releases_stock_and_keeps_number(billing, owner_client):
    b1 = billing["bundles"][0]
    inv = _confirm(owner_client, _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 4}])["id"])
    assert billing["staff"].post(f"/api/v1/invoices/{inv['id']}/cancel", json={"reason": "x"}).status_code == 403
    assert owner_client.post(f"/api/v1/invoices/{inv['id']}/cancel", json={}).status_code == 400
    res = owner_client.post(f"/api/v1/invoices/{inv['id']}/cancel", json={"reason": "Customer changed mind"})
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert (data["order_status"], data["number"], data["cancel_reason"]) == \
        ("cancelled", "INV-00001", "Customer changed mind")
    assert _detail(owner_client, b1)["pieces_available"] == 10
    nxt = _confirm(owner_client, _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 1}])["id"])
    assert nxt["number"] == "INV-00002"
    _reconciles(owner_client)


def test_drafts_can_be_deleted_not_cancelled(billing, owner_client):
    inv = _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][0], "pieces": 1}])
    assert owner_client.post(f"/api/v1/invoices/{inv['id']}/cancel", json={"reason": "x"}).status_code == 409
    assert owner_client.delete(f"/api/v1/invoices/{inv['id']}").status_code == 204
    assert owner_client.get(f"/api/v1/invoices/{inv['id']}").status_code == 404


# --- editing a confirmed bill (decision Q18: same number) ----------------------------------

def _save_edit(client, draft_id, reason="Wrong pieces", expect=200):
    res = client.post(f"/api/v1/invoices/{draft_id}/confirm", json={"edit_reason": reason} if reason else None)
    assert res.status_code == expect, res.get_json()
    return res.get_json().get("data") or res.get_json()


def test_manager_edits_before_dispatch_keeping_the_number(app, billing, owner_client):
    _add_user(owner_client, "manager@a.test", "Manager")
    manager = _client(app, "manager@a.test")
    b1, b2 = billing["bundles"][:2]
    original = _confirm(owner_client, _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 3}])["id"])
    assert billing["staff"].post(f"/api/v1/invoices/{original['id']}/edit").status_code == 403

    res = manager.post(f"/api/v1/invoices/{original['id']}/edit")
    assert res.status_code == 201, res.get_json()
    draft = res.get_json()["data"]
    assert draft["replaces_number"] == "INV-00001" and draft["order_status"] == "draft"
    assert draft["editing"]["number"] == "INV-00001" and draft["editing"]["dispatched"] is False
    assert manager.post(f"/api/v1/invoices/{original['id']}/edit").get_json()["error"]["code"] == "edit_open"
    assert manager.patch(f"/api/v1/invoices/{draft['id']}", json={"doc_type": "estimate"}).status_code == 400

    # The bill still holds its 3 pieces, which the edit may keep (3 + 7 available).
    res = manager.patch(f"/api/v1/invoices/{draft['id']}",
                        json={"lines": [{"bundle_id": b1, "pieces": 10}, {"bundle_id": b2, "pieces": 2}]})
    assert res.status_code == 200, res.get_json()
    assert _detail(owner_client, b1)["pieces_reserved"] == 3

    assert _save_edit(manager, draft["id"], reason=None, expect=400)["error"]["details"]["edit_reason"]
    saved = _save_edit(manager, draft["id"])
    assert saved["id"] == original["id"] and saved["number"] == "INV-00001" and saved["revision_no"] == 2
    assert saved["order_status"] == "confirmed" and len(saved["lines"]) == 2
    assert [r["revision_no"] for r in saved["revisions"]] == [1]
    assert owner_client.get(f"/api/v1/invoices/{draft['id']}").status_code == 404
    assert (_detail(owner_client, b1)["pieces_reserved"], _detail(owner_client, b2)["pieces_reserved"]) == (10, 2)
    v1 = owner_client.get(f"/api/v1/invoices/{original['id']}/revisions/1").get_json()["data"]
    assert v1["reason"] == "Wrong pieces" and v1["snapshot"]["total"] == original["total"]
    assert [line["pieces"] for line in v1["snapshot"]["lines"]] == [3]
    assert any(e["kind"] == "edit" for e in saved["events"])
    # The next number is still free: no new bill was issued.
    nxt = _confirm(owner_client, _bill(owner_client, billing["local"], [{"bundle_id": b2, "pieces": 1}])["id"])
    assert nxt["number"] == "INV-00002"
    _reconciles(owner_client)


def test_edit_after_dispatch_moves_sold_pieces(app, billing, owner_client):
    b1, b2 = billing["bundles"][:2]
    inv = _confirm(owner_client, _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 5},
                                                                          {"bundle_id": b2, "pieces": 4}])["id"])
    assert owner_client.post(f"/api/v1/invoices/{inv['id']}/dispatch",
                             json={"delivery_method": "transport", "transporter": "VRL"}).status_code == 200
    draft = owner_client.post(f"/api/v1/invoices/{inv['id']}/edit").get_json()["data"]
    assert draft["editing"]["dispatched"] is True
    res = owner_client.patch(f"/api/v1/invoices/{draft['id']}", json={"lines": [{"bundle_id": b1, "pieces": 7}]})
    assert res.status_code == 200, res.get_json()
    saved = _save_edit(owner_client, draft["id"], "Two more pieces went, one bundle was not sent")
    assert saved["delivery_status"] == "dispatched" and [l["pieces"] for l in saved["lines"]] == [7]
    one, two = _detail(owner_client, b1), _detail(owner_client, b2)
    assert (one["pieces_sold"], one["pieces_available"]) == (7, 3)
    assert (two["pieces_sold"], two["pieces_available"]) == (0, 10)
    _reconciles(owner_client)


def test_abandoned_edit_leaves_bill_intact(billing, owner_client):
    b1 = billing["bundles"][0]
    original = _confirm(owner_client, _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 3}])["id"])
    draft = owner_client.post(f"/api/v1/invoices/{original['id']}/edit").get_json()["data"]
    assert owner_client.delete(f"/api/v1/invoices/{draft['id']}").status_code == 204
    again = owner_client.get(f"/api/v1/invoices/{original['id']}").get_json()["data"]
    assert again["order_status"] == "confirmed" and again["revision_no"] == 1
    assert _detail(owner_client, b1)["pieces_reserved"] == 3


# --- orders and delivery ------------------------------------------------------------------------

def test_delivery_tracking(billing, owner_client):
    inv = _confirm(owner_client, _bill(owner_client, billing["other"],
                                       [{"bundle_id": billing["bundles"][0], "pieces": 10}])["id"])
    url = f"/api/v1/orders/{inv['id']}/delivery-events"
    assert owner_client.post(url, json={"status": "dispatched"}).get_json()["error"]["code"] == "use_dispatch"
    ready = owner_client.post(url, json={"status": "ready_for_dispatch", "note": "Packed in 1 box"})
    assert ready.status_code == 201 and ready.get_json()["data"]["order_status"] == "processing"
    res = owner_client.post(f"/api/v1/invoices/{inv['id']}/dispatch", json={
        "delivery_method": "transport", "transporter": "VRL Logistics", "tracking_no": "LR-5521",
        "vehicle_no": "gj05ab1234", "expected_delivery_date": "2026-12-29"})
    data = res.get_json()["data"]
    assert data["delivery_status"] == "dispatched" and data["delivery"]["vehicle_no"] == "GJ05AB1234"
    assert owner_client.post(url, json={"status": "on_the_way"}).status_code == 201
    done = owner_client.post(url, json={"status": "delivered", "note": "Received by Ramesh"}).get_json()["data"]
    assert (done["delivery_status"], done["order_status"]) == ("delivered", "completed")
    assert owner_client.post(url, json={"status": "on_the_way"}).get_json()["error"]["code"] == "invalid_transition"
    events = owner_client.get(url).get_json()["data"]
    assert [(e["kind"], e["to_status"]) for e in events] == [
        ("order", "confirmed"), ("delivery", "ready_for_dispatch"), ("order", "processing"),
        ("delivery", "dispatched"), ("delivery", "on_the_way"), ("delivery", "delivered"), ("order", "completed")]
    assert events[3]["details"]["transporter"] == "VRL Logistics" and events[3]["created_by"]

    orders = owner_client.get("/api/v1/orders?delivery_status=delivered").get_json()
    assert orders["total"] == 1 and orders["items"][0]["number"] == "INV-00001"
    _bill(owner_client, billing["other"], [{"bundle_id": billing["bundles"][1], "pieces": 1}])
    assert owner_client.get("/api/v1/orders").get_json()["total"] == 1  # drafts are not orders
    history = owner_client.get(f"/api/v1/invoices?customer_id={billing['other']['id']}").get_json()
    assert history["total"] == 2


def test_other_business_cannot_see_or_touch_bills(app, billing, owner_client, client):
    from services.business_service import create_business
    from models import db
    inv = _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][0], "pieces": 1}])
    with app.app_context():
        create_business(name="Shop B", owner_email="owner@b.test", owner_password="Secret#123",
                        owner_first_name="B", owner_last_name="B")
        db.session.commit()
    other = app.test_client()
    assert login(other, "owner@b.test").status_code == 200
    assert other.get(f"/api/v1/invoices/{inv['id']}").status_code == 404
    assert other.post(f"/api/v1/invoices/{inv['id']}/confirm").status_code == 404
    assert other.post("/api/v1/invoices", json={"lines": [{"bundle_id": billing["bundles"][0], "pieces": 1}]}) \
        .status_code == 400


# --- concurrency ---------------------------------------------------------------------------------

def test_concurrent_confirms_never_oversell(app, billing, owner_client):
    b1 = billing["bundles"][0]
    ids = [_bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 6}])["id"] for _ in range(3)]
    results, barrier = [], threading.Barrier(3)

    def worker(invoice_id):
        c = _client(app, "owner@a.test")
        barrier.wait()
        results.append(c.post(f"/api/v1/invoices/{invoice_id}/confirm").status_code)

    threads = [threading.Thread(target=worker, args=(i,)) for i in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200, 400, 400]
    assert _detail(owner_client, b1)["pieces_reserved"] == 6
    _reconciles(owner_client)


def test_dashboard_shows_todays_sales_and_orders_to_dispatch(billing, owner_client):
    inv = _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][0], "pieces": 3}])
    _confirm(owner_client, inv["id"])
    _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][1], "pieces": 1}])
    data = owner_client.get("/api/v1/dashboard/summary").get_json()["data"]
    assert data["sales"] == {"today_bills": 1, "today_total": "1418.00", "drafts": 1}
    assert data["orders"] == {"to_dispatch": 1, "in_transit": 0}
    me = billing["staff"].get("/api/v1/auth/me").get_json()["data"]
    assert me["business"]["max_staff_discount_percent"] == "5.00"


def test_approval_survives_edits_that_stay_within_it(billing, owner_client):
    staff, (b1, b2) = billing["staff"], billing["bundles"][:2]
    inv = _bill(owner_client, billing["local"], [{"bundle_id": b1, "pieces": 10, "rate_per_piece": "400",
                                                  "discount_percent": "8"}],
                override_reason="Festival rate")
    url = f"/api/v1/invoices/{inv['id']}"
    # Fewer pieces at the approved rate, plus another bundle at list price: still covered.
    res = staff.patch(url, json={"lines": [{"bundle_id": b1, "pieces": 6, "rate_per_piece": "400", "discount_percent": "8"},
                                           {"bundle_id": b2, "pieces": 2}]})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["override_by"]
    # A lower rate or a bigger discount than approved is not.
    for line in ({"rate_per_piece": "390", "discount_percent": "8"}, {"rate_per_piece": "400", "discount_percent": "9"}):
        res = staff.patch(url, json={"lines": [{"bundle_id": b1, "pieces": 6, **line}]})
        assert res.status_code == 403, line
    # Removing the override entirely clears the approval.
    res = staff.patch(url, json={"lines": [{"bundle_id": b1, "pieces": 6}]})
    assert res.status_code == 200 and res.get_json()["data"]["override_by"] is None
