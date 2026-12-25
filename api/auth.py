from flask import g, session

from services import audit
from services.auth_service import authenticate
from services.user_service import serialize_user
from utils.auth import end_session, load_current_user, login_required, start_session
from utils.http import ok
from utils.validation import Validator, json_body

from . import api_v1


def _me_payload(user):
    data = serialize_user(user)
    data["permissions"] = user.permission_codes
    data["is_owner"] = user.is_owner
    data["business"] = {"id": user.business.id, "name": user.business.name, "state_code": user.business.state_code,
                        # Billing screens show the staff discount limit before the server enforces it.
                        "max_staff_discount_percent": user.business.settings.max_staff_discount_percent}
    return data


@api_v1.post("/auth/login")
def login():
    body = json_body()
    data = Validator(body).email("email", required=True).string("password", required=True).validate()
    remember = bool(body.get("remember_me"))
    user = authenticate(data["email"], body["password"])
    start_session(user, remember=remember)
    return ok(_me_payload(user))


@api_v1.post("/auth/logout")
def logout():
    user = load_current_user()
    if user is not None:
        from models import db
        audit.record("auth.logout", entity_type="user", entity_id=user.id,
                     business_id=user.business_id, user_id=user.id)
        db.session.commit()
    end_session()
    return ok({"signed_out": True})


@api_v1.get("/auth/me")
@login_required
def me():
    return ok(_me_payload(g.user))


@api_v1.post("/auth/refresh")
@login_required
def refresh():
    """Extend the session (sliding expiry) and return the fresh user/permissions."""
    session.modified = True
    return ok(_me_payload(g.user))
