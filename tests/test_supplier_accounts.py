"""Supplier payments and the supplier ledger."""
from models import SupplierPayment, db

from .conftest import login


def _supplier(client, opening="10000"):
    return client.post("/api/v1/suppliers", json={"name": "Surat Silk Mills", "state_code": "24",
                                                  "opening_balance": opening, "opening_date": "2026-12-01"}
                       ).get_json()["data"]


def _cash(client):
    return client.get("/api/v1/payment-methods").get_json()["items"][0]["id"]


def test_payment_reduces_balance_and_is_idempotent(app, owner_client):
    s = _supplier(owner_client)
    body = {"supplier_id": s["id"], "payment_method_id": _cash(owner_client), "amount": "2500.50",
            "payment_date": "2026-12-24", "reference_no": "CHQ-1"}
    h = {"Idempotency-Key": "pay-1"}
    first = owner_client.post("/api/v1/supplier-payments", json=body, headers=h)
    second = owner_client.post("/api/v1/supplier-payments", json=body, headers=h)
    assert first.status_code == second.status_code == 201
    assert first.get_json() == second.get_json() and first.get_json()["data"]["number"] == "SP-00001"
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(SupplierPayment.id))).scalar_one() == 1

    changed = owner_client.post("/api/v1/supplier-payments", json={**body, "amount": "1"}, headers=h)
    assert changed.status_code == 409 and changed.get_json()["error"]["code"] == "idempotency_mismatch"

    summary = owner_client.get(f"/api/v1/suppliers/{s['id']}/summary").get_json()["data"]
    assert summary == {"opening": "10000.00", "purchased": "0.00", "paid": "2500.50", "returned": "0.00",
                       "balance": "7499.50", "advance": "0.00", "open_bills": 1, "oldest_open_bill_date": "2026-12-01"}


def test_payment_validation(owner_client):
    s = _supplier(owner_client)
    cash = _cash(owner_client)
    for amount in ("0", "-5", "10.001", "abc"):
        res = owner_client.post("/api/v1/supplier-payments",
                                json={"supplier_id": s["id"], "payment_method_id": cash, "amount": amount})
        assert res.status_code == 400, amount
    future = owner_client.post("/api/v1/supplier-payments", json={
        "supplier_id": s["id"], "payment_method_id": cash, "amount": "1", "payment_date": "2999-01-01"})
    assert future.status_code == 400
    owner_client.patch(f"/api/v1/payment-methods/{cash}", json={"is_active": False})
    inactive = owner_client.post("/api/v1/supplier-payments",
                                 json={"supplier_id": s["id"], "payment_method_id": cash, "amount": "1"})
    assert inactive.status_code == 400


def test_reverse_payment_restores_balance(owner_client):
    s = _supplier(owner_client)
    pay = owner_client.post("/api/v1/supplier-payments", json={
        "supplier_id": s["id"], "payment_method_id": _cash(owner_client), "amount": "4000"}).get_json()["data"]
    assert owner_client.post(f"/api/v1/supplier-payments/{pay['id']}/reverse", json={}).status_code == 400
    res = owner_client.post(f"/api/v1/supplier-payments/{pay['id']}/reverse", json={"reason": "Entered twice"})
    assert res.status_code == 200 and res.get_json()["data"]["status"] == "reversed"
    again = owner_client.post(f"/api/v1/supplier-payments/{pay['id']}/reverse", json={"reason": "x"})
    assert again.status_code == 409
    summary = owner_client.get(f"/api/v1/suppliers/{s['id']}/summary").get_json()["data"]
    assert summary["paid"] == "0.00" and summary["balance"] == "10000.00"
    assert owner_client.get("/api/v1/supplier-payments?status=reversed").get_json()["total"] == 1


def test_ledger_running_balance_across_pages(owner_client):
    s = _supplier(owner_client, opening="1000")
    cash = _cash(owner_client)
    for i, amount in enumerate(("100", "200", "300")):
        owner_client.post("/api/v1/supplier-payments", json={
            "supplier_id": s["id"], "payment_method_id": cash, "amount": amount, "payment_date": f"2026-12-1{i}"})
    # Oldest first, two per page: running balance must continue across the page break.
    p1 = owner_client.get(f"/api/v1/suppliers/{s['id']}/ledger?sort=entry_date&order=asc&page_size=2").get_json()
    p2 = owner_client.get(f"/api/v1/suppliers/{s['id']}/ledger?sort=entry_date&order=asc&page_size=2&page=2").get_json()
    balances = [r["running_balance"] for r in p1["items"] + p2["items"]]
    assert p1["total"] == 4
    assert balances[1:] == ["900.00", "700.00", "400.00"]
    assert owner_client.get(f"/api/v1/suppliers/{s['id']}/ledger?entry_type=payment").get_json()["total"] == 3


def test_supplier_account_permissions(owner_client, client, shop):
    s = _supplier(owner_client)
    login(client, "billing@a.test")
    assert client.get(f"/api/v1/suppliers/{s['id']}/ledger").status_code == 403
    assert client.post("/api/v1/supplier-payments", json={}).status_code == 403
