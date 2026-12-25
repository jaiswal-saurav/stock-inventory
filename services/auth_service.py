"""Sign-in with brute-force protection."""
from flask import current_app, request

from extensions import get_redis
from models import User, db, utcnow
from utils.http import RateLimited, Unauthorized

from . import audit
from .passwords import hash_password, needs_rehash, verify_password

# Used to spend the same time on unknown emails as on wrong passwords.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def _lock_key(email):
    return f"si:login_fail:{request.remote_addr}:{email}"


def authenticate(email, password):
    """Return the user for valid credentials, otherwise raise. Counts failures per IP+email."""
    cfg = current_app.config
    redis = get_redis()
    key = _lock_key(email)
    failures = int(redis.get(key) or 0)
    if failures >= cfg["LOGIN_MAX_ATTEMPTS"]:
        minutes = max(1, (redis.ttl(key) + 59) // 60)
        raise RateLimited(f"Too many failed attempts. Try again in {minutes} minute(s).")

    user = db.session.execute(db.select(User).where(User.email == email)).scalar_one_or_none()
    valid = verify_password(user.password_hash if user else _DUMMY_HASH, password)

    if not valid or user is None or not user.is_active or not user.business.is_active:
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, cfg["LOGIN_LOCK_MINUTES"] * 60)
        pipe.execute()
        if user is not None:
            audit.record("auth.login_failed", entity_type="user", entity_id=user.id,
                         business_id=user.business_id, user_id=user.id)
            db.session.commit()
        if user is not None and valid and not user.is_active:
            raise Unauthorized("This account is deactivated. Contact your administrator.", code="account_inactive")
        raise Unauthorized("Incorrect email or password.", code="invalid_credentials")

    redis.delete(key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()
    audit.record("auth.login", entity_type="user", entity_id=user.id, business_id=user.business_id, user_id=user.id)
    db.session.commit()
    return user
