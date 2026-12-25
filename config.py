"""Application configuration.

All installation-specific values (database, Redis, secret key, allowed origins) come
from environment variables, normally set in a `.env` file next to this one.
`.env` is never committed; copy `.env.example` to `.env` and fill it in.
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(f"Missing required environment variable: {name} (see .env.example)")
    return value


def _env_bool(name, default=False):
    return str(os.environ.get(name, default)).strip().lower() in ("1", "true", "yes", "on")


def _env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def _read_version():
    try:
        with open(os.path.join(BASE_DIR, "VERSION")) as fh:
            return fh.read().strip()
    except OSError:
        return "0.0.0"


class Config:
    APP_ENV = _env("APP_ENV", "development")  # development | test | production
    APP_VERSION = _read_version()

    SECRET_KEY = _env("SECRET_KEY", required=True)

    # Database
    SQLALCHEMY_DATABASE_URI = _env("DATABASE_URL", required=True)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Redis (sessions + login rate limiting)
    REDIS_URL = _env("REDIS_URL", "redis://localhost:6379/0")

    # Sessions (Flask-Session on Redis). Non-permanent by default; "Remember me" makes it permanent.
    SESSION_TYPE = "redis"
    SESSION_PERMANENT = False
    SESSION_KEY_PREFIX = "si:session:"
    SESSION_COOKIE_NAME = "si_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", False)  # True only behind HTTPS
    PERMANENT_SESSION_LIFETIME = timedelta(days=int(_env("REMEMBER_ME_DAYS", "30")))

    # Login protection
    LOGIN_MAX_ATTEMPTS = int(_env("LOGIN_MAX_ATTEMPTS", "5"))
    LOGIN_LOCK_MINUTES = int(_env("LOGIN_LOCK_MINUTES", "15"))

    # Browser origins allowed to call the API directly (dev server). In production
    # Nginx serves the frontend and API from the same origin, so this can stay empty.
    CORS_ORIGINS = _env_list("CORS_ORIGINS", "http://localhost:9000")

    # Lists
    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100

    JSON_SORT_KEYS = False
