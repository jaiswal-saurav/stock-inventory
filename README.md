# Stock Inventory — Wholesale Saree Management System

Local / on-premise wholesale inventory, bundle QR, billing, payments and returns system.
Flask REST API + PostgreSQL + Redis, Vue 3 (Options API) + Quasar + Pinia + Tailwind frontend.

- Product spec and phase plan: [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)
- API reference: [docs/API.md](docs/API.md)

**Status:** Phase 1 (foundation) — sign-in, users, roles & permissions, business settings.

## Requirements

- Python 3.12+ (developed on 3.14), PostgreSQL 14+, Redis 6+
- Node 22+ and npm

## Backend setup

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then edit: SECRET_KEY, DATABASE_URL, REDIS_URL
createdb stock_inventory
flask --app app db upgrade      # create/upgrade tables
flask --app app create-business # first business + Owner account (prompts)
python app.py                   # http://127.0.0.1:5001
```

Development only: `flask --app app seed-dev` creates a demo business (`owner@example.com` / `admin@1234`).
It refuses to run when `APP_ENV=production`.

## Frontend setup

```bash
cd quasar-app
npm install
npx quasar dev                  # http://localhost:9000, proxies /api to 127.0.0.1:5001
# API_PROXY_TARGET=http://127.0.0.1:5055 npx quasar dev --port 9100   # point the UI at another backend
npx quasar build                # production build in quasar-app/dist/spa
```

Restart `quasar dev` after changing `quasar.config.js` or `tailwind.config.js`.

## Tests

```bash
createdb stock_inventory_test   # once
pytest                          # uses stock_inventory_test and Redis db 15
```

Tests rebuild the test database from the migrations each run and refuse to run against a
database whose name doesn't contain `test`.

## Environment variables (`.env`)

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `APP_ENV` | no | `development` | `development`, `test` or `production` |
| `SECRET_KEY` | **yes** | — | Signs session cookies. `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DATABASE_URL` | **yes** | — | e.g. `postgresql+psycopg2://USER@localhost:5432/stock_inventory` |
| `REDIS_URL` | no | `redis://localhost:6379/0` | Sessions and login rate limiting |
| `CORS_ORIGINS` | no | `http://localhost:9000` | Comma-separated origins allowed to call the API directly |
| `SESSION_COOKIE_SECURE` | no | `false` | `true` only when served over HTTPS |
| `REMEMBER_ME_DAYS` | no | `30` | Session length when "Remember me" is ticked |
| `LOGIN_MAX_ATTEMPTS` | no | `5` | Failed sign-ins (per IP + email) before lock |
| `LOGIN_LOCK_MINUTES` | no | `15` | Lock duration |

`.env` is never committed.

## CLI commands

| Command | Purpose |
|---|---|
| `flask --app app db upgrade` | Apply database migrations |
| `flask --app app db migrate -m "..."` | Generate a migration after changing models |
| `flask --app app create-business` | Create a business, its default roles and an Owner |
| `flask --app app sync-permissions` | Refresh the permission catalogue |
| `flask --app app seed-dev` | Demo data (development only) |

## Project layout

```
app.py            Flask entry point (config, extensions, blueprint registration)
config.py         Settings from environment variables
api/              /api/v1 routes, one module per area (thin; call services)
services/         Business rules (auth, users, roles, permissions, sequences, audit)
models/           SQLAlchemy models
utils/            Response envelopes, errors, list helper, validation, auth decorators
migrations/       Alembic migrations
tests/            pytest suite
quasar-app/       Frontend (Vue 3 Options API, Quasar, Pinia, Tailwind with tw- prefix)
docs/             Plan and API reference
```

## Password resets

Staff passwords are reset by the Owner or anyone with `users.manage` from **Users → ⋮ → Reset password**.
This works without internet. The reset signs the user out on all devices.
