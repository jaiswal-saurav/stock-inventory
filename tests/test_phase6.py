"""Phase 6: customer ledger and receipts (oldest first / chosen bills / advance / reversal), counter
payment, credit limit, cancel and bill edits moving money, goods returns with inspection and credit notes,
refunds, expenses, cash book and day close."""
import io
import threading
from datetime import timedelta
from decimal import Decimal

import pytest

from .test_bundles import _detail
from .test_inventory import _add_user, _client, _reconciles
from .test_invoices import _bill, _confirm, billing  # noqa: F401  (fixture)

D = Decimal


def _methods(client):
    items = client.get("/api/v1/payment-methods?page_size=50").get_json()["items"]
    return {m["kind"]: m["id"] for m in items}


def _sale(client, customer, bundle_ids, **confirm_body):
    inv = _bill(client, customer, [{"bundle_id": b, "pieces": 10} for b in bundle_ids])
    res = client.post(f"/api/v1/invoices/{inv['id']}/confirm", json=confirm_body or None)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _pay(client, customer, amount, method, expect=201, **extra):
    res = client.post("/api/v1/payments", json={"customer_id": customer["id"], "amount": str(amount),
                                                "payment_method_id": method, **extra})
    assert res.status_code == expect, res.get_json()
    return res.get_json().get("data") or res.get_json()


def _summary(client, customer):
    return client.get(f"/api/v1/customers/{customer['id']}/summary").get_json()["data"]


def _invoice(client, invoice_id):
    return client.get(f"/api/v1/invoices/{invoice_id}").get_json()["data"]


def _today(client):
    return client.get("/api/v1/cash-book").get_json()["data"]["date"]


# --- receipts and allocation -------------------------------------------------------------

def test_bill_is_owed_when_confirmed_and_receipt_pays_oldest_first(billing, owner_client):
    staff, cash = billing["staff"], _methods(owner_client)["cash"]
    a = _sale(staff, billing["local"], [billing["bundles"][0]])   # 4,500 + 5% = 4,725
    b = _sale(staff, billing["local"], [billing["bundles"][1]])
    assert a["total"] == "4725.00" and a["payment_status"] == "unpaid"
    s = _summary(staff, billing["local"])
    assert (s["balance"], s["billed"], s["open_bills"]) == ("9450.00", "9450.00", 2)

    receipt = _pay(staff, billing["local"], "6000", cash)
    assert receipt["number"] == "RCT-00001" and receipt["unallocated"] == "0.00"
    assert [(x["reference_no"], x["amount"]) for x in receipt["allocations"]] == [
        (a["number"], "4725.00"), (b["number"], "1275.00")]
    assert _invoice(staff, a["id"])["payment_status"] == "paid"
    second = _invoice(staff, b["id"])
    assert (second["payment_status"], second["amount_paid"], second["balance_due"]) == (
        "partially_paid", "1275.00", "3450.00")
    assert _summary(staff, billing["local"])["balance"] == "3450.00"

    ledger = staff.get(f"/api/v1/customers/{billing['local']['id']}/ledger?sort=entry_date&order=asc").get_json()
    assert [(e["entry_type"], e["running_balance"]) for e in ledger["items"]] == [
        ("invoice", "4725.00"), ("invoice", "9450.00"), ("payment", "3450.00")]


def test_chosen_bill_then_oldest_first_and_advance_used_by_next_bill(billing, owner_client):
    upi = _methods(owner_client)["upi"]
    a = _sale(owner_client, billing["local"], [billing["bundles"][0]])
    b = _sale(owner_client, billing["local"], [billing["bundles"][1]])
    bills = owner_client.get(f"/api/v1/customers/{billing['local']['id']}/bills?status=open").get_json()["items"]
    second = next(x for x in bills if x["invoice_id"] == b["id"])

    over = _pay(owner_client, billing["local"], "100", upi, expect=400,
                allocations=[{"bill_id": second["id"], "amount": "200"}])
    assert "allocations" in over["error"]["details"]

    receipt = _pay(owner_client, billing["local"], "5725", upi, reference_no="UPI-778812",
                   allocations=[{"bill_id": second["id"], "amount": "4725"}])
    paid = {x["reference_no"]: x["amount"] for x in receipt["allocations"]}
    assert paid == {b["number"]: "4725.00", a["number"]: "1000.00"}  # the rest goes to the oldest bill

    # Paying more than is owed leaves an advance, used by the next bill as soon as it is confirmed.
    _pay(owner_client, billing["local"], "5000", upi)
    s = _summary(owner_client, billing["local"])
    assert (s["balance"], s["advance"]) == ("-1275.00", "1275.00")
    c = _sale(owner_client, billing["local"], [billing["bundles"][2]])
    assert (c["payment_status"], c["amount_paid"]) == ("partially_paid", "1275.00")
    assert _summary(owner_client, billing["local"])["advance"] == "0.00"


def test_reversal_reopens_the_bill(app, billing, owner_client):
    cash = _methods(owner_client)["cash"]
    a = _sale(owner_client, billing["local"], [billing["bundles"][0]])
    receipt = _pay(billing["staff"], billing["local"], "4725", cash)
    assert _invoice(owner_client, a["id"])["payment_status"] == "paid"
    # Billing staff can take money but not reverse it.
    assert billing["staff"].post(f"/api/v1/payments/{receipt['id']}/reverse",
                                 json={"reason": "x"}).status_code == 403
    res = owner_client.post(f"/api/v1/payments/{receipt['id']}/reverse", json={"reason": "Cheque bounced"})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["status"] == "reversed"
    assert owner_client.post(f"/api/v1/payments/{receipt['id']}/reverse",
                             json={"reason": "again"}).get_json()["error"]["code"] == "already_reversed"
    assert _invoice(owner_client, a["id"])["payment_status"] == "unpaid"
    assert _summary(owner_client, billing["local"])["balance"] == "4725.00"


def test_payment_taken_at_the_counter_with_the_bill(billing, owner_client):
    cash = _methods(owner_client)["cash"]
    inv = _sale(billing["staff"], billing["local"], [billing["bundles"][0]],
                payment={"amount": "4725", "payment_method_id": cash})
    assert (inv["payment_status"], inv["settlements"][0]["entry_type"]) == ("paid", "payment")
    receipts = owner_client.get(f"/api/v1/payments?customer_id={billing['local']['id']}").get_json()["items"]
    assert receipts[0]["invoice_id"] == inv["id"] and receipts[0]["amount"] == "4725.00"
    too_much = _bill(billing["staff"], billing["local"], [{"bundle_id": billing["bundles"][1], "pieces": 10}])
    res = billing["staff"].post(f"/api/v1/invoices/{too_much['id']}/confirm",
                                json={"payment": {"amount": "5000", "payment_method_id": cash}})
    assert res.status_code == 400 and _invoice(owner_client, too_much["id"])["order_status"] == "draft"


def test_credit_limit_blocks_staff_and_manager_may_override(app, billing, owner_client):
    _add_user(owner_client, "manager@a.test", "Manager")
    manager = _client(app, "manager@a.test")
    staff, cash = billing["staff"], _methods(owner_client)["cash"]
    owner_client.patch(f"/api/v1/customers/{billing['local']['id']}", json={"credit_limit": "5000"})
    _sale(staff, billing["local"], [billing["bundles"][0]])  # 4,725 owed: within 5,000

    second = _bill(staff, billing["local"], [{"bundle_id": billing["bundles"][1], "pieces": 10}])
    res = staff.post(f"/api/v1/invoices/{second['id']}/confirm")
    assert res.status_code == 403
    err = res.get_json()["error"]
    assert err["code"] == "credit_limit_exceeded" and err["details"]["over_by"] == "4450.00"
    # Paying for it at the counter doesn't add to what is owed, so it goes through.
    paid = staff.post(f"/api/v1/invoices/{second['id']}/confirm",
                      json={"payment": {"amount": "4725", "payment_method_id": cash}})
    assert paid.status_code == 200, paid.get_json()

    third = _bill(staff, billing["local"], [{"bundle_id": billing["bundles"][2], "pieces": 10}])
    res = manager.post(f"/api/v1/invoices/{third['id']}/confirm")  # reason needed
    assert res.status_code == 400
    err = res.get_json()["error"]
    # The figures come back too, so the screen can show the block and ask the manager for a reason.
    assert err["code"] == "credit_limit_exceeded" and err["details"]["over_by"] and err["details"]["credit_override_reason"]
    res = manager.post(f"/api/v1/invoices/{third['id']}/confirm",
                       json={"credit_override_reason": "Pays every Saturday"})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["credit_override_reason"] == "Pays every Saturday"
    assert res.get_json()["data"]["credit_override_by"]
    assert owner_client.get("/api/v1/receivables?status=over_limit").get_json()["items"][0]["over_limit"] is True


def test_cancel_frees_money_and_edit_keeps_it_on_the_bill(app, billing, owner_client):
    _add_user(owner_client, "manager@a.test", "Manager")
    manager = _client(app, "manager@a.test")
    cash = _methods(owner_client)["cash"]
    a = _sale(owner_client, billing["local"], [billing["bundles"][0]])
    _pay(owner_client, billing["local"], "4725", cash)
    assert owner_client.post(f"/api/v1/invoices/{a['id']}/cancel", json={"reason": "Wrong customer"}).status_code == 200
    s = _summary(owner_client, billing["local"])
    assert (s["balance"], s["advance"], s["billed"]) == ("-4725.00", "4725.00", "0.00")
    assert _invoice(owner_client, a["id"])["payment_status"] == "unpaid"

    # Edit (same number): money on the bill stays on it.
    other = _sale(owner_client, billing["other"], [billing["bundles"][1]])
    _pay(owner_client, billing["other"], "2000", cash)
    draft = manager.post(f"/api/v1/invoices/{other['id']}/edit").get_json()["data"]
    manager.patch(f"/api/v1/invoices/{draft['id']}", json={"lines": [
        {"bundle_id": billing["bundles"][1], "pieces": 10}, {"bundle_id": billing["bundles"][2], "pieces": 10}]})
    res = manager.post(f"/api/v1/invoices/{draft['id']}/confirm", json={"edit_reason": "Second bundle missed"})
    assert res.status_code == 200, res.get_json()
    new = res.get_json()["data"]
    assert new["number"] == other["number"]
    assert (new["amount_paid"], new["payment_status"]) == ("2000.00", "partially_paid")
    assert [s["amount"] for s in new["settlements"]] == ["2000.00"]
    s = _summary(owner_client, billing["other"])
    assert (s["balance"], s["billed"], s["advance"]) == ("7450.00", "9450.00", "0.00")


def test_concurrent_receipts_never_over_allocate(app, billing, owner_client):
    cash = _methods(owner_client)["cash"]
    _sale(owner_client, billing["local"], [billing["bundles"][0]])
    _sale(owner_client, billing["local"], [billing["bundles"][1]])
    results, barrier = [], threading.Barrier(3)

    def worker():
        c = _client(app, "owner@a.test")
        barrier.wait()
        results.append(c.post("/api/v1/payments", json={"customer_id": billing["local"]["id"], "amount": "3000",
                                                        "payment_method_id": cash}).status_code)

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [201, 201, 201]
    bills = owner_client.get(f"/api/v1/customers/{billing['local']['id']}/bills").get_json()["items"]
    assert sum(D(x["paid"]) for x in bills) == D("9000")
    assert all(D(x["paid"]) <= D(x["amount"]) for x in bills)
    assert _summary(owner_client, billing["local"])["balance"] == "450.00"


def test_receivables_overdue_and_statement(billing, owner_client):
    today = _today(owner_client)
    from datetime import date
    past = (date.fromisoformat(today) - timedelta(days=30)).isoformat()
    due = (date.fromisoformat(today) - timedelta(days=15)).isoformat()
    inv = _bill(owner_client, billing["local"], [{"bundle_id": billing["bundles"][0], "pieces": 10}],
                invoice_date=past, due_date=due)
    _confirm(owner_client, inv["id"])
    _sale(owner_client, billing["other"], [billing["bundles"][1]])
    rows = owner_client.get("/api/v1/receivables?status=overdue").get_json()["items"]
    assert [(r["name"], r["overdue"], r["overdue_days"]) for r in rows] == [("Lakshmi Sarees", "4725.00", 15)]
    total = owner_client.get("/api/v1/receivables/summary").get_json()["data"]
    assert (total["receivable"], total["overdue"], total["customers_owing"]) == ("9450.00", "4725.00", 2)
    st = owner_client.get(f"/api/v1/customers/{billing['local']['id']}/statement").get_json()["data"]
    assert (st["closing_balance"], st["overdue"], len(st["open_bills"])) == ("4725.00", "4725.00", 1)
    dash = owner_client.get("/api/v1/dashboard/summary").get_json()["data"]
    assert dash["receivables"]["overdue"] == "4725.00"


def test_opening_balance_is_posted_for_new_customers(billing, owner_client):
    owing = owner_client.post("/api/v1/customers", json={"name": "Old Buyer", "opening_balance": "12000"}
                              ).get_json()["data"]
    advance = owner_client.post("/api/v1/customers", json={"name": "Prepaid Buyer", "opening_balance": "-3000"}
                                ).get_json()["data"]
    assert _summary(owner_client, owing)["balance"] == "12000.00"
    bills = owner_client.get(f"/api/v1/customers/{owing['id']}/bills").get_json()["items"]
    assert bills[0]["number"] == "Opening balance"
    inv = _sale(owner_client, advance, [billing["bundles"][0]])
    assert inv["amount_paid"] == "3000.00"


def test_inventory_staff_cannot_see_customer_accounts(app, billing, owner_client):
    _add_user(owner_client, "stock@a.test", "Inventory Staff")
    stock = _client(app, "stock@a.test")
    assert stock.get(f"/api/v1/customers/{billing['local']['id']}/summary").status_code == 403
    assert stock.get("/api/v1/payments").status_code == 403
    assert billing["staff"].get(f"/api/v1/customers/{billing['local']['id']}/summary").status_code == 200


# --- goods returns -----------------------------------------------------------------------

def _dispatched(client, customer, bundles):
    inv = _sale(client, customer, bundles)
    res = client.post(f"/api/v1/invoices/{inv['id']}/dispatch", json={"delivery_method": "pickup"})
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def test_goods_return_inspection_approval_and_credit_note(app, billing, owner_client):
    _add_user(owner_client, "stock@a.test", "Inventory Staff")
    stock = _client(app, "stock@a.test")
    staff = billing["staff"]
    b1, b2 = billing["bundles"][:2]
    inv = _dispatched(owner_client, billing["local"], [b1, b2])          # 9,450, unpaid
    line1, line2 = inv["lines"]

    not_yet = _sale(owner_client, billing["local"], [billing["bundles"][2]])
    res = staff.post("/api/v1/goods-returns", json={"invoice_id": not_yet["id"], "reason": "x",
                                                    "lines": [{"invoice_line_id": not_yet["lines"][0]["id"], "pieces": 1}]})
    assert res.get_json()["error"]["code"] == "not_dispatched"

    too_many = staff.post("/api/v1/goods-returns", json={"invoice_id": inv["id"], "reason": "Colour fault",
                                                         "lines": [{"invoice_line_id": line1["id"], "pieces": 11}]})
    assert too_many.status_code == 400 and "lines.0.pieces" in too_many.get_json()["error"]["details"]

    res = staff.post("/api/v1/goods-returns", json={"invoice_id": inv["id"], "reason": "Colour fault",
                                                    "lines": [{"invoice_line_id": line1["id"], "pieces": 4},
                                                              {"invoice_line_id": line2["id"], "pieces": 10}]})
    assert res.status_code == 201, res.get_json()
    gr = res.get_json()["data"]
    assert (gr["number"], gr["status"], gr["total"], gr["pending_inspection"]) == ("GR-00001", "draft", "6615.00", 2)
    # 4 of 10 pieces of a 4,725 line = 1,890; the full second line = 4,725.

    assert owner_client.post(f"/api/v1/goods-returns/{gr['id']}/approve").get_json()["error"]["code"] == \
        "inspection_pending"
    assert staff.post(f"/api/v1/goods-returns/{gr['id']}/inspect", json={"lines": []}).status_code == 403
    l1, l2 = gr["lines"]
    res = stock.post(f"/api/v1/goods-returns/{gr['id']}/inspect", json={"lines": [
        {"line_id": l1["id"], "condition": "good"}, {"line_id": l2["id"], "condition": "damaged", "note": "Torn pallu"}]})
    assert res.status_code == 200, res.get_json()
    assert staff.post(f"/api/v1/goods-returns/{gr['id']}/approve").status_code == 403

    # A second return can only take what is left (6 + 0 pieces).
    res = staff.post("/api/v1/goods-returns", json={"invoice_id": inv["id"], "reason": "More",
                                                    "lines": [{"invoice_line_id": line2["id"], "pieces": 1}]})
    assert res.status_code == 400

    res = owner_client.post(f"/api/v1/goods-returns/{gr['id']}/approve", headers={"Idempotency-Key": "gr-1"})
    assert res.status_code == 200, res.get_json()
    done = res.get_json()["data"]
    assert (done["status"], done["credit_note_no"], done["total"]) == ("approved", "CN-00001", "6615.00")
    assert (done["cgst_amount"], done["sgst_amount"]) == ("157.50", "157.50")
    assert done["settlement"]["applied_to_bill"] == "6615.00"
    again = owner_client.post(f"/api/v1/goods-returns/{gr['id']}/approve", headers={"Idempotency-Key": "gr-1"})
    assert again.get_json()["data"]["credit_note_no"] == "CN-00001"
    assert owner_client.post(f"/api/v1/goods-returns/{gr['id']}/approve").status_code == 409

    assert (_detail(owner_client, b1)["pieces_available"], _detail(owner_client, b1)["pieces_sold"]) == (4, 6)
    assert (_detail(owner_client, b2)["pieces_damaged"], _detail(owner_client, b2)["pieces_available"]) == (10, 0)
    bill = _invoice(owner_client, inv["id"])
    assert (bill["balance_due"], bill["payment_status"]) == ("2835.00", "partially_paid")
    assert [line["returned_pieces"] for line in bill["lines"]] == [4, 10]
    assert _summary(owner_client, billing["local"])["credit_notes"] == "6615.00"
    _reconciles(owner_client)


def test_return_credit_becomes_advance_and_only_owner_refunds(app, billing, owner_client):
    _add_user(owner_client, "accounts@a.test", "Accounts Staff")
    accounts = _client(app, "accounts@a.test")
    cash = _methods(owner_client)["cash"]
    inv = _dispatched(owner_client, billing["local"], [billing["bundles"][0]])
    _pay(owner_client, billing["local"], "4725", cash)
    gr = owner_client.post("/api/v1/goods-returns", json={"invoice_id": inv["id"], "reason": "Not needed", "lines": [
        {"invoice_line_id": inv["lines"][0]["id"], "pieces": 2}]}).get_json()["data"]
    owner_client.post(f"/api/v1/goods-returns/{gr['id']}/inspect",
                      json={"lines": [{"line_id": gr["lines"][0]["id"], "condition": "good"}]})
    done = owner_client.post(f"/api/v1/goods-returns/{gr['id']}/approve").get_json()["data"]
    assert done["total"] == "945.00" and done["settlement"]["credit_left"] == "945.00"
    assert _summary(owner_client, billing["local"])["advance"] == "945.00"

    body = {"customer_id": billing["local"]["id"], "amount": "945", "payment_method_id": cash,
            "goods_return_id": gr["id"]}
    assert accounts.post("/api/v1/refunds", json=body).status_code == 403
    assert billing["staff"].post("/api/v1/refunds", json=body).status_code == 403
    assert owner_client.post("/api/v1/refunds", json={**body, "amount": "1000"}).get_json()["error"]["code"] == \
        "refund_exceeds_credit"
    res = owner_client.post("/api/v1/refunds", json={**body, "amount": "500"})
    assert res.status_code == 201, res.get_json()
    assert res.get_json()["data"]["number"] == "RF-00001"
    assert owner_client.post("/api/v1/refunds", json={**body, "amount": "500"}).status_code == 422
    assert owner_client.post("/api/v1/refunds", json={**body, "amount": "445"}).status_code == 201
    assert owner_client.post("/api/v1/refunds", json={**body, "amount": "1"}).get_json()["error"]["code"] in (
        "refund_exceeds_credit", "credit_note_used")
    s = _summary(owner_client, billing["local"])
    assert (s["balance"], s["advance"], s["refunded"]) == ("0.00", "0.00", "945.00")


def test_cancelled_draft_return_frees_its_pieces(billing, owner_client):
    inv = _dispatched(owner_client, billing["local"], [billing["bundles"][0]])
    body = {"invoice_id": inv["id"], "reason": "x", "lines": [{"invoice_line_id": inv["lines"][0]["id"], "pieces": 10}]}
    gr = owner_client.post("/api/v1/goods-returns", json=body).get_json()["data"]
    assert owner_client.post("/api/v1/goods-returns", json=body).status_code == 400
    assert owner_client.post(f"/api/v1/goods-returns/{gr['id']}/cancel", json={"reason": "Customer kept it"}
                             ).get_json()["data"]["status"] == "cancelled"
    assert owner_client.post("/api/v1/goods-returns", json=body).status_code == 201


# --- expenses, cash book, day close ------------------------------------------------------

def _settings(client, **changes):
    current = client.get("/api/v1/business/settings").get_json()["data"]
    body = {k: v for k, v in current.items() if k not in ("id", "state") and v is not None}
    return client.put("/api/v1/business/settings", json={**body, **changes})


def _categories(client, kind):
    return {c["name"]: c["id"] for c in client.get(f"/api/v1/expense-categories?kind={kind}").get_json()["data"]}


def test_expenses_cash_book_and_day_close(app, billing, owner_client):
    _add_user(owner_client, "manager@a.test", "Manager")
    manager = _client(app, "manager@a.test")
    methods = _methods(owner_client)
    cash, upi = methods["cash"], methods["upi"]
    from datetime import date
    today = date.fromisoformat(_today(owner_client))
    yesterday = (today - timedelta(days=1)).isoformat()
    assert _settings(owner_client, opening_cash="1000", cash_start_date=yesterday).status_code == 200

    _sale(owner_client, billing["local"], [billing["bundles"][0]])
    _pay(manager, billing["local"], "4725", cash, payment_date=yesterday)
    _pay(manager, billing["other"], "2000", upi, payment_date=yesterday)
    rent = _categories(owner_client, "expense")["Rent"]
    exp = manager.post("/api/v1/expenses", json={"kind": "expense", "category_id": rent, "amount": "500",
                                                  "payment_method_id": cash, "entry_date": yesterday,
                                                  "party_name": "Landlord"})
    assert exp.status_code == 201, exp.get_json()
    assert exp.get_json()["data"]["number"] == "EXP-00001"
    wrong = manager.post("/api/v1/expenses", json={"kind": "income", "category_id": rent, "amount": "1",
                                                    "payment_method_id": cash})
    assert wrong.status_code == 400
    income = _categories(owner_client, "income")["Commission received"]
    assert manager.post("/api/v1/expenses", json={"kind": "income", "category_id": income, "amount": "200",
                                                   "payment_method_id": cash, "entry_date": yesterday}
                        ).get_json()["data"]["number"] == "INC-00001"
    big = manager.post("/api/v1/cash-transfers", json={"kind": "deposit", "amount": "99999",
                                                       "transfer_date": yesterday})
    assert big.get_json()["error"]["code"] == "not_enough_cash"
    assert manager.post("/api/v1/cash-transfers", json={"kind": "deposit", "amount": "3000",
                                                        "transfer_date": yesterday}).status_code == 201

    book = owner_client.get(f"/api/v1/cash-book?date={yesterday}").get_json()["data"]
    assert (book["opening_cash"], book["cash_in"], book["cash_out"], book["expected_cash"]) == (
        "1000.00", "4925.00", "3500.00", "2425.00")
    assert (book["collections_cash"], book["collections_other"]) == ("4725.00", "2000.00")
    assert [e["source"] for e in book["entries"]] == ["receipt", "expense", "expense", "transfer"]

    no_note = manager.post("/api/v1/cash-book/close", json={"date": yesterday, "counted_cash": "2400"})
    assert no_note.status_code == 400 and no_note.get_json()["error"]["code"] == "note_required"
    res = manager.post("/api/v1/cash-book/close", json={"date": yesterday, "counted_cash": "2400",
                                                        "note": "₹25 short, tea money"})
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["close"]["difference"] == "-25.00"
    # Today starts from the counted cash.
    assert owner_client.get("/api/v1/cash-book").get_json()["data"]["opening_cash"] == "2400.00"

    # The closed day is locked for cash, not for UPI.
    locked = _pay(manager, billing["local"], "10", cash, expect=409, payment_date=yesterday)
    assert locked["error"]["code"] == "day_closed"
    _pay(manager, billing["local"], "10", upi, payment_date=yesterday)
    assert manager.post("/api/v1/expenses", json={"kind": "expense", "category_id": rent, "amount": "5",
                                                   "payment_method_id": cash, "entry_date": yesterday}
                        ).status_code == 409
    assert _settings(owner_client, opening_cash="5").status_code == 400

    assert manager.post("/api/v1/cash-book/reopen", json={"date": yesterday, "reason": "x"}).status_code == 403
    res = owner_client.post("/api/v1/cash-book/reopen", json={"date": yesterday, "reason": "Late cash receipt"})
    assert res.status_code == 200 and res.get_json()["data"]["is_closed"] is False
    _pay(manager, billing["local"], "10", cash, payment_date=yesterday)
    assert owner_client.get("/api/v1/dashboard/summary").get_json()["data"]["cash"]["in_hand"] == "2435.00"


def test_cash_book_is_closed_up_to_the_latest_closed_day(app, billing, owner_client):
    """A skipped (unclosed) day before a closed day is locked too: a backdated cash entry would change
    the opening of every later, closed day. Reopening goes backwards from the latest closed day."""
    methods = _methods(owner_client)
    cash, upi = methods["cash"], methods["upi"]
    from datetime import date
    today = date.fromisoformat(_today(owner_client))
    d3, d2, d1 = [(today - timedelta(days=n)).isoformat() for n in (3, 2, 1)]
    assert _settings(owner_client, opening_cash="1000", cash_start_date=d3).status_code == 200
    rent = _categories(owner_client, "expense")["Rent"]

    def expense(day, method, amount="100"):
        return owner_client.post("/api/v1/expenses", json={"kind": "expense", "category_id": rent, "amount": amount,
                                                           "payment_method_id": method, "entry_date": day})

    def close(day, counted):
        return owner_client.post("/api/v1/cash-book/close", json={"date": day, "counted_cash": counted, "note": "ok"})

    assert expense(d2, cash).status_code == 201
    assert close(d3, "1000").status_code == 200
    assert close(d1, "900").status_code == 200          # d2 skipped
    book = owner_client.get(f"/api/v1/cash-book?date={d1}").get_json()["data"]
    assert book["closed_until"] == d1 and book["opening_cash"] == "900.00"
    assert book["unclosed_day"] is None                  # d2 can't be closed any more, so no reminder

    late = expense(d2, cash)
    assert late.status_code == 409
    assert late.get_json()["error"]["code"] == "day_closed"
    assert late.get_json()["error"]["details"]["closed_until"] == d1
    assert expense(d2, upi).status_code == 201           # online money doesn't touch the drawer
    assert _transfer_status(owner_client, d2) == 409
    res = close(d2, "900")
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "closed_later"
    # The closed day's figures did not move.
    assert owner_client.get(f"/api/v1/cash-book?date={d1}").get_json()["data"]["opening_cash"] == "900.00"

    res = owner_client.post("/api/v1/cash-book/reopen", json={"date": d3, "reason": "Missed entry"})
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "reopen_later_first"
    assert owner_client.post("/api/v1/cash-book/reopen", json={"date": d1, "reason": "Missed entry"}).status_code == 200
    book = owner_client.get(f"/api/v1/cash-book?date={d1}").get_json()["data"]
    assert book["closed_until"] == d3 and book["unclosed_day"] == d2   # the latest day with cash entries
    assert expense(d2, cash, "50").status_code == 201     # d2 is after the latest closed day again
    assert close(d2, "850").status_code == 200
    assert owner_client.get(f"/api/v1/cash-book?date={d1}").get_json()["data"]["opening_cash"] == "850.00"


def _transfer_status(client, day):
    return client.post("/api/v1/cash-transfers", json={"kind": "withdrawal", "amount": "10",
                                                       "transfer_date": day}).status_code


def test_expense_reversal_and_bill_photo(billing, owner_client):
    cash = _methods(owner_client)["cash"]
    rent = _categories(owner_client, "expense")["Electricity"]
    exp = owner_client.post("/api/v1/expenses", json={"kind": "expense", "category_id": rent, "amount": "1840",
                                                       "payment_method_id": cash}).get_json()["data"]
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    res = owner_client.post(f"/api/v1/expenses/{exp['id']}/attachment",
                            data={"file": (io.BytesIO(png), "bill.png", "image/png")},
                            content_type="multipart/form-data")
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["attachment"]["name"] == "bill.png"
    got = owner_client.get(f"/api/v1/expenses/{exp['id']}/attachment")
    assert got.status_code == 200 and got.data == png
    fake = owner_client.post(f"/api/v1/expenses/{exp['id']}/attachment",
                             data={"file": (io.BytesIO(b"hello"), "x.png", "image/png")},
                             content_type="multipart/form-data")
    assert fake.status_code == 400

    res = owner_client.post(f"/api/v1/expenses/{exp['id']}/reverse", json={"reason": "Entered twice"})
    assert res.get_json()["data"]["status"] == "reversed"
    totals = owner_client.get("/api/v1/expenses/totals").get_json()["data"]
    assert totals["expense"] == "0.00"
    book = owner_client.get("/api/v1/cash-book").get_json()["data"]
    assert (book["cash_in"], book["cash_out"]) == ("1840.00", "1840.00")


@pytest.mark.parametrize("role", ["Billing Staff", "Inventory Staff"])
def test_cash_book_is_not_for_counter_or_stock_staff(app, billing, owner_client, role):
    if role == "Billing Staff":
        c = billing["staff"]
    else:
        _add_user(owner_client, "stock@a.test", role)
        c = _client(app, "stock@a.test")
    assert c.get("/api/v1/cash-book").status_code == 403
    assert c.get("/api/v1/expenses").status_code == 403
