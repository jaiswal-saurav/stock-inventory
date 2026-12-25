"""Response envelopes, API errors and request IDs.

Success (single object):   {"data": {...}}                       200 / 201
Success (list):            {"items": [...], "page", "page_size", "total"}
Error:                     {"error": {"code", "message", "details"}, "request_id"}
"""
import logging
import uuid

from flask import g, jsonify, request
from werkzeug.exceptions import HTTPException

log = logging.getLogger("stockinvoice")


class ApiError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message, details=None, code=None):
        super().__init__(message)
        self.message = message
        self.details = details or {}
        if code:
            self.code = code


class ValidationError(ApiError):
    status, code = 400, "validation_error"


class Unauthorized(ApiError):
    status, code = 401, "unauthenticated"


class Forbidden(ApiError):
    status, code = 403, "forbidden"


class NotFound(ApiError):
    status, code = 404, "not_found"


class Conflict(ApiError):
    status, code = 409, "conflict"


class Gone(ApiError):
    status, code = 410, "gone"


class BusinessRuleError(ApiError):
    status, code = 422, "business_rule"


class RateLimited(ApiError):
    status, code = 429, "rate_limited"


def ok(data=None, status=200):
    return jsonify(data=data), status


def created(data):
    return ok(data, 201)


def _error_response(status, code, message, details=None):
    body = {"error": {"code": code, "message": message, "details": details or {}},
            "request_id": getattr(g, "request_id", None)}
    return jsonify(body), status


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        try:
            record.request_id = getattr(g, "request_id", "-")
        except RuntimeError:  # outside a request
            record.request_id = "-"
        return True


def register_http_handlers(app):
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"))
    handler.addFilter(RequestIdFilter())
    log.handlers = [handler]
    log.setLevel(logging.INFO)
    log.propagate = False

    @app.before_request
    def assign_request_id():
        incoming = request.headers.get("X-Request-ID", "")
        g.request_id = incoming[:64] if incoming else uuid.uuid4().hex

    @app.after_request
    def expose_request_id(response):
        response.headers["X-Request-ID"] = getattr(g, "request_id", "")
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return _error_response(err.status, err.code, err.message, err.details)

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        code = (err.name or "error").lower().replace(" ", "_")
        return _error_response(err.code, code, err.description or err.name)

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        log.exception("Unhandled error on %s %s", request.method, request.path)
        from models import db
        db.session.rollback()
        return _error_response(500, "server_error", "Something went wrong. Please try again.")
