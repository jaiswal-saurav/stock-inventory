from flask import current_app, jsonify
from sqlalchemy import text

from extensions import get_redis
from models import db
from utils.auth import require_permission
from utils.http import ok

from . import api_v1


@api_v1.get("/system/health")
def health():
    """Unauthenticated local health check used by the installer/updater. Reveals no data."""
    checks = {}
    try:
        db.session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        db.session.rollback()
        checks["database"] = "error"
    try:
        get_redis().ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"
    healthy = all(v == "ok" for v in checks.values())
    return jsonify(status="ok" if healthy else "degraded", checks=checks), 200 if healthy else 503


@api_v1.get("/system/version")
@require_permission("system.view")
def version():
    return ok({"version": current_app.config["APP_VERSION"], "environment": current_app.config["APP_ENV"]})
