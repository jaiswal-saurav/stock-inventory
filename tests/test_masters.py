"""Categories, products, suppliers, customers, payment methods."""
from models import SupplierLedgerEntry, db

from .conftest import login, make_business

GJ_GSTIN = "24AAACB1234C1Z5"
MH_GSTIN = "27AAACM5678D1Z2"


def test_category_crud_and_rules(owner_client):
    res = owner_client.post("/api/v1/product-categories", json={"name": "Silk"})
    assert res.status_code == 201
    cat_id = res.get_json()["data"]["id"]
    assert owner_client.post("/api/v1/product-categories", json={"name": "silk"}).status_code == 409

    owner_client.post("/api/v1/products", json={"name": "Kanjivaram Red", "category_id": cat_id, "gst_rate": "5"})
    res = owner_client.delete(f"/api/v1/product-categories/{cat_id}")
    assert res.status_code == 422, "a category with products can't be deleted"

    listed = owner_client.get("/api/v1/product-categories?q=sil").get_json()
    assert listed["total"] == 1 and listed["items"][0]["product_count"] == 1

    empty = owner_client.post("/api/v1/product-categories", json={"name": "Cotton"}).get_json()["data"]
    assert owner_client.delete(f"/api/v1/product-categories/{empty['id']}").status_code == 204


def test_product_create_validation_and_auto_sku(owner_client):
    res = owner_client.post("/api/v1/products", json={
        "name": "Banarasi Blue", "gst_rate": 5, "hsn_code": "5007", "default_pieces_per_bundle": 10,
        "purchase_price_per_bundle": "4500.50", "selling_price_per_bundle": 6000})
    assert res.status_code == 201
    product = res.get_json()["data"]
    assert product["sku"] == "P-00001"
    assert product["purchase_price_per_bundle"] == "4500.50", "money is returned as an exact string"
    assert product["selling_price_per_bundle"] == "6000.00"
    assert product["available_pieces"] == 0

    bad = owner_client.post("/api/v1/products", json={
        "name": "X", "gst_rate": "41", "hsn_code": "12", "selling_price_per_bundle": "10.005"})
    assert bad.status_code == 400
    details = bad.get_json()["error"]["details"]
    assert set(details) >= {"gst_rate", "hsn_code", "selling_price_per_bundle"}

    dup = owner_client.post("/api/v1/products", json={"name": "Y", "sku": "p-00001", "gst_rate": 5})
    assert dup.status_code == 409


def test_product_list_search_filter_sort(owner_client):
    cat = owner_client.post("/api/v1/product-categories", json={"name": "Silk"}).get_json()["data"]["id"]
    for i in range(12):
        owner_client.post("/api/v1/products", json={
            "name": f"Saree {i:02d}", "design_no": f"D-{100 + i}", "gst_rate": 5,
            "category_id": cat if i % 3 == 0 else None, "is_active": i != 11,
            "selling_price_per_bundle": str(1000 + i * 10)})
    page = owner_client.get("/api/v1/products?page_size=5&page=3").get_json()
    assert page["total"] == 12 and len(page["items"]) == 2
    assert owner_client.get("/api/v1/products?q=D-105").get_json()["total"] == 1
    assert owner_client.get(f"/api/v1/products?category_id={cat}").get_json()["total"] == 4
    assert owner_client.get("/api/v1/products?is_active=false").get_json()["total"] == 1
    prices = [p["selling_price_per_bundle"] for p in owner_client.get(
        "/api/v1/products?sort=selling_price_per_bundle&order=desc&page_size=3").get_json()["items"]]
    assert prices == ["1110.00", "1100.00", "1090.00"]
    assert owner_client.get("/api/v1/products?sort=description").status_code == 400
    assert owner_client.get("/api/v1/products?stock=out_of_stock").get_json()["total"] == 12


def test_records_are_isolated_between_businesses(app, owner_client, client):
    pid = owner_client.post("/api/v1/products", json={"name": "Mine", "gst_rate": 5}).get_json()["data"]["id"]
    sid = owner_client.post("/api/v1/suppliers", json={"name": "Mine Supplier"}).get_json()["data"]["id"]
    owner_client.post("/api/v1/auth/logout")
    with app.test_request_context():
        make_business("Shop B", "owner@b.test")
    other = app.test_client()
    assert login(other, "owner@b.test").status_code == 200
    assert other.get(f"/api/v1/products/{pid}").status_code == 404
    assert other.patch(f"/api/v1/products/{pid}", json={"name": "stolen"}).status_code == 404
    assert other.get(f"/api/v1/suppliers/{sid}").status_code == 404
    assert other.get("/api/v1/products").get_json()["total"] == 0
    # Codes are numbered per business.
    assert other.post("/api/v1/products", json={"name": "B1", "gst_rate": 5}).get_json()["data"]["sku"] == "P-00001"


def test_supplier_gstin_sets_state_and_opening_balance_goes_to_ledger(app, owner_client):
    res = owner_client.post("/api/v1/suppliers", json={
        "name": "Surat Silk Mills", "gstin": GJ_GSTIN.lower(), "opening_balance": "15000"})
    assert res.status_code == 201
    supplier = res.get_json()["data"]
    assert supplier["code"] == "S-00001"
    assert supplier["gstin"] == GJ_GSTIN and supplier["state_code"] == "24" and supplier["state"] == "Gujarat"
    assert supplier["balance"] == "15000.00"
    with app.app_context():
        entries = db.session.execute(db.select(SupplierLedgerEntry)).scalars().all()
        assert [(e.entry_type, e.credit) for e in entries] == [("opening", 15000)]

    mismatch = owner_client.post("/api/v1/suppliers", json={"name": "X", "gstin": MH_GSTIN, "state_code": "24"})
    assert mismatch.status_code == 400 and "state_code" in mismatch.get_json()["error"]["details"]
    dup = owner_client.post("/api/v1/suppliers", json={"name": "Again", "gstin": GJ_GSTIN})
    assert dup.status_code == 409

    locked = owner_client.patch(f"/api/v1/suppliers/{supplier['id']}", json={"opening_balance": "1"})
    assert locked.status_code == 400
    ok = owner_client.patch(f"/api/v1/suppliers/{supplier['id']}", json={"phone": "9800000000", "city": "Surat"})
    assert ok.status_code == 200 and ok.get_json()["data"]["city"] == "Surat"


def test_supplier_list_filters_by_balance(owner_client):
    owner_client.post("/api/v1/suppliers", json={"name": "Owed", "opening_balance": "500"})
    owner_client.post("/api/v1/suppliers", json={"name": "Clear"})
    owed = owner_client.get("/api/v1/suppliers?has_balance=true").get_json()
    assert [s["name"] for s in owed["items"]] == ["Owed"]
    by_balance = owner_client.get("/api/v1/suppliers?sort=balance&order=desc").get_json()["items"]
    assert by_balance[0]["name"] == "Owed"


def test_customer_create_with_credit_limit(owner_client):
    res = owner_client.post("/api/v1/customers", json={
        "name": "Lakshmi Sarees", "state_code": "27", "credit_limit": "200000", "phone": "9876543210"})
    assert res.status_code == 201
    c = res.get_json()["data"]
    assert c["code"] == "C-00001" and c["state"] == "Maharashtra" and c["credit_limit"] == "200000.00"
    assert owner_client.post("/api/v1/customers", json={"name": "Bad", "credit_limit": "-1"}).status_code == 400
    assert owner_client.get("/api/v1/customers?q=lakshmi").get_json()["total"] == 1


def test_master_permissions(app, client, shop):
    from .conftest import make_user
    from models import Business, User
    with app.test_request_context():
        business = db.session.get(Business, shop["business_id"])
        owner = db.session.get(User, shop["owner_id"])
        make_user(business, owner, "inv@a.test", "inventory")
    # Billing: can manage customers, cannot touch products or suppliers.
    login(client, "billing@a.test")
    assert client.post("/api/v1/products", json={"name": "X", "gst_rate": 5}).status_code == 403
    assert client.get("/api/v1/suppliers").status_code == 403
    assert client.post("/api/v1/customers", json={"name": "Walk-in"}).status_code == 201
    client.post("/api/v1/auth/logout")
    # Inventory: can view products and suppliers, cannot create them.
    login(client, "inv@a.test")
    assert client.get("/api/v1/products").status_code == 200
    assert client.get("/api/v1/suppliers").status_code == 200
    assert client.post("/api/v1/suppliers", json={"name": "X"}).status_code == 403


def test_default_payment_methods_and_management(owner_client):
    methods = owner_client.get("/api/v1/payment-methods").get_json()["items"]
    assert [m["name"] for m in methods] == ["Cash", "UPI", "Bank transfer", "Cheque"]
    res = owner_client.post("/api/v1/payment-methods", json={"name": "NEFT", "kind": "bank"})
    assert res.status_code == 201
    assert owner_client.post("/api/v1/payment-methods", json={"name": "neft", "kind": "bank"}).status_code == 409
    assert owner_client.post("/api/v1/payment-methods", json={"name": "Gold", "kind": "barter"}).status_code == 400
    mid = res.get_json()["data"]["id"]
    assert owner_client.patch(f"/api/v1/payment-methods/{mid}", json={"is_active": False}).get_json()["data"]["is_active"] is False


def test_states_lookup(owner_client):
    states = owner_client.get("/api/v1/meta/states").get_json()["data"]
    assert {"code": "24", "name": "Gujarat"} in states


def test_dashboard_summary_respects_permissions(owner_client, client, shop):
    owner_client.post("/api/v1/suppliers", json={"name": "S", "opening_balance": "750.50"})
    data = owner_client.get("/api/v1/dashboard/summary").get_json()["data"]
    assert data["payable"] == "750.50" and data["stock"]["pieces"] == 0 and "users" in data
    login(client, "billing@a.test")
    billing = client.get("/api/v1/dashboard/summary").get_json()["data"]
    assert "payable" not in billing and "purchases" not in billing


def test_supplier_balance_hidden_without_ledger_permission(app, owner_client, shop):
    from .conftest import make_user
    from models import Business, User
    owner_client.post("/api/v1/suppliers", json={"name": "Owed", "opening_balance": "500"})
    with app.test_request_context():
        make_user(db.session.get(Business, shop["business_id"]), db.session.get(User, shop["owner_id"]),
                  "inv@a.test", "inventory")
    client = app.test_client()
    login(client, "inv@a.test")
    rows = client.get("/api/v1/suppliers").get_json()["items"]
    assert rows and "balance" not in rows[0] and "opening_balance" not in rows[0]
    assert client.get("/api/v1/suppliers?sort=balance").status_code == 400
    assert owner_client.get("/api/v1/suppliers").get_json()["items"][0]["balance"] == "500.00"
