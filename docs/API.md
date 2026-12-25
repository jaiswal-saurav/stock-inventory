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
| `export` | `true` raises the `page_size` limit to `MAX_EXPORT_PAGE_SIZE` (default 1000). The Excel button pages through a list this way with the screen's filters and builds the .xlsx in the browser (at most 50,000 rows). |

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
| GET | `/business/settings` | `business.settings.view` | Profile, address, GSTIN, currency, timezone, document prefixes, default due days, `label_layout` (default QR label size). |
| PUT | `/business/settings` | `business.settings.manage` | Validates GSTIN format, 6-digit PIN, known timezone. `state_code` (GST state, 2 digits) is taken from the GSTIN when one is given. Changes are audited. |
| GET | `/payment-methods` | signed in | `?is_active`. Cash, UPI, Bank transfer and Cheque are created with every business. |
| POST | `/payment-methods` | `business.settings.manage` | `{name, kind}`; kind: cash, upi, bank, cheque, card, other. |
| PATCH | `/payment-methods/{id}` | `business.settings.manage` | name, kind, is_active, sort_order. |
| GET | `/meta/states` | signed in | GST state codes and names. |
| GET | `/dashboard/summary` | `dashboard.view` | KPI blocks, each only if the user may see that module: `stock`, `purchases`, `payable`, `users`. `stock.low_stock` counts active products at or below their reorder level. |

### Products & categories

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/product-categories` | `products.view` or `purchases.view` | `?q&is_active`; sort `name, product_count, created_at, is_active`. |
| POST / PATCH | `/product-categories[/{id}]` | `products.manage` | Name unique per business (case-insensitive). |
| DELETE | `/product-categories/{id}` | `products.manage` | 422 while products use it (deactivate instead). |
| GET | `/products` | `products.view` or `purchases.view` | `?q` (name, SKU, design, fabric, colour, HSN) `&category_id&is_active&stock=in_stock|out_of_stock|low`; sort `name, sku, design_no, selling_price_per_bundle, gst_rate, available_pieces, reorder_level, created_at, is_active`. Rows include `available_pieces`, `available_bundles`, `reorder_level` and `low_stock`. `stock=low` = active products with a reorder level whose available pieces are at or below it. |
| POST | `/products` | `products.manage` | `name, gst_rate` required. SKU auto-numbered `P-00001` when empty. `hsn_code` 4/6/8 digits; `gst_rate` 0–40; prices are decimal strings with at most 2 places. `reorder_level` (pieces, 0–1,000,000, empty = no alert). |
| GET / PATCH | `/products/{id}` | view / `products.manage` | |

### Suppliers & customers

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/suppliers` | `suppliers.view`, `purchases.view` or `supplier_ledger.view` | `?q&is_active&state_code&has_balance`; sort `name, code, city, balance, created_at, is_active`. Rows include `balance` (amount owed) only for users with `supplier_ledger.view`; without it the `balance` sort and `has_balance` filter return 400. |
| POST | `/suppliers` | `suppliers.manage` | Code auto-numbered `S-00001`. GSTIN sets `state_code`/`state`; a conflicting state is rejected. `opening_balance` (+ optional `opening_date`) is posted to the supplier ledger and can't be changed later. |
| GET / PATCH | `/suppliers/{id}` | view / `suppliers.manage` | |
| GET | `/customers` | `customers.view` | Same filters as suppliers (no balance until Phase 6). |
| POST / PATCH | `/customers[/{id}]` | `customers.manage` | Code `C-00001`. Adds `credit_limit` (empty = not set). |

### Purchases

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/purchases` | `purchases.view` | `?q` (number, bill no., supplier) `&status&supplier_id&date_from&date_to`; sort `purchase_date, number, total, supplier, status, created_at`. |
| POST | `/purchases` | `purchases.manage` | Creates a **draft**. `{supplier_id, supplier_invoice_no, supplier_invoice_date, purchase_date, round_off, notes, lines: [{product_id, bundle_count, pieces_per_bundle, purchase_price_per_bundle, selling_price_per_bundle, gst_rate?, hsn_code?}]}`. Prices per bundle, before GST. Line errors come back as `lines.<i>.<field>`. The same supplier bill number can't be entered twice (409). |
| GET | `/purchases/{id}` | `purchases.view` | With lines and all tax amounts. Once posted, users with `supplier_ledger.view` also get `payment`: the bill's `amount, paid, outstanding, status` (`unpaid`, `partly_paid`, `paid`) and its `allocations` (payment / return number, date, amount). |
| PATCH | `/purchases/{id}` | `purchases.manage` | Drafts only (409 otherwise). Sending `lines` replaces them all. |
| DELETE | `/purchases/{id}` | `purchases.manage` | Drafts only. |
| POST | `/purchases/{id}/post` | `purchases.receive` | **Idempotent** (send `Idempotency-Key`). Assigns `PUR-` number, creates one bundle per `bundle_count` with its own code (`B-00001`) and opaque QR token, one `+pieces` stock movement per bundle, and credits the supplier ledger with the total, all in one transaction. Any supplier advance is applied to the new bill at once. 409 `already_posted`; 422 `business_state_missing` / `supplier_state_missing` when taxed lines can't be classed as CGST+SGST or IGST. |

GST: same state (business vs supplier) → CGST + SGST (half each, CGST rounded half-up, SGST the remainder); different
state → IGST. Each line is rounded to paise; `round_off` (±0.99) lets the total match the supplier's bill.

### Bundles & QR

A bundle's QR code holds only its random token (no id, price or quantity). One token is active per bundle;
replacing a lost label revokes the old token, which then scans as 410.

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/bundles` | `bundles.view` | `?q` (code, product, SKU, design) `&status&open=true\|false&printed=true\|false&product_id&supplier_id&purchase_id&parent_id`; sort `code, product, pieces_available, selling_price_per_bundle, received_at, status, print_count`. Rows include `selling_rate_per_piece`, `parent_code`, `print_count` and every stock bucket: `pieces_available, pieces_reserved, pieces_damaged, pieces_quarantined, pieces_sold, pieces_supplier_returned, pieces_written_off, pieces_split_out, pieces_found, pieces_on_hand`. `purchase_price_per_bundle` / `purchase_rate_per_piece` only with `purchases.view`. |
| GET | `/bundles/{id}` | `bundles.view` | Plus `product_stock` (`available_pieces, reorder_level, low_stock` for the bundle's product), `qr_token` (active), `movements` (each with its `bucket`), `children` (split-off bundles), `qr_codes` (history; revoked tokens hidden), `print_log` (latest 50), `adjustments` (latest 50). With `purchases.view` also `purchase_gst_rate` (for the supplier-return debit preview). |
| GET | `/scan/{token}` | `bundles.view` | Resolve a scanned QR; includes `product_stock` so the scan screen can warn about low stock. 404 unknown (or another business's); 410 `qr_revoked` for a replaced label, with `details.bundle_id` / `bundle_code`. |
| POST | `/bundles/{id}/split` | `bundles.split` | **Idempotent.** `{pieces, note?}`. Moves pieces into a new child bundle (`B-` number, new QR, `parent_bundle_id`). Child cost and selling price = parent's per-bundle price × pieces ÷ parent's original pieces, rounded half-up. Writes `split_out` / `split_in` movements; total stock unchanged. Parent with 0 left becomes `split` (closed). 400 more than available; 422 `bundle_not_splittable` when closed. Returns `{parent, child}`. |
| POST | `/bundles/{id}/qr` | `qr.print` | **Idempotent.** `{reason}`. Revokes the active QR and issues a new one for the same bundle. Audited. |
| GET | `/bundles/labels` | `qr.print` | `?ids=1,2,3` or `?purchase_id=7` (open bundles). Label data + the business's default `layout`. Reading is not logged. Max 500; 422 `bundle_closed` for closed bundles. |
| POST | `/bundles/print-log` | `qr.print` | **Idempotent.** `{bundle_ids[], layout, copies?}`, layout `thermal_50x25`, `thermal_75x50` or `a4_24`, copies 1–20. Logs each label as first print or reprint; returns `{printed, reprints}`. The log is append-only. |

### Inventory

Every piece of a bundle is in exactly one **bucket**: `available`, `reserved`, `damaged`, `quarantined`, `sold`,
`supplier_returned`, `written_off` or `split_out`. The database enforces that no bucket is negative and that the
buckets add up to `pieces_total + pieces_found`. Every change writes one `stock_movements` row per bucket touched
(`bucket`, signed `quantity`, `balance_after`), so each bucket can be rebuilt from its movements.

The bundle `status` follows the buckets: `available` / `partially_sold` while pieces are available or reserved,
otherwise `quarantined`, `damaged`, `sold`, `split`, `returned` or `written_off`.

**Reservations** (decision P4a): confirming an invoice moves pieces available → reserved; dispatch moves them
reserved → sold (`sale`); cancelling releases them back (`release`). The invoice endpoints arrive in Phase 5;
the service functions and the read-only list exist now.

**Adjustments** (decision P4b): requested with `inventory.adjust`, applied when someone with `inventory.approve`
approves; an approver can't approve their own request. The Owner's own requests apply at once. Approval re-checks stock.

| Action | From | To |
|---|---|---|
| `mark_damaged` | available, quarantined | damaged |
| `quarantine` | available | quarantined |
| `release` | quarantined | available |
| `restore` | damaged | available |
| `write_off` | available, damaged, quarantined | written_off |
| `return_to_supplier` | available, damaged, quarantined | supplier_returned, plus a supplier ledger debit (P4c) |
| `found` | — | available (adds to `pieces_found`) |

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/inventory/totals` | `inventory.view` | `{buckets: {available, reserved, ...}, pending_adjustments}`; `value_at_cost` (available + reserved at each bundle's per-piece cost) only with `purchases.view`. |
| GET | `/inventory/summary` | `inventory.view` | Stock by product: `?q&category_id&stock=in_stock\|out_of_stock\|set_aside\|low`; sort `name, sku, available, reserved, damaged, quarantined, sold, bundles, value_at_cost`. Rows: bucket sums, `on_hand`, open `bundles`, `reorder_level`, `low_stock`, `value_at_cost` (with `purchases.view`). |
| GET | `/inventory/reconcile` | `inventory.view` | Compares every bundle bucket with the sum of its movements: `{ok, checked_bundles, mismatches[]}`. |
| GET | `/inventory/movements` | `inventory.view` | `?q&bundle_id&product_id&bucket&movement_type&date_from&date_to`; sort `created_at, quantity, bundle, product`. Movement types: `purchase, split_out, split_in, reserve, release, sale, adjust_<action>`. |
| GET | `/inventory/reservations` | `inventory.view` | `?q&status=active\|released\|consumed&bundle_id`. |
| GET | `/inventory/adjustments` | `inventory.view` | `?q&status=pending\|approved\|rejected\|cancelled&action&bundle_id&product_id&stock_count_id&mine=true`. Rows: `number` (ADJ-), `action_label`, buckets, `bundle`, `product`, requester / decider, `decision_note`; with `purchases.view` `debit_amount` and, while pending, `debit_amount_preview`. |
| GET | `/inventory/adjustments/{id}` | `inventory.view` | One adjustment. |
| POST | `/inventory/adjustments` | `inventory.adjust` | **Idempotent.** `{bundle_id, action, pieces, reason, from_bucket?}`. 400 more pieces than the bucket holds or a bucket the action can't use; 422 `no_supplier`. Returns 201, `status` `pending` (or `approved` for the Owner). |
| POST | `/inventory/adjustments/{id}/approve` | `inventory.approve` | **Idempotent.** `{note?}`. 403 `own_request`; 409 `already_decided`; 422 `insufficient_stock` if the pieces are gone. |
| POST | `/inventory/adjustments/{id}/reject` | `inventory.approve` | **Idempotent.** `{note}` (required). |
| POST | `/inventory/adjustments/{id}/cancel` | requester or `inventory.approve` | **Idempotent.** |
| GET | `/inventory/counts` | `inventory.view` | `?q&status=open\|finished\|cancelled`. Rows: `number` (SC-), `counted_bundles`, `differences`. |
| POST | `/inventory/counts` | `inventory.adjust` | **Idempotent.** `{category_id? \| product_id?, note?}`. One open count at a time: 409 `count_open` with `details.id`. |
| GET | `/inventory/counts/{id}` | `inventory.view` | Plus `scope`, `lines` (`expected_pieces` = available + reserved when counted, `counted_pieces`, `difference`), `not_counted`, `adjustments`. |
| POST | `/inventory/counts/{id}/lines` | `inventory.adjust` | `{token \| bundle_id, counted_pieces}`; recording a bundle again corrects it. 422 `out_of_scope`. |
| DELETE | `/inventory/counts/{id}/lines/{line_id}` | `inventory.adjust` | Remove a line while the count is open. |
| POST | `/inventory/counts/{id}/finish` | `inventory.adjust` | **Idempotent.** Each difference becomes an adjustment (`write_off` for missing pieces, `found` for extra), pending approval (applied at once when the Owner finishes). Uncounted bundles are not changed. |
| POST | `/inventory/counts/{id}/cancel` | `inventory.adjust` | **Idempotent.** Nothing is adjusted. |

### Supplier accounts

**Bills and allocations** (Phase 4b). A *bill* is a purchase or a positive opening balance (credit entries); payments,
supplier returns and a negative opening balance are *credits*. Allocations link a credit to a bill (`supplier_allocations`).

- A payment settles bills **oldest first** unless `allocations` names the bills; what is left stays as an **advance**.
- A new purchase uses any advance at once; a supplier return first reduces its own purchase bill.
- Reversing a payment voids its allocations, reopens those bills and re-applies any advance.
- Rule kept after every change: a supplier never has both an open bill and an unused credit. Changes lock the supplier row,
  so two payments at the same moment cannot settle the same rupee twice.

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/suppliers/{id}/summary` | `supplier_ledger.view` | `{opening, purchased, returned, paid, balance, advance, open_bills, oldest_open_bill_date}`. A negative `balance` means we have paid in advance. |
| GET | `/suppliers/{id}/bills` | `supplier_ledger.view` | Bill-wise outstanding: `?q&status=open\|paid&date_from&date_to`; sort `entry_date, outstanding, amount, supplier`. Rows: `entry_type, number` (purchase number or "Opening balance"), `purchase_id, supplier_invoice_no, entry_date, amount, paid, outstanding, status, age_days`. |
| GET | `/supplier-bills` | `supplier_ledger.view` | The same across all suppliers, plus `?supplier_id`, and `supplier_name` on each row. |
| GET | `/suppliers/{id}/statement` | `supplier_ledger.view` | `?date_from&date_to` (default: 1 April of the current financial year → today; 400 if from is after to). `{business, supplier, period, opening_balance, entries (with running balance), totals, closing_balance, open_bills, advance}`. The screen at `/print/supplier-statement/{id}` prints it on A4 / saves it as PDF. |
| GET | `/suppliers/{id}/ledger` | `supplier_ledger.view` | `?entry_type&date_from&date_to&q` (entry types include `supplier_return`, a debit referenced by the ADJ number); sort `entry_date`. Each row has `running_balance`, computed over the whole history so it is right on every page. |
| GET | `/supplier-payments` | `supplier_ledger.view` | `?q&status&supplier_id&payment_method_id&date_from&date_to`. |
| GET | `/supplier-payments/{id}` | `supplier_ledger.view` | One payment with `allocations` (bills it settled) and `unallocated` (advance left). |
| POST | `/supplier-payments` | `supplier_payments.create` | **Idempotent.** `{supplier_id, payment_method_id, amount, payment_date?, reference_no?, notes?, allocations?: [{bill_id, amount}]}`. Number `SP-00001`. Future dates rejected. `allocations` settles the chosen bills first (400 for a bill twice, a bill that isn't this supplier's open bill, more than its outstanding, or more than the payment); the rest goes oldest first. Returns the payment with `allocations` and `unallocated`. |
| POST | `/supplier-payments/{id}/reverse` | `supplier_payments.reverse` | **Idempotent.** `{reason}`. Adds an opposite ledger entry; payments are never edited or deleted. The bills it settled reopen. |

`stock_movements`, `supplier_ledger_entries` and `qr_print_logs` are append-only: a database trigger rejects UPDATE and DELETE.

### Idempotency

Endpoints marked **Idempotent** accept an `Idempotency-Key` header (max 100 chars). The first request's response is
stored in the same transaction as its effect. Repeating the key with the same body returns that response again
(header `Idempotent-Replay: true`) without acting twice; the same key with a different body gets 409
`idempotency_mismatch`.

### System

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/system/health` | public | `{status, checks: {database, redis}}`; 503 when degraded. No data exposed. |
| GET | `/system/version` | `system.view` | `{version, environment}` |
