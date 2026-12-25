"""Idempotent, single-transaction endpoints for operations that move stock or money.

    @api_v1.post("/purchases/<int:pid>/post")
    @require_permission("purchases.receive")
    @atomic_idempotent
    def post_purchase(pid): ...

The wrapped view must NOT commit; it flushes and returns (body, status). This decorator
commits once, together with the stored response. If the request carries an
`Idempotency-Key` header:
  * the first request runs and its response is saved in the same transaction;
  * a repeat with the same key and body gets the saved response (nothing runs twice);
  * a repeat with the same key but a different body gets 409;
  * two simultaneous requests with one key: the second waits on the unique index, then
    returns the first one's saved response.
"""
import hashlib
from functools import wraps

from flask import g, jsonify, request
from sqlalchemy.exc import IntegrityError

from models import IdempotencyKey, db

from .http import ApiError, Conflict, ValidationError

MAX_KEY_LENGTH = 100


def _request_hash():
    digest = hashlib.sha256()
    digest.update(request.method.encode())
    digest.update(request.path.encode())
    digest.update(request.get_data() or b"")
    return digest.hexdigest()


def _replay(existing, request_hash):
    if existing.request_hash != request_hash:
        raise Conflict("This idempotency key was already used for a different request.",
                       code="idempotency_mismatch")
    response = jsonify(existing.response)
    response.status_code = existing.status_code
    response.headers["Idempotent-Replay"] = "true"
    return response


def _find(key):
    return db.session.execute(
        db.select(IdempotencyKey).where(IdempotencyKey.business_id == g.business_id, IdempotencyKey.key == key)
    ).scalar_one_or_none()


def atomic_idempotent(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        key = (request.headers.get("Idempotency-Key") or "").strip()
        if len(key) > MAX_KEY_LENGTH:
            raise ValidationError("Idempotency-Key is too long.")
        if not key:
            try:
                result = view(*args, **kwargs)
                db.session.commit()
                return result
            except Exception:
                db.session.rollback()
                raise

        request_hash = _request_hash()
        existing = _find(key)
        if existing:
            return _replay(existing, request_hash)

        try:
            body, status = view(*args, **kwargs)
            db.session.add(IdempotencyKey(
                business_id=g.business_id, user_id=g.user.id, key=key, endpoint=request.path[:200],
                request_hash=request_hash, status_code=status, response=body.get_json()))
            db.session.commit()
            return body, status
        except IntegrityError as err:
            db.session.rollback()
            if "uq_idempotency_keys_business_id_key" not in str(err.orig):
                raise
            # A concurrent request with the same key committed first: return its result.
            existing = _find(key)
            if existing is None:
                raise
            return _replay(existing, request_hash)
        except ApiError:
            # e.g. "already posted" because a concurrent twin with this key won the row lock.
            db.session.rollback()
            existing = _find(key)
            if existing:
                return _replay(existing, request_hash)
            raise
        except Exception:
            db.session.rollback()
            raise

    return wrapper
