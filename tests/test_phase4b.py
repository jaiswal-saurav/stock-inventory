"""Phase 4b: bill-wise supplier payments, supplier statement, low-stock alert, export page size."""
import threading
from decimal import Decimal

from models import SupplierAllocation, db

from .conftest import login
from .test_purchases import _draft, _setup


def _cash(client):
    return client.get("/api/v1/payment-methods").get_json()["items"][0]["id"]


def _post(client, supplier, product, bundles=5, price="1000", date="2026-12-20", bill_no=None):
    d = _draft(client, supplier, product, bundles=bundles, price=price, purchase_date=date,
               supplier_invoice_no=bill_no or f"BILL-{date}-{price}")
    assert client.post(f"/api/v1/purchases/{d['id']}/post").status_code == 200
    return d


def _pay(client, supplier, amount, allocations=None, date="2026-12-24"):
    body = {"supplier_id": supplier["id"], "payment_method_id": _cash(client), "amount": amount, "payment_date": date}
    if allocations is not None:
        body["allocations"] = allocations
    return client.post("/api/v1/supplier-payments", json=body)


def _bills(client, supplier, status=None):
    q = f"?status={status}" if status else ""
    return client.get(f"/api/v1/suppliers/{supplier['id']}/bills{q}").get_json()["items"]


def _invariant(app, client, supplier):
    """Balance = open bills - advance, and never both an open bill and an unallocated advance."""
    s = client.get(f"/api/v1/suppliers/{supplier['id']}/summary").get_json()["data"]
    open_total = sum(Decimal(b["outstanding"]) for b in _bills(client, supplier, "open"))
    assert Decimal(s["balance"]) == open_total - Decimal(s["advance"])
    assert not (open_total > 0 and Decimal(s["advance"]) > 0)
    return s


# --- bill-wise allocation ---------------------------------------------------------------

def test_payment_settles_oldest_bill_first(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    a = _post(owner_client, supplier, product, date="2026-12-10")            # 5,250
    b = _post(owner_client, supplier, product, price="2000", date="2026-12-15")  # 10,500
    pay = _pay(owner_client, supplier, "6000").get_json()["data"]
    assert pay["unallocated"] == "0.00"
    assert [(x["reference_no"], x["amount"]) for x in pay["allocations"]] == [(a["number"] or "PUR-00001", "5250.00"),
                                                                             ("PUR-00002", "750.00")]
    bills = {x["number"]: x for x in _bills(owner_client, supplier)}
    assert (bills["PUR-00001"]["status"], bills["PUR-00001"]["outstanding"]) == ("paid", "0.00")
    assert (bills["PUR-00002"]["status"], bills["PUR-00002"]["outstanding"]) == ("partly_paid", "9750.00")
    s = _invariant(app, owner_client, supplier)
    assert (s["open_bills"], s["oldest_open_bill_date"]) == (1, "2026-12-15")
    detail = owner_client.get(f"/api/v1/purchases/{b['id']}").get_json()["data"]
    assert detail["payment"]["paid"] == "750.00" and detail["payment"]["allocations"][0]["reference_no"] == "SP-00001"


def test_payment_against_chosen_bill(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product, date="2026-12-10")
    _post(owner_client, supplier, product, price="2000", date="2026-12-15")
    newer = next(b for b in _bills(owner_client, supplier) if b["number"] == "PUR-00002")
    pay = _pay(owner_client, supplier, "12000", [{"bill_id": newer["id"], "amount": "10500"}]).get_json()["data"]
    # The chosen bill first; the rest goes to the older bill automatically.
    assert [(x["reference_no"], x["amount"], x["is_auto"]) for x in pay["allocations"]] == \
        [("PUR-00002", "10500.00", False), ("PUR-00001", "1500.00", True)]
    _invariant(app, owner_client, supplier)


def test_allocation_validation(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product)
    bill = _bills(owner_client, supplier)[0]
    other = owner_client.post("/api/v1/suppliers", json={"name": "Other"}).get_json()["data"]
    cases = [
        ("6000", [{"bill_id": bill["id"], "amount": "5250.01"}]),     # more than the bill
        ("1000", [{"bill_id": bill["id"], "amount": "2000"}]),        # more than the payment
        ("100", [{"bill_id": 999999, "amount": "100"}]),               # not a bill
        ("100", [{"bill_id": bill["id"], "amount": "50"}, {"bill_id": bill["id"], "amount": "50"}]),  # twice
        ("100", [{"bill_id": bill["id"], "amount": "1.001"}]),
        ("100", [{"bill_id": bill["id"]}]),
    ]
    for amount, allocations in cases:
        assert _pay(owner_client, supplier, amount, allocations).status_code == 400, allocations
    assert _pay(owner_client, other, "100", [{"bill_id": bill["id"], "amount": "100"}]).status_code == 400
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(SupplierAllocation.id))).scalar_one() == 0


def test_advance_is_used_by_the_next_bill(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product, date="2026-12-10")  # 5,250
    pay = _pay(owner_client, supplier, "8000").get_json()["data"]
    assert pay["unallocated"] == "2750.00"
    assert _invariant(app, owner_client, supplier)["advance"] == "2750.00"
    _post(owner_client, supplier, product, price="2000", date="2026-12-24")  # 10,500
    s = _invariant(app, owner_client, supplier)
    assert (s["advance"], s["balance"]) == ("0.00", "7750.00")
    newer = next(b for b in _bills(owner_client, supplier) if b["number"] == "PUR-00002")
    assert newer["paid"] == "2750.00"


def test_reversal_reopens_bills_and_reapplies_advances(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product, date="2026-12-10")                    # 5,250
    _post(owner_client, supplier, product, price="2000", date="2026-12-15")      # 10,500
    first = _pay(owner_client, supplier, "5250").get_json()["data"]               # pays bill 1
    second = _pay(owner_client, supplier, "12000").get_json()["data"]             # bill 2 + 1,500 advance
    assert second["unallocated"] == "1500.00"
    res = owner_client.post(f"/api/v1/supplier-payments/{first['id']}/reverse", json={"reason": "Cheque bounced"})
    data = res.get_json()["data"]
    assert data["unallocated"] == "0.00" and all(a["voided"] for a in data["allocations"])
    bills = {b["number"]: b for b in _bills(owner_client, supplier)}
    assert bills["PUR-00001"]["outstanding"] == "3750.00"  # 5,250 reopened, 1,500 advance applied
    s = _invariant(app, owner_client, supplier)
    assert s["balance"] == "3750.00"


def test_opening_balance_is_a_bill(app, owner_client):
    supplier = owner_client.post("/api/v1/suppliers", json={
        "name": "Old Supplier", "opening_balance": "10000", "opening_date": "2026-12-01"}).get_json()["data"]
    _pay(owner_client, supplier, "4000")
    bills = _bills(owner_client, supplier)
    assert [(b["number"], b["outstanding"], b["status"]) for b in bills] == [("Opening balance", "6000.00", "partly_paid")]


def test_supplier_return_reduces_its_own_bill(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product, date="2026-12-10")
    newer = _post(owner_client, supplier, product, price="3000", date="2026-12-15")  # 5 x 10 pcs @ 3,000
    bundle = owner_client.get(f"/api/v1/bundles?purchase_id={newer['id']}").get_json()["items"][0]
    res = owner_client.post("/api/v1/inventory/adjustments", json={
        "bundle_id": bundle["id"], "action": "return_to_supplier", "pieces": 2, "reason": "Defect"})
    assert res.status_code == 201 and res.get_json()["data"]["status"] == "approved"
    bills = {b["number"]: b for b in _bills(owner_client, supplier)}
    assert bills["PUR-00002"]["paid"] == "630.00" and bills["PUR-00001"]["paid"] == "0.00"
    _invariant(app, owner_client, supplier)


def test_concurrent_payments_never_overallocate(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product)  # 5,250
    cash = _cash(owner_client)
    results = []

    def pay(i):
        c = app.test_client()
        login(c, "owner@a.test")
        results.append(c.post("/api/v1/supplier-payments", json={
            "supplier_id": supplier["id"], "payment_method_id": cash, "amount": "2000"}).status_code)

    threads = [threading.Thread(target=pay, args=(i,)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results == [201] * 4
    bill = _bills(owner_client, supplier)[0]
    assert (bill["paid"], bill["outstanding"]) == ("5250.00", "0.00")
    assert _invariant(app, owner_client, supplier)["advance"] == "2750.00"


def test_bills_list_and_statement(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product, date="2026-11-10")
    _post(owner_client, supplier, product, price="2000", date="2026-12-15")
    _pay(owner_client, supplier, "6000", date="2026-12-20")
    every = owner_client.get("/api/v1/supplier-bills?status=open").get_json()
    assert every["total"] == 1 and every["items"][0]["supplier_name"] == "Surat Silk Mills"
    assert "age_days" in every["items"][0]

    st = owner_client.get(f"/api/v1/suppliers/{supplier['id']}/statement?date_from=2026-12-01&date_to=2026-12-31")
    data = st.get_json()["data"]
    assert data["opening_balance"] == "5250.00"  # the November bill
    assert [(e["entry_type"], e["balance"]) for e in data["entries"]] == [("purchase", "15750.00"), ("payment", "9750.00")]
    assert (data["total_credit"], data["total_debit"], data["closing_balance"]) == ("10500.00", "6000.00", "9750.00")
    assert [b["outstanding"] for b in data["open_bills"]] == ["9750.00"]
    assert owner_client.get(f"/api/v1/suppliers/{supplier['id']}/statement?date_from=2026-12-31&date_to=2026-12-01"
                            ).status_code == 400

    billing = app.test_client()
    login(billing, "billing@a.test")
    assert billing.get(f"/api/v1/suppliers/{supplier['id']}/statement").status_code == 403
    assert billing.get("/api/v1/supplier-bills").status_code == 403


# --- low stock ---------------------------------------------------------------------------

def test_low_stock_alert(app, gst_shop, owner_client):
    supplier, product = _setup(owner_client)
    _post(owner_client, supplier, product)  # 50 pieces
    other = owner_client.post("/api/v1/products", json={"name": "No alert", "gst_rate": "5"}).get_json()["data"]
    assert owner_client.patch(f"/api/v1/products/{product['id']}", json={"reorder_level": -1}).status_code == 400
    p = owner_client.patch(f"/api/v1/products/{product['id']}", json={"reorder_level": 49}).get_json()["data"]
    assert (p["reorder_level"], p["low_stock"]) == (49, False)
    assert owner_client.get("/api/v1/products?stock=low").get_json()["total"] == 0

    p = owner_client.patch(f"/api/v1/products/{product['id']}", json={"reorder_level": 50}).get_json()["data"]
    assert p["low_stock"] is True
    low = owner_client.get("/api/v1/products?stock=low").get_json()["items"]
    assert [x["id"] for x in low] == [product["id"]]  # products without a level never alert
    assert other["id"] not in [x["id"] for x in low]
    summary = owner_client.get("/api/v1/inventory/summary?stock=low").get_json()["items"]
    assert [(r["product_id"], r["low_stock"], r["reorder_level"]) for r in summary] == [(product["id"], True, 50)]
    assert owner_client.get("/api/v1/dashboard/summary").get_json()["data"]["stock"]["low_stock"] == 1

    bundle = owner_client.get("/api/v1/bundles").get_json()["items"][0]
    token = owner_client.get(f"/api/v1/bundles/{bundle['id']}").get_json()["data"]["qr_token"]
    scanned = owner_client.get(f"/api/v1/scan/{token}").get_json()["data"]
    assert scanned["product_stock"] == {"available_pieces": 50, "reorder_level": 50, "low_stock": True}


def test_export_page_size(owner_client):
    for i in range(3):
        owner_client.post("/api/v1/products", json={"name": f"P{i}", "gst_rate": "5"})
    normal = owner_client.get("/api/v1/products?page_size=500").get_json()
    export = owner_client.get("/api/v1/products?page_size=500&export=true").get_json()
    assert (normal["page_size"], export["page_size"]) == (100, 500)
    assert owner_client.get("/api/v1/products?page_size=5000&export=true").get_json()["page_size"] == 1000
