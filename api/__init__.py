"""REST API v1. One module per area; routes stay thin and call services."""
from flask import Blueprint

api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")

from . import auth, business, roles, system, users  # noqa: E402,F401  (registers routes)
