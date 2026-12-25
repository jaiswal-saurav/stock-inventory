"""Permissions and business scoping enforced by the API itself (spec §14)."""
from models import Role, db

from .conftest import PASSWORD, login, make_business, make_user


def test_billing_staff_cannot_manage_users_or_settings(client, shop):
    login(client, "billing@a.test")
    assert client.get("/api/v1/users").status_code == 403
    assert client.post("/api/v1/users", json={}).status_code == 403
    assert client.put("/api/v1/business/settings", json={"name": "X"}).status_code == 403
    assert client.get("/api/v1/roles/1").status_code == 403
    res = client.get("/api/v1/users")
    assert res.get_json()["error"]["code"] == "forbidden"


def test_protected_endpoints_require_login(client, shop):
    for method, url in [("get", "/api/v1/users"), ("get", "/api/v1/roles"), ("get", "/api/v1/business/settings"),
                        ("post", "/api/v1/users"), ("get", "/api/v1/system/version")]:
        assert getattr(client, method)(url).status_code == 401, url


def test_role_permission_change_applies_immediately(app, client, shop):
    login(client, "billing@a.test")
    assert client.get("/api/v1/users").status_code == 403
    with app.app_context():
        from services.permissions import permissions_by_code
        role = db.session.execute(db.select(Role).where(Role.system_key == "billing")).scalar_one()
        role.permissions = role.permissions + permissions_by_code(["users.view"])
        db.session.commit()
    assert client.get("/api/v1/users").status_code == 200


def test_users_of_another_business_are_invisible(app, client, shop):
    with app.test_request_context():
        other, other_owner = make_business("Shop B", "owner@b.test")
        intruder = make_user(other, other_owner, "staff@b.test", "owner")
        intruder_id = intruder.id
    login(client, "owner@a.test")
    listing = client.get("/api/v1/users?page_size=100").get_json()
    emails = {u["email"] for u in listing["items"]}
    assert "owner@b.test" not in emails and "staff@b.test" not in emails
    assert client.get(f"/api/v1/users/{intruder_id}").status_code == 404
    assert client.patch(f"/api/v1/users/{intruder_id}", json={"is_active": False}).status_code == 404
    assert client.post(f"/api/v1/users/{intruder_id}/reset-password",
                       json={"new_password": "Hacked#123"}).status_code == 404
    # The other business's user still signs in with their own password.
    client.post("/api/v1/auth/logout")
    assert login(client, "staff@b.test", PASSWORD).status_code == 200


def test_roles_of_another_business_cannot_be_assigned(app, client, shop):
    with app.test_request_context():
        other, _ = make_business("Shop B", "owner@b.test")
        foreign_role_id = db.session.execute(
            db.select(Role.id).where(Role.business_id == other.id, Role.system_key == "owner")).scalar_one()
    login(client, "owner@a.test")
    res = client.post("/api/v1/users", json={"email": "x@a.test", "first_name": "X", "password": PASSWORD,
                                             "role_ids": [foreign_role_id]})
    assert res.status_code == 400
    assert client.get(f"/api/v1/roles/{foreign_role_id}").status_code == 404
