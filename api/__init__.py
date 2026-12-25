"""REST API v1. One module per area; routes stay thin and call services."""
from datetime import date

from flask import Blueprint

from utils.http import ValidationError

api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")


def int_filter(column, name):
    """List filter ?<name>=<id>."""
    def apply(stmt, raw):
        try:
            return stmt.where(column == int(raw))
        except ValueError:
            raise ValidationError(f"'{name}' must be a number", {name: "invalid"})
    return apply


def date_filter(column, name, op):
    """List filter ?<name>=YYYY-MM-DD with op '>=' or '<='."""
    def apply(stmt, raw):
        try:
            value = date.fromisoformat(raw)
        except ValueError:
            raise ValidationError(f"'{name}' must be a date (YYYY-MM-DD)", {name: "invalid"})
        return stmt.where(column >= value if op == ">=" else column <= value)
    return apply


from . import (  # noqa: E402,F401  (registers routes)
    agents, auth, bundles, business, cash, catalog, designs, dashboard, inventory, invoices, meta, parties, payment_methods, purchases,
    receivables, returns, roles, supplier_accounts, system,
    users,
)
