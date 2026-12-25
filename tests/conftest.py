"""Test setup: separate database + Redis db, schema built by running the real migrations."""
import os
import tempfile

os.environ.update({
    "APP_ENV": "test",
    "SECRET_KEY": "test-secret-key",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL",
                                   "postgresql+psycopg2://localhost:5432/stock_inventory_test"),
    "REDIS_URL": os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15"),
    "LOGIN_MAX_ATTEMPTS": "5",
})

import pytest  # noqa: E402
from flask_migrate import upgrade  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import app as flask_app  # noqa: E402
from models import Role, db  # noqa: E402
from services.business_service import create_business  # noqa: E402
from services.user_service import create_user  # noqa: E402

PASSWORD = "Secret#123"


@pytest.fixture(scope="session")
def app():
    assert "test" in flask_app.config["SQLALCHEMY_DATABASE_URI"], "refusing to run tests on a non-test database"
    flask_app.config["UPLOAD_FOLDER"] = tempfile.mkdtemp(prefix="si-test-uploads-")
    with flask_app.app_context():
        db.session.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        db.session.commit()
        upgrade(directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations"))
    yield flask_app


@pytest.fixture(autouse=True)
def clean_state(app):
    # Clean up in a short-lived context and release it, so every test request gets its
    # own app context and database session, exactly as in production.
    with app.app_context():
        tables = [t for t in db.metadata.sorted_tables if t.name != "permissions"]
        db.session.execute(text("TRUNCATE " + ", ".join(t.name for t in tables) + " RESTART IDENTITY CASCADE"))
        db.session.commit()
        app.extensions["redis"].flushdb()
        db.session.remove()
    yield


@pytest.fixture
def client(app):
    return app.test_client()


def make_business(name="Shop A", email="owner@a.test"):
    business, owner = create_business(name=name, owner_email=email, owner_password=PASSWORD,
                                      owner_first_name="Owner", owner_last_name=name)
    db.session.commit()
    return business, owner


def make_user(business, owner, email, role_key, **extra):
    role = db.session.execute(db.select(Role).where(Role.business_id == business.id,
                                                    Role.system_key == role_key)).scalar_one()
    data = {"email": email, "first_name": extra.pop("first_name", "Staff"), "password": PASSWORD,
            "role_ids": [role.id], **extra}
    return create_user(business.id, owner, data)


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


@pytest.fixture
def shop(app):
    """Business A with an owner and a billing staff user."""
    with app.test_request_context():
        business, owner = make_business()
        billing = make_user(business, owner, "billing@a.test", "billing", first_name="Bina")
        return {"business_id": business.id, "owner_id": owner.id, "billing_id": billing.id}


@pytest.fixture
def owner_client(client, shop):
    assert login(client, "owner@a.test").status_code == 200
    return client


def set_business_state(app, business_id, state_code="24"):
    with app.app_context():
        from models import Business
        db.session.get(Business, business_id).state_code = state_code
        db.session.commit()


@pytest.fixture
def gst_shop(app, shop):
    """Shop A registered in Gujarat (state code 24)."""
    set_business_state(app, shop["business_id"], "24")
    return shop
