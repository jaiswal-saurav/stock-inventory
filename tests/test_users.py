from models import Role, db

from .conftest import PASSWORD, login, make_user


def _role_id(app, key):
    with app.app_context():
        return db.session.execute(db.select(Role.id).where(Role.business_id == 1, Role.system_key == key)).scalar_one()


def _seed_many(app, shop, count=25):
    with app.test_request_context():
        from models import Business, User
        business = db.session.get(Business, shop["business_id"])
        owner = db.session.get(User, shop["owner_id"])
        for i in range(count):
            make_user(business, owner, f"staff{i:02d}@a.test", "inventory" if i % 2 else "billing",
                      first_name=f"Staff{i:02d}", is_active=(i % 5 != 0))


def test_list_is_paginated_on_the_server(app, owner_client, shop):
    _seed_many(app, shop)  # 25 + owner + billing = 27 users
    first = owner_client.get("/api/v1/users?page=1&page_size=10").get_json()
    assert first["total"] == 27 and first["page"] == 1 and first["page_size"] == 10
    assert len(first["items"]) == 10
    last = owner_client.get("/api/v1/users?page=3&page_size=10").get_json()
    assert len(last["items"]) == 7
    ids = {u["id"] for u in first["items"]} & {u["id"] for u in last["items"]}
    assert not ids, "pages must not overlap"


def test_page_size_is_capped(app, owner_client, shop):
    _seed_many(app, shop, 5)
    res = owner_client.get("/api/v1/users?page_size=5000").get_json()
    assert res["page_size"] == 100


def test_search_filters_and_sorting(app, owner_client, shop):
    _seed_many(app, shop)
    found = owner_client.get("/api/v1/users?q=staff07").get_json()
    assert [u["email"] for u in found["items"]] == ["staff07@a.test"]

    inactive = owner_client.get("/api/v1/users?is_active=false&page_size=100").get_json()
    assert inactive["total"] == 5 and all(not u["is_active"] for u in inactive["items"])

    inv_role = _role_id(app, "inventory")
    by_role = owner_client.get(f"/api/v1/users?role_id={inv_role}&page_size=100").get_json()
    assert by_role["total"] == 12
    assert all(any(r["system_key"] == "inventory" for r in u["roles"]) for u in by_role["items"])

    desc = owner_client.get("/api/v1/users?sort=email&order=desc&page_size=3").get_json()
    emails = [u["email"] for u in desc["items"]]
    assert emails == sorted(emails, reverse=True)


def test_bad_list_parameters_are_rejected(owner_client):
    assert owner_client.get("/api/v1/users?sort=password_hash").status_code == 400
    assert owner_client.get("/api/v1/users?page=0").status_code == 400
    assert owner_client.get("/api/v1/users?is_active=maybe").status_code == 400


def test_create_user_validates_and_rejects_duplicates(app, owner_client):
    role_id = _role_id(app, "billing")
    bad = owner_client.post("/api/v1/users", json={"email": "bad", "first_name": "", "password": "short",
                                                   "role_ids": [role_id]})
    assert bad.status_code == 400
    assert set(bad.get_json()["error"]["details"]) >= {"email", "first_name", "password"}

    payload = {"email": "New@A.test", "first_name": "Nita", "password": PASSWORD, "role_ids": [role_id]}
    created = owner_client.post("/api/v1/users", json=payload)
    assert created.status_code == 201
    assert created.get_json()["data"]["email"] == "new@a.test"
    assert owner_client.post("/api/v1/users", json=payload).status_code == 409


def test_admin_reset_password_signs_user_out(app, client, shop):
    from app import app as flask_app
    staff = flask_app.test_client()
    assert login(staff, "billing@a.test").status_code == 200
    assert staff.get("/api/v1/auth/me").status_code == 200

    login(client, "owner@a.test")
    res = client.post(f"/api/v1/users/{shop['billing_id']}/reset-password", json={"new_password": "NewPass#456"})
    assert res.status_code == 200

    assert staff.get("/api/v1/auth/me").status_code == 401  # old session is gone
    assert login(staff, "billing@a.test").status_code == 401
    assert login(staff, "billing@a.test", "NewPass#456").status_code == 200


def test_deactivating_user_ends_their_session(app, client, shop):
    from app import app as flask_app
    staff = flask_app.test_client()
    login(staff, "billing@a.test")
    login(client, "owner@a.test")
    assert client.patch(f"/api/v1/users/{shop['billing_id']}", json={"is_active": False}).status_code == 200
    assert staff.get("/api/v1/auth/me").status_code == 401


def test_owner_cannot_deactivate_self_and_last_owner_is_protected(app, owner_client, shop):
    res = owner_client.patch(f"/api/v1/users/{shop['owner_id']}", json={"is_active": False})
    assert res.status_code == 422
    billing_role = _role_id(app, "billing")
    res = owner_client.patch(f"/api/v1/users/{shop['owner_id']}", json={"role_ids": [billing_role]})
    assert res.status_code == 422
    assert "Owner" in res.get_json()["error"]["message"]


def test_update_user_roles_and_details(app, owner_client, shop):
    inv = _role_id(app, "inventory")
    res = owner_client.patch(f"/api/v1/users/{shop['billing_id']}",
                             json={"first_name": "Bina", "last_name": "Shah", "role_ids": [inv]})
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["full_name"] == "Bina Shah" and [r["system_key"] for r in data["roles"]] == ["inventory"]


def test_user_stats(app, owner_client, shop):
    _seed_many(app, shop, 5)
    stats = owner_client.get("/api/v1/users/stats").get_json()["data"]
    assert stats == {"total": 7, "active": 6, "inactive": 1, "roles": 5}
