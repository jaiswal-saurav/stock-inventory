from models import AuditLog, User, db
from services.passwords import verify_password

from .conftest import PASSWORD, login


def test_login_returns_user_permissions_and_business(client, shop):
    res = login(client, "owner@a.test")
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["email"] == "owner@a.test"
    assert data["is_owner"] is True
    assert "users.manage" in data["permissions"]
    assert data["business"]["name"] == "Shop A"


def test_login_email_is_case_insensitive(client, shop):
    assert login(client, "OWNER@A.TEST").status_code == 200


def test_wrong_password_is_401_with_generic_message(client, shop):
    res = login(client, "owner@a.test", "wrong-password")
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "invalid_credentials"
    unknown = login(client, "nobody@a.test", "wrong-password")
    assert unknown.status_code == 401
    assert unknown.get_json()["error"]["message"] == res.get_json()["error"]["message"]


def test_login_validation_errors(client):
    res = client.post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert res.status_code == 400
    details = res.get_json()["error"]["details"]
    assert "email" in details and "password" in details


def test_login_is_rate_limited_after_repeated_failures(client, shop):
    for _ in range(5):
        assert login(client, "owner@a.test", "bad-password").status_code == 401
    res = login(client, "owner@a.test")  # correct password, but locked
    assert res.status_code == 429


def test_me_requires_session_and_logout_ends_it(client, shop):
    assert client.get("/api/v1/auth/me").status_code == 401
    login(client, "owner@a.test")
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_passwords_are_hashed_with_argon2id(app, shop):
    with app.app_context():
        user = db.session.get(User, shop["owner_id"])
        assert user.password_hash.startswith("$argon2id$")
        assert verify_password(user.password_hash, PASSWORD)


def test_deactivated_user_cannot_login(app, client, shop):
    with app.app_context():
        db.session.get(User, shop["billing_id"]).is_active = False
        db.session.commit()
    res = login(client, "billing@a.test")
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "account_inactive"


def test_login_and_failures_are_audited(app, client, shop):
    login(client, "owner@a.test", "bad-password")
    login(client, "owner@a.test")
    with app.app_context():
        actions = [a.action for a in db.session.execute(db.select(AuditLog).order_by(AuditLog.id)).scalars()]
    assert "auth.login_failed" in actions and "auth.login" in actions


def test_request_id_is_echoed(client):
    res = client.get("/api/v1/system/health", headers={"X-Request-ID": "abc123"})
    assert res.headers["X-Request-ID"] == "abc123"
