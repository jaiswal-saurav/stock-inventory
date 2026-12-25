"""Phase 6c (client clarifications, 25 Dec 2026): Design QR per supplier + design code with FIFO billing
(Q17), agents and commission (Q19), editing a confirmed bill with the same number (Q18), bill print size."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import InternalError

from models import db

from .test_bundles import _detail
from .test_inventory import _add_user, _client, _reconciles
from .test_invoices import _bill, _confirm, billing  # noqa: F401  (fixture)
from .test_phase6 import _dispatched, _invoice, _methods, _pay, _sale, _summary

GJ_GSTIN = "24AAACB1234C1Z5"


def _product(client, name, design, color):
    res = client.post("/api/v1/products", json={"name": name, "design_no": design, "color": color,
                                                "gst_rate": "5", "hsn_code": "5007"})
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]


def _purchase(client, supplier, lines, date="2026-12-20", **extra):
    body = {"supplier_id": supplier["id"], "purchase_date": date,
            "lines": [{"product_id": p["id"], "bundle_count": n, "pieces_per_bundle": 10,
                       "purchase_price_per_bundle": price, "selling_price_per_bundle": selling}
                      for p, n, price, selling in lines], **extra}
    res = client.post("/api/v1/purchases", json=body)
    assert res.status_code == 201, res.get_json()
    draft = res.get_json()["data"]
    res = client.post(f"/api/v1/purchases/{draft['id']}/post")
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _bundles(client, purchase_id):
    return client.get(f"/api/v1/bundles?purchase_id={purchase_id}&sort=code&order=asc").get_json()["items"]


@pytest.fixture
def designs(gst_shop, owner_client):
    surat = owner_client.post("/api/v1/suppliers", json={"name": "Surat Silk Mills", "gstin": GJ_GSTIN}).get_json()["data"]
    other = owner_client.post("/api/v1/suppliers", json={"name": "Kanchi Weavers", "state_code": "24"}).get_json()["data"]
    red = _product(owner_client, "Banarasi Red", "BN 101", "Red")
    blue = _product(owner_client, "Banarasi Blue", "bn101", "Blue")       # same design, other colour
    first = _purchase(owner_client, surat, [(red, 2, "3000", "4500"), (blue, 1, "3000", "4500")], date="2026-12-18")
    second = _purchase(owner_client, surat, [(red, 1, "3300", "5000")], date="2026-12-20")
    third = _purchase(owner_client, other, [(red, 1, "2800", "4400")])
    return {"surat": surat, "other": other, "red": red, "blue": blue, "first": first, "second": second,
            "third": third}


# --- Design QR (Q17) ---------------------------------------------------------------------

def test_one_design_qr_per_supplier_and_design_code(designs, owner_client):
    surat_bundles = _bundles(owner_client, designs["first"]["id"]) + _bundles(owner_client, designs["second"]["id"])
    assert len({b["design_qr_id"] for b in surat_bundles}) == 1          # reused across purchases and colours
    other_bundle = _bundles(owner_client, designs["third"]["id"])[0]
    assert other_bundle["design_qr_id"] != surat_bundles[0]["design_qr_id"]   # other supplier, own QR

    items = owner_client.get("/api/v1/designs?sort=design_code").get_json()["items"]
    assert len(items) == 2
    mine = next(d for d in items if d["supplier"]["id"] == designs["surat"]["id"])
    assert (mine["colours"], mine["open_bundles"], mine["available_pieces"]) == (2, 4, 40)
    assert owner_client.get(f"/api/v1/designs?supplier_id={designs['other']['id']}").get_json()["total"] == 1
    assert owner_client.get("/api/v1/designs?q=kanchi").get_json()["total"] == 1

    # Scanning the design QR shows its colours and bundles, oldest first.
    scan = owner_client.get(f"/api/v1/scan/{mine['token']}").get_json()["data"]
    assert scan["kind"] == "design" and len(scan["colours"]) == 2
    red = next(c for c in scan["colours"] if c["product"]["id"] == designs["red"]["id"])
    assert [b["selling_rate_per_piece"] for b in red["bundles"]] == ["450.00", "450.00", "500.00"]
    bundle_scan = owner_client.get(f"/api/v1/scan/{_detail(owner_client, surat_bundles[0]['id'])['qr_token']}").get_json()["data"]
    assert bundle_scan["kind"] == "bundle"


def test_pick_takes_oldest_bundles_first_and_splits_across_them(designs, billing_staff, owner_client):
    design_id = _bundles(owner_client, designs["first"]["id"])[0]["design_qr_id"]
    url = f"/api/v1/designs/{design_id}/pick"
    res = billing_staff.post(url, json={"product_id": designs["red"]["id"], "pieces": 25})
    assert res.status_code == 200, res.get_json()
    plan = res.get_json()["data"]["bundles"]
    assert [b["pieces"] for b in plan] == [10, 10, 5]
    assert [b["selling_price_per_bundle"] for b in plan] == ["4500.00", "4500.00", "5000.00"]
    assert "purchase_price_per_bundle" not in plan[0]                    # billing staff don't see cost
    # Pieces already on the bill are skipped.
    again = billing_staff.post(url, json={"product_id": designs["red"]["id"], "pieces": 5,
                                          "taken": [{"bundle_id": plan[0]["id"], "pieces": 10},
                                                    {"bundle_id": plan[1]["id"], "pieces": 7}]}).get_json()["data"]
    assert [(b["id"], b["pieces"]) for b in again["bundles"]] == [(plan[1]["id"], 3), (plan[2]["id"], 2)]
    short = billing_staff.post(url, json={"product_id": designs["red"]["id"], "pieces": 31})
    assert short.status_code == 400

    # Billing the plan, then picking again, starts after what is reserved.
    inv = _bill(billing_staff, None, [{"bundle_id": b["id"], "pieces": b["pieces"]} for b in plan])
    assert len(inv["lines"]) == 3


@pytest.fixture
def billing_staff(app, designs, owner_client):
    return _client(app, "billing@a.test")


def test_design_labels_and_print_log(designs, owner_client):
    design_id = _bundles(owner_client, designs["first"]["id"])[0]["design_qr_id"]
    labels = owner_client.get(f"/api/v1/designs/labels?ids={design_id}").get_json()["data"]["labels"]
    assert labels[0]["design_code"] == "BN 101" and labels[0]["supplier_name"] == "Surat Silk Mills"
    assert sorted(labels[0]["colors"]) == ["Blue", "Red"]
    res = owner_client.post("/api/v1/designs/print-log", json={"design_ids": [design_id], "layout": "a4_24"})
    assert res.status_code == 201, res.get_json()
    assert owner_client.get(f"/api/v1/designs/{design_id}").get_json()["data"]["print_count"] == 1
    # Bundle labels carry the design QR too.
    bundle = _bundles(owner_client, designs["first"]["id"])[0]
    label = owner_client.get(f"/api/v1/bundles/labels?ids={bundle['id']}").get_json()["data"]["labels"][0]
    assert label["design_token"] and label["design_code"] == "BN 101"


# --- Agents and commission (Q19) ---------------------------------------------------------

def test_agent_commission_payment_and_reversal(app, gst_shop, owner_client):
    res = owner_client.post("/api/v1/agents", json={"name": "Ramesh Broker", "phone": "9800000000",
                                                     "commission_percent": "2", "opening_balance": "500"})
    assert res.status_code == 201, res.get_json()
    agent = res.get_json()["data"]
    assert agent["code"] == "AG-00001" and agent["balance"] == "500.00"
    assert owner_client.post("/api/v1/agents", json={"name": "Bad", "commission_percent": "120"}).status_code == 400

    supplier = owner_client.post("/api/v1/suppliers", json={"name": "Surat Silk Mills", "gstin": GJ_GSTIN}).get_json()["data"]
    product = _product(owner_client, "Banarasi Red", "BN 101", "Red")
    body = {"supplier_id": supplier["id"], "purchase_date": "2026-12-20", "agent_id": agent["id"],
            "lines": [{"product_id": product["id"], "bundle_count": 5, "pieces_per_bundle": 10,
                       "purchase_price_per_bundle": "3001", "selling_price_per_bundle": "4500"}]}
    draft = owner_client.post("/api/v1/purchases", json=body).get_json()["data"]
    # Default % from the agent, on the value before GST (15,005 x 2% = 300.10).
    assert (draft["commission_percent"], draft["commission_amount"]) == ("2.00", "300.10")
    draft = owner_client.patch(f"/api/v1/purchases/{draft['id']}", json={"commission_percent": "1.5"}).get_json()["data"]
    assert draft["commission_amount"] == "225.08"
    posted = owner_client.post(f"/api/v1/purchases/{draft['id']}/post").get_json()["data"]
    assert posted["agent"]["name"] == "Ramesh Broker"
    assert owner_client.get(f"/api/v1/purchases?agent_id={agent['id']}").get_json()["total"] == 1

    s = owner_client.get(f"/api/v1/agents/{agent['id']}/summary").get_json()["data"]
    assert (s["opening"], s["commission"], s["balance"], s["purchases"]) == ("500.00", "225.08", "725.08", 1)

    cash = _methods(owner_client)["cash"]
    res = owner_client.post("/api/v1/agent-payments", json={"agent_id": agent["id"], "amount": "700",
                                                           "payment_method_id": cash})
    assert res.status_code == 201, res.get_json()
    pay = res.get_json()["data"]
    assert pay["number"] == "AP-00001"
    book = owner_client.get("/api/v1/cash-book").get_json()["data"]
    assert any(e["source"] == "agent_payment" and e["cash_out"] == "700.00" for e in book["entries"])

    res = owner_client.post(f"/api/v1/agent-payments/{pay['id']}/reverse", json={"reason": "Paid twice"})
    assert res.status_code == 200 and res.get_json()["data"]["status"] == "reversed"
    assert owner_client.post(f"/api/v1/agent-payments/{pay['id']}/reverse", json={"reason": "x"}).status_code == 409
    book = owner_client.get("/api/v1/cash-book").get_json()["data"]
    assert any(e["source"] == "agent_payment_reversal" and e["cash_in"] == "700.00" for e in book["entries"])
    ledger = owner_client.get(f"/api/v1/agents/{agent['id']}/ledger").get_json()
    assert ledger["items"][0]["running_balance"] == "725.08"
    st = owner_client.get(f"/api/v1/agents/{agent['id']}/statement?date_from=2026-01-01").get_json()["data"]
    assert st["closing_balance"] == "725.08" and len(st["entries"]) == 4

    # Billing staff can't see or pay agents; the ledger is append-only.
    staff = _client(app, "billing@a.test")
    assert staff.get(f"/api/v1/agents/{agent['id']}/summary").status_code == 403
    assert staff.post("/api/v1/agent-payments", json={"agent_id": agent["id"], "amount": "1",
                                                      "payment_method_id": cash}).status_code == 403
    with app.app_context():
        with pytest.raises(InternalError):
            db.session.execute(text("UPDATE agent_ledger_entries SET credit = 1"))
        db.session.rollback()


def test_clearing_the_agent_clears_commission(gst_shop, owner_client):
    agent = owner_client.post("/api/v1/agents", json={"name": "Broker", "commission_percent": "3"}).get_json()["data"]
    supplier = owner_client.post("/api/v1/suppliers", json={"name": "Mills", "state_code": "24"}).get_json()["data"]
    product = _product(owner_client, "Silk", "S1", "Green")
    draft = owner_client.post("/api/v1/purchases", json={
        "supplier_id": supplier["id"], "agent_id": agent["id"], "lines": [
            {"product_id": product["id"], "bundle_count": 1, "pieces_per_bundle": 10,
             "purchase_price_per_bundle": "1000", "selling_price_per_bundle": "1500"}]}).get_json()["data"]
    assert draft["commission_amount"] == "30.00"
    draft = owner_client.patch(f"/api/v1/purchases/{draft['id']}", json={"agent_id": None}).get_json()["data"]
    assert (draft["agent"], draft["commission_percent"], draft["commission_amount"]) == (None, "0.00", "0.00")


# --- Editing a confirmed bill (Q18) ------------------------------------------------------

def _edit(client, invoice_id, lines=None, reason="Correction", expect=200, **fields):
    draft = client.post(f"/api/v1/invoices/{invoice_id}/edit").get_json()["data"]
    body = dict(fields)
    if lines is not None:
        body["lines"] = lines
    if body:
        res = client.patch(f"/api/v1/invoices/{draft['id']}", json=body)
        assert res.status_code == 200, res.get_json()
    res = client.post(f"/api/v1/invoices/{draft['id']}/confirm", json={"edit_reason": reason})
    assert res.status_code == expect, res.get_json()
    return res.get_json().get("data") or res.get_json()


def _drop_drafts(client):
    for d in client.get("/api/v1/invoices?order_status=draft").get_json()["items"]:
        assert client.delete(f"/api/v1/invoices/{d['id']}").status_code == 204


def test_edit_after_return_keeps_returned_pieces_and_moves_money(app, billing, owner_client):
    b1, b2, b3 = billing["bundles"][:3]
    cash = _methods(owner_client)["cash"]
    inv = _dispatched(owner_client, billing["local"], [b1, b2])           # 9,450
    _pay(owner_client, billing["local"], "9450", cash)
    line1 = inv["lines"][0]

    # An open (draft) return blocks editing.
    gr = owner_client.post("/api/v1/goods-returns", json={"invoice_id": inv["id"], "reason": "Fault",
                                                          "lines": [{"invoice_line_id": line1["id"], "pieces": 4}]})
    gr = gr.get_json()["data"]
    assert owner_client.post(f"/api/v1/invoices/{inv['id']}/edit").get_json()["error"]["code"] == "return_open"
    owner_client.post(f"/api/v1/goods-returns/{gr['id']}/inspect",
                      json={"lines": [{"line_id": gr["lines"][0]["id"], "condition": "good"}]})
    assert owner_client.post(f"/api/v1/goods-returns/{gr['id']}/approve").status_code == 200   # 1,890 credit

    # Returned pieces can't be taken off the bill.
    res = _edit(owner_client, inv["id"], [{"bundle_id": b1, "pieces": 3}, {"bundle_id": b2, "pieces": 10}],
                expect=400)
    assert res["error"]["code"] == "returned_pieces"
    _drop_drafts(owner_client)

    # Drop bundle 2, add 5 pieces of bundle 3: 10 x 472.50 + 5 x 472.50 = 7,087.50 -> 7,088.
    saved = _edit(owner_client, inv["id"], [{"bundle_id": b1, "pieces": 10}, {"bundle_id": b3, "pieces": 5}],
                  reason="Second bundle was not sent")
    assert saved["number"] == inv["number"] and saved["total"] == "7088.00" and saved["revision_no"] == 2
    assert saved["lines"][0]["id"] == line1["id"] and saved["lines"][0]["returned_pieces"] == 4
    two, three = _detail(owner_client, b2), _detail(owner_client, b3)
    assert (two["pieces_sold"], two["pieces_available"]) == (0, 10)
    assert three["pieces_sold"] == 5

    # Paid 9,450 + credit note 1,890 against 7,088: the bill is paid, the rest is advance.
    s = _summary(owner_client, billing["local"])
    assert (s["billed"], s["balance"], s["advance"]) == ("7088.00", "-4252.00", "4252.00")
    assert (saved["amount_paid"], saved["payment_status"]) == ("7088.00", "paid")
    bills = owner_client.get(f"/api/v1/customers/{billing['local']['id']}/bills").get_json()["items"]
    assert [b["number"] for b in bills].count(inv["number"]) == 1
    ledger = owner_client.get(f"/api/v1/customers/{billing['local']['id']}/ledger").get_json()["items"]
    assert any(e["entry_type"] == "invoice_revision" and e["credit"] == "9450.00" for e in ledger)
    _reconciles(owner_client)


def test_edit_can_change_customer_and_checks_credit_limit(app, billing, owner_client):
    b1 = billing["bundles"][0]
    cash = _methods(owner_client)["cash"]
    inv = _sale(owner_client, billing["local"], [b1])                    # 4,725 to Lakshmi
    _pay(owner_client, billing["local"], "1000", cash)
    owner_client.patch(f"/api/v1/customers/{billing['other']['id']}", json={"credit_limit": "1000"})

    _add_user(owner_client, "manager@a.test", "Manager")
    manager = _client(app, "manager@a.test")
    err = _edit(manager, inv["id"], customer_id=billing["other"]["id"], expect=400)
    assert err["error"]["code"] == "credit_limit_exceeded"
    _drop_drafts(owner_client)
    owner_client.patch(f"/api/v1/customers/{billing['other']['id']}", json={"credit_limit": None})

    saved = _edit(manager, inv["id"], customer_id=billing["other"]["id"], reason="Billed to the wrong shop")
    assert saved["customer"]["name"] == "Mumbai Fashions" and saved["is_interstate"] is True
    assert saved["igst_total"] != "0.00" and saved["amount_paid"] == "0.00"
    old, new = _summary(owner_client, billing["local"]), _summary(owner_client, billing["other"])
    assert (old["billed"], old["balance"], old["advance"]) == ("0.00", "-1000.00", "1000.00")
    assert new["billed"] == saved["total"] and new["balance"] == saved["total"]


def test_edit_needs_owner_or_manager_and_a_reason(app, billing, owner_client):
    inv = _sale(owner_client, billing["local"], [billing["bundles"][0]])
    assert billing["staff"].post(f"/api/v1/invoices/{inv['id']}/edit").status_code == 403
    cancelled = _sale(owner_client, billing["local"], [billing["bundles"][1]])
    owner_client.post(f"/api/v1/invoices/{cancelled['id']}/cancel", json={"reason": "x"})
    assert owner_client.post(f"/api/v1/invoices/{cancelled['id']}/edit").get_json()["error"]["code"] == "not_editable"
    draft = owner_client.post(f"/api/v1/invoices/{inv['id']}/edit").get_json()["data"]
    res = owner_client.post(f"/api/v1/invoices/{draft['id']}/confirm",
                            json={"edit_reason": "x", "payment": {"amount": "10", "payment_method_id":
                                                                  _methods(owner_client)["cash"]}})
    assert res.status_code == 400
    # Versions are kept and can't be changed.
    res = owner_client.post(f"/api/v1/invoices/{draft['id']}/confirm", json={"edit_reason": "Rate typo"})
    assert res.status_code == 200, res.get_json()
    revisions = owner_client.get(f"/api/v1/invoices/{inv['id']}/revisions").get_json()["data"]
    assert [r["revision_no"] for r in revisions] == [1] and revisions[0]["reason"] == "Rate typo"
    with app.app_context():
        with pytest.raises(InternalError):
            db.session.execute(text("UPDATE invoice_revisions SET reason = 'x'"))
        db.session.rollback()


# --- print size -----------------------------------------------------------------------------

def test_bill_print_format_setting(billing, owner_client):
    assert owner_client.put("/api/v1/business/settings", json={"name": "Shop A", "bill_print_format": "a5"}).status_code == 400
    res = owner_client.put("/api/v1/business/settings", json={"name": "Shop A", "bill_print_format": "both"})
    assert res.status_code == 200, res.get_json()
    inv = _sale(owner_client, billing["local"], [billing["bundles"][0]])
    assert _invoice(owner_client, inv["id"])["print_format"] == "both"
