"""Server-side pagination, sorting, search and filtering for list endpoints.

Query string understood by every list endpoint:
    page        1-based page number (default 1)
    page_size   rows per page (default 20, max 100; max 1000 with export=true, used by the Excel export)
    sort        one of the endpoint's sortable keys
    order       asc | desc
    q           free-text search over the endpoint's searchable columns
    <filter>    endpoint-specific filters, e.g. is_active=true&role_id=3

Pairs with the frontend ServerTable component.
"""
from flask import current_app, request
from sqlalchemy import func, or_, select

from models import db

from .http import ValidationError


def _int_arg(name, default, minimum=1, maximum=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError(f"'{name}' must be a whole number", {name: "invalid"})
    if value < minimum:
        raise ValidationError(f"'{name}' must be at least {minimum}", {name: "too_small"})
    return min(value, maximum) if maximum else value


def parse_bool(raw, name):
    if raw is None or raw == "":
        return None
    value = str(raw).strip().lower()
    if value in ("1", "true", "yes"):
        return True
    if value in ("0", "false", "no"):
        return False
    raise ValidationError(f"'{name}' must be true or false", {name: "invalid"})


def paginate(stmt, *, sortable, default_sort, searchable=(), filters=None, serialize=lambda row: row,
             tiebreak=None, rows=False):
    """Apply search/filters/sort/pagination to a SELECT and return the list envelope.

    stmt        a SQLAlchemy select() already scoped to the current business
    sortable    {"name": Column, ...} — only these keys are accepted in ?sort=
    default_sort  key in sortable, optionally prefixed with "-" for descending
    searchable  columns matched (case-insensitive, contains) against ?q=
    filters     {"param": fn(stmt, raw_value) -> stmt}
    serialize   fn(model) -> dict
    tiebreak    column for a stable order (default: the selected entity's id)
    rows        pass whole result rows to serialize instead of the first entity
    """
    cfg = current_app.config
    page = _int_arg("page", 1)
    exporting = request.args.get("export") == "true"
    maximum = cfg.get("MAX_EXPORT_PAGE_SIZE", 1000) if exporting else cfg["MAX_PAGE_SIZE"]
    page_size = _int_arg("page_size", cfg["DEFAULT_PAGE_SIZE"], maximum=maximum)

    q = (request.args.get("q") or "").strip()
    if q and searchable:
        pattern = f"%{q}%"
        stmt = stmt.where(or_(*[col.ilike(pattern) for col in searchable]))

    for param, apply_filter in (filters or {}).items():
        raw = request.args.get(param)
        if raw not in (None, ""):
            stmt = apply_filter(stmt, raw)

    default_desc = default_sort.startswith("-")
    sort_key = request.args.get("sort") or default_sort.lstrip("-")
    if sort_key not in sortable:
        raise ValidationError(f"Cannot sort by '{sort_key}'", {"sort": f"allowed: {', '.join(sortable)}"})
    order = (request.args.get("order") or ("desc" if default_desc and not request.args.get("sort") else "asc")).lower()
    if order not in ("asc", "desc"):
        raise ValidationError("'order' must be asc or desc", {"order": "invalid"})

    total = db.session.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()

    column = sortable[sort_key]
    ordering = column.desc().nullslast() if order == "desc" else column.asc().nullsfirst()
    # Tie-break on primary key so pages are stable.
    if tiebreak is None:
        tiebreak = stmt.column_descriptions[0]["entity"].id
    tie_order = tiebreak.desc() if order == "desc" else tiebreak.asc()
    stmt = stmt.order_by(ordering, tie_order).limit(page_size).offset((page - 1) * page_size)

    result = db.session.execute(stmt)
    items = result.all() if rows else result.scalars().unique().all()
    return {"items": [serialize(item) for item in items], "page": page, "page_size": page_size, "total": total}
