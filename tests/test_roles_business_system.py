from models import db
from services.permissions import ALL_CODES
from services.sequences import next_number

from .conftest import login


def test_default_roles_exist_with_expected_permissions(owner_client):
    roles = owner_client.get("/api/v1/roles?page_size=50").get_json()
    by_key = {r["system_key"]: r for r in roles["items"]}
    assert set(by_key) == {"owner", "manager", "billing", "inventory", "accounts"}
    assert by_key["owner"]["permission_count"] == len(ALL_CODES)
    assert by_key["owner"]["user_count"] == 1 and by_key["billing"]["user_count"] == 1


def test_roles_list_search_sort_and_filter(owner_client):
    assert [r["name"] for r in owner_client.get("/api/v1/roles?q=staff").get_json()["items"]] == \
        ["Accounts Staff", "Billing Staff", "Inventory Staff"]
    by_users = owner_client.get("/api/v1/roles?sort=user_count&order=desc").get_json()["items"]
    assert by_users[0]["user_count"] >= by_users[-1]["user_count"]
    owner_client.post("/api/v1/roles", json={"name": "Packer", "permissions": ["orders.view"]})
    custom = owner_client.get("/api/v1/roles?is_system=false").get_json()
    assert [r["name"] for r in custom["items"]] == ["Packer"]


def test_custom_role_lifecycle(owner_client):
    res = owner_client.post("/api/v1/roles", json={"name": "Packer", "permissions": ["orders.view", "bundles.view"]})
    assert res.status_code == 201
    role = res.get_json()["data"]
    assert role["permissions"] == ["bundles.view", "orders.view"]
    assert owner_client.post("/api/v1/roles", json={"name": "packer"}).status_code == 409
    upd = owner_client.patch(f"/api/v1/roles/{role['id']}", json={"permissions": ["orders.view"]})
    assert upd.get_json()["data"]["permissions"] == ["orders.view"]
    assert owner_client.patch(f"/api/v1/roles/{role['id']}", json={"permissions": ["made.up"]}).status_code == 400
    assert owner_client.delete(f"/api/v1/roles/{role['id']}").status_code == 200


def test_owner_role_is_locked_and_builtin_roles_cannot_be_deleted(owner_client):
    roles = {r["system_key"]: r for r in owner_client.get("/api/v1/roles").get_json()["items"]}
    owner_id = roles["owner"]["id"]
    assert owner_client.patch(f"/api/v1/roles/{owner_id}", json={"permissions": []}).status_code == 422
    assert owner_client.delete(f"/api/v1/roles/{roles['manager']['id']}").status_code == 422


def test_permission_catalogue_grouped_by_module(owner_client):
    groups = owner_client.get("/api/v1/permissions").get_json()["data"]
    codes = [p["code"] for g in groups for p in g["permissions"]]
    assert sorted(codes) == sorted(ALL_CODES)


def test_business_settings_read_update_and_validation(owner_client):
    data = owner_client.get("/api/v1/business/settings").get_json()["data"]
    assert data["name"] == "Shop A" and data["currency"] == "INR" and data["timezone"] == "Asia/Kolkata"

    bad = owner_client.put("/api/v1/business/settings",
                           json={"name": "Shop A", "gstin": "123", "pincode": "12", "timezone": "Mars/Base"})
    assert bad.status_code == 400
    assert set(bad.get_json()["error"]["details"]) == {"gstin", "pincode", "timezone"}

    good = owner_client.put("/api/v1/business/settings",
                            json={"name": "Shop A Sarees", "gstin": "24aaacb1234c1z5", "pincode": "395003",
                                  "invoice_prefix": "SA/INV/"})
    assert good.status_code == 200
    saved = good.get_json()["data"]
    assert saved["gstin"] == "24AAACB1234C1Z5" and saved["invoice_prefix"] == "SA/INV/"


def test_document_numbers_are_sequential_per_business(app, shop):
    with app.test_request_context():
        from .conftest import make_business
        other, _ = make_business("Shop B", "owner@b.test")
        a1 = next_number(shop["business_id"], "invoice")
        a2 = next_number(shop["business_id"], "invoice")
        b1 = next_number(other.id, "invoice")
        r1 = next_number(shop["business_id"], "receipt")
        db.session.commit()
    assert (a1, a2, b1, r1) == ("INV-00001", "INV-00002", "INV-00001", "RCT-00001")


def test_health_is_public_and_version_needs_permission(client, shop):
    health = client.get("/api/v1/system/health")
    assert health.status_code == 200 and health.get_json()["checks"] == {"database": "ok", "redis": "ok"}
    login(client, "billing@a.test")
    assert client.get("/api/v1/system/version").status_code == 403
    client.post("/api/v1/auth/logout")
    login(client, "owner@a.test")
    assert client.get("/api/v1/system/version").get_json()["data"]["version"] == "0.1.0"


def test_unknown_api_route_returns_json_404(client):
    res = client.get("/api/v1/nope")
    assert res.status_code == 404 and res.get_json()["error"]["code"] == "not_found"


def test_document_numbers_never_repeat_under_concurrency(app, shop):
    """Several 'cashiers' taking invoice numbers at the same time must never get duplicates."""
    import threading

    with app.app_context():  # create the sequence row first
        next_number(shop["business_id"], "invoice")
        db.session.commit()
        db.session.remove()

    results, errors = [], []

    def worker():
        with app.app_context():
            try:
                for _ in range(10):
                    results.append(next_number(shop["business_id"], "invoice"))
                    db.session.commit()
            except Exception as exc:  # pragma: no cover - surfaced by the assert below
                errors.append(exc)
            finally:
                db.session.remove()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert len(results) == 40 and len(set(results)) == 40
    assert sorted(results) == [f"INV-{n:05d}" for n in range(2, 42)]
