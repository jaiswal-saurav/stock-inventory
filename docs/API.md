# API reference (v1)

Base path `/api/v1`. JSON in and out. Authentication is a cookie session (`si_session`) set by
`POST /auth/login`; browsers send it automatically. Every business-scoped endpoint uses the
signed-in user's business; clients never send `business_id`.

## Conventions

**Success, single object** — `200` / `201`
```json
{ "data": { ... } }
```

**Success, list**
```json
{ "items": [ ... ], "page": 1, "page_size": 20, "total": 57 }
```

**Error**
```json
{ "error": { "code": "validation_error", "message": "Please correct the highlighted fields",
             "details": { "email": "Enter a valid email address" } },
  "request_id": "4f1c..." }
```

| Status | `code` | When |
|---|---|---|
| 400 | `validation_error` | Bad input; `details` maps field → message |
| 401 | `unauthenticated`, `invalid_credentials`, `account_inactive` | Not signed in / bad sign-in |
| 403 | `forbidden` | Signed in but missing the permission; `details.required` lists it |
| 404 | `not_found` | Missing, or belongs to another business |
| 409 | `conflict` | Duplicate (e.g. email, role name) |
| 422 | `business_rule` | Allowed input, but breaks a rule (e.g. removing the last Owner) |
| 429 | `rate_limited` | Too many failed sign-ins |
| 500 | `server_error` | Unexpected; quote `request_id` when reporting |

**Request IDs** — send `X-Request-ID` (optional); the response echoes it (or a generated one) in the
`X-Request-ID` header and in error bodies. Server log lines include it.

**List parameters** (all list endpoints)

| Param | Meaning |
|---|---|
| `page` | 1-based page (default 1) |
| `page_size` | rows per page (default 20, max 100) |
| `sort` | one of the endpoint's sortable keys |
| `order` | `asc` or `desc` |
| `q` | case-insensitive search over the endpoint's search fields |
| others | endpoint filters (below) |

**Money** is returned as a string (exact decimal). **Timestamps** are ISO-8601 in UTC.

**Idempotency** — from Phase 5, invoice confirmation, payments, return approval and settlement
require an `Idempotency-Key` header (the frontend helper `withIdempotency()` adds one).

## Endpoints

### Auth

| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | `/auth/login` | public | Body `{email, password, remember_me}`. Returns the current user (as `/auth/me`). 5 failures per IP+email lock for 15 min. |
| POST | `/auth/logout` | public | Ends the session. |
| GET | `/auth/me` | signed in | User, `roles`, `permissions` (codes), `is_owner`, `business {id, name}`. |
| POST | `/auth/refresh` | signed in | Extends the session; returns `/auth/me`. |

### Users

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/users` | `users.view` | Sort: `name`, `email`, `last_login_at`, `created_at`, `is_active`. Search: name, email, phone. Filters: `is_active=true|false`, `role_id`. |
| GET | `/users/stats` | `users.view` | `{total, active, inactive, roles}` |
| POST | `/users` | `users.manage` | `{email, first_name, last_name?, phone?, password, role_ids[], is_active?}` |
| GET | `/users/{id}` | `users.view` | |
| PATCH | `/users/{id}` | `users.manage` | Any of `{first_name, last_name, phone, role_ids, is_active}`. Can't deactivate yourself; the business must keep one active Owner. Deactivation signs the user out. |
| POST | `/users/{id}/reset-password` | `users.manage` | `{new_password}` (min 8). Signs the user out everywhere. |

### Roles & permissions

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/permissions` | `roles.view` | Catalogue grouped by module. |
| GET | `/roles` | `roles.view` or `users.view` | Sort: `name`, `created_at`, `user_count`. Search: name, description. Filter: `is_system=true|false`. |
| POST | `/roles` | `roles.manage` | `{name, description?, permissions[]}` |
| GET | `/roles/{id}` | `roles.view` | Includes `permissions` codes and `user_count`. |
| PATCH | `/roles/{id}` | `roles.manage` | Owner role's permissions can't change. |
| DELETE | `/roles/{id}` | `roles.manage` | Custom roles with no users only. |

Built-in roles per business: Owner, Manager, Billing Staff, Inventory Staff, Accounts Staff
(defaults in `services/permissions.py`).

### Business

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/business/settings` | `business.settings.view` | Profile, address, GSTIN, currency, timezone, document prefixes, default due days. |
| PUT | `/business/settings` | `business.settings.manage` | Validates GSTIN format, 6-digit PIN, known timezone. Changes are audited. |

### System

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/system/health` | public | `{status, checks: {database, redis}}`; 503 when degraded. No data exposed. |
| GET | `/system/version` | `system.view` | `{version, environment}` |
