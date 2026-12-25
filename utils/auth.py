"""Authentication and server-side permission checks.

Every protected endpoint uses @login_required or @require_permission(...).
Both set:
    g.user          the signed-in User
    g.business_id   the user's business; services must scope every query with it
Permissions are read from the database on each request, so role changes apply immediately.
"""
from functools import wraps

from flask import g, session

from models import User, db

from .http import Forbidden, Unauthorized


def start_session(user, remember=False):
    session.clear()
    session["user_id"] = user.id
    session["business_id"] = user.business_id
    session["session_version"] = user.session_version
    session.permanent = bool(remember)


def end_session():
    session.clear()


def load_current_user():
    """Return the signed-in user, or None. Clears stale sessions."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = db.session.get(User, user_id)
    if (
        user is None
        or not user.is_active
        or not user.business.is_active
        or user.business_id != session.get("business_id")
        or user.session_version != session.get("session_version")
    ):
        session.clear()
        return None
    return user


def _authenticate():
    user = load_current_user()
    if user is None:
        raise Unauthorized("Please sign in to continue.")
    g.user = user
    g.business_id = user.business_id
    g.permissions = set(user.permission_codes)
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        _authenticate()
        return fn(*args, **kwargs)

    return wrapper


def has_permission(code):
    return code in getattr(g, "permissions", set())


def require_permission(*codes):
    """Allow the request if the user has ANY of the given permission codes."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            _authenticate()
            if not any(code in g.permissions for code in codes):
                raise Forbidden("You don't have permission to do this.", {"required": list(codes)})
            return fn(*args, **kwargs)

        return wrapper

    return decorator
