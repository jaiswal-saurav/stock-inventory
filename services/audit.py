"""Write audit log entries for sensitive actions. Adds to the current transaction."""
from flask import g, has_request_context, request

from models import AuditLog, db


def record(action, *, entity_type=None, entity_id=None, details=None, business_id=None, user_id=None):
    entry = AuditLog(
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details or {},
        business_id=business_id if business_id is not None else getattr(g, "business_id", None),
        user_id=user_id if user_id is not None else getattr(getattr(g, "user", None), "id", None),
    )
    if has_request_context():
        entry.ip_address = request.remote_addr
        entry.request_id = getattr(g, "request_id", None)
    db.session.add(entry)
    return entry
