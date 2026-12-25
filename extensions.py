"""Shared extension accessors (avoids importing app.py from modules)."""
from flask import current_app


def get_redis():
    return current_app.extensions["redis"]
