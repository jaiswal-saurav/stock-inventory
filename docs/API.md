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
| GET | `/auth/me` | signed in | User, `roles`, `permissions` (codes), `is_owner`, `business {id, name, state_code, max_staff_discount_percent}`. |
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
| GET | `/business/settings` | `business.settings.view` | Profile, address, GSTIN, currency, timezone, document prefixes, default due days, `label_layout` (default QR label size), `max_staff_discount_percent` (billing discount limit without a price override, 0–100), `opening_cash` and `cash_start_date` (cash book start), `bill_print_format` (`a4`, `thermal` or `both`: which print the bill and receipt screens offer first; Phase 6c). |
| PUT | `/business/settings` | `business.settings.manage` | Validates GSTIN format, 6-digit PIN, known timezone. `state_code` (GST state, 2 digits) is taken from the GSTIN when one is given. Changes are audited. `opening_cash` / `cash_start_date` can't change once any day is closed (400). |
| GET | `/payment-methods` | signed in | `?is_active`. Cash, UPI, Bank transfer and Cheque are created with every business. |
| POST | `/payment-methods` | `business.settings.manage` | `{name, kind}`; kind: cash, upi, bank, cheque, card, other. |
| PATCH | `/payment-methods/{id}` | `business.settings.manage` | name, kind, is_active, sort_order. |
| GET | `/meta/states` | signed in | GST state codes and names. |
| GET | `/dashboard/summary` | `dashboard.view` | KPI blocks, each only if the user may see that module: `stock`, `inventory`, `purchases`, `payable`, `sales` (`today_bills`, `today_total` of confirmed bills dated today, `drafts`), `orders` (`to_dispatch`, `in_transit`), `receivables` (`total`, `overdue`, `overdue_customers`; `ledger.view`), `collections` (`today`, `cash`, `online`; `payments.view`), `cash` (`in_hand`, `unclosed_day`; `cashbook.view`), `returns` (`to_inspect`, `to_approve`; `returns.view`), `users`. `stock.low_stock` counts active products at or below their reorder level. |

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
| GET | `/agents` | `suppliers.view`, `purchases.view` or `supplier_ledger.view` | Phase 6c. Agents (brokers) who bring purchases. Same filters as suppliers; rows have `commission_percent` and, with `supplier_ledger.view`, `balance` (commission still owed). |
| POST / PATCH | `/agents[/{id}]` | `suppliers.manage` | Code `AG-00001`. `commission_percent` 0–100 (default % for new purchases). `opening_balance` (commission already owed) is posted to the agent ledger. |

### Purchases

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/purchases` | `purchases.view` | `?q` (number, bill no., supplier) `&status&supplier_id&agent_id&date_from&date_to`; sort `purchase_date, number, total, supplier, status, created_at`. |
| POST | `/purchases` | `purchases.manage` | Creates a **draft**. `{supplier_id, supplier_invoice_no, supplier_invoice_date, purchase_date, round_off, notes, agent_id?, commission_percent?, lines: [{product_id, bundle_count, pieces_per_bundle, purchase_price_per_bundle, selling_price_per_bundle, gst_rate?, hsn_code?}]}`. Prices per bundle, before GST. `agent_id` (null clears it); `commission_percent` defaults to the agent's own %, and `commission_amount` = subtotal before GST × % (rounded to paise). Line errors come back as `lines.<i>.<field>`. The same supplier bill number can't be entered twice (409). |
| GET | `/purchases/{id}` | `purchases.view` | With lines and all tax amounts. Once posted, users with `supplier_ledger.view` also get `payment`: the bill's `amount, paid, outstanding, status` (`unpaid`, `partly_paid`, `paid`) and its `allocations` (payment / return number, date, amount). |
| PATCH | `/purchases/{id}` | `purchases.manage` | Drafts only (409 otherwise). Sending `lines` replaces them all. |
| DELETE | `/purchases/{id}` | `purchases.manage` | Drafts only. |
| POST | `/purchases/{id}/post` | `purchases.receive` | **Idempotent** (send `Idempotency-Key`). Assigns `PUR-` number, creates one bundle per `bundle_count` with its own code (`B-00001`) and opaque QR token, one `+pieces` stock movement per bundle, and credits the supplier ledger with the total, all in one transaction. Any supplier advance is applied to the new bill at once. Each bundle is linked to its **design QR** (supplier + design code; created on first purchase, reused after). With an agent, the commission is credited to the agent ledger. 409 `already_posted`; 422 `business_state_missing` / `supplier_state_missing` when taxed lines can't be classed as CGST+SGST or IGST. |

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

### Design QR (Phase 6c)

One **design QR** per supplier + design code (Q17), shared by every bundle of that design from that supplier, across
purchases. Bundles keep their own code and QR. Billing scans the design QR, chooses the colour (product) and the pieces,
and the pieces are taken from the **oldest bundles first** (FIFO by received date, then bundle id), each at its own
selling rate. `/scan/{token}` returns `kind: "design"` with the design detail for a design QR (bundle QRs return `kind: "bundle"`).

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/designs` | `bundles.view` | `?q` (design code, supplier) `&supplier_id&in_stock=true\|false`; sort `design_code, supplier, available_pieces, last_received, print_count`. Rows: `design_code, supplier, token, colours, available_pieces, print_count, last_printed_at`. |
| GET | `/designs/{id}` | `bundles.view` | Plus `colours` (product, colour, available pieces) and open `bundles` in FIFO order. |
| POST | `/designs/{id}/pick` | `invoices.create` | `{product_id, pieces, taken?: [{bundle_id, pieces}]}` (`taken` = pieces already on the open bill). Returns `{design, bundles: [bundle + product_stock + pieces]}` oldest first. 400 `pieces` when fewer are available. Nothing is reserved until the bill is confirmed. |
| GET | `/designs/labels` | `qr.print` | `?ids=1,2` — label data for design QRs. |
| POST | `/designs/print-log` | `qr.print` | **Idempotent.** `{design_ids[], layout, copies?}`. Logged in `qr_print_logs` with `qr_kind = design`. |

Bundle label printing (`/print/labels`) prints the design QR on each bundle label by default, with a switch to the bundle's own QR.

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

### Agent accounts (Phase 6c)

An agent earns commission on purchases (Q19): the shop owes it. The agent ledger (`agent_ledger_entries`, append-only) is
credited with the commission when a purchase is posted (and with any opening balance), and debited by agent payments.
Payments and reversals work like supplier payments, without bill-wise allocation.

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/agents/{id}/summary` | `supplier_ledger.view` | `{opening, commission, paid, balance, purchases, purchase_value}`. |
| GET | `/agents/{id}/ledger` | `supplier_ledger.view` | `?entry_type&date_from&date_to&q`; rows with `running_balance`. |
| GET | `/agents/{id}/statement` | `supplier_ledger.view` | `?date_from&date_to`; printed at `/print/agent-statement/{id}`. |
| GET | `/agent-payments` | `supplier_ledger.view` | `?q&status&agent_id&payment_method_id&date_from&date_to`. |
| GET | `/agent-payments/{id}` | `supplier_ledger.view` | |
| POST | `/agent-payments` | `supplier_payments.create` | **Idempotent.** `{agent_id, payment_method_id, amount, payment_date?, reference_no?, notes?}`. Number `AP-00001`. Cash payments appear in the cash book; a closed cash day 409 `day_closed`. |
| POST | `/agent-payments/{id}/reverse` | `supplier_payments.reverse` | **Idempotent.** `{reason}`. Dated today; posts an opposite ledger entry. |

`stock_movements`, `supplier_ledger_entries`, `customer_ledger_entries`, `agent_ledger_entries`, `qr_print_logs`, `invoice_events` and `invoice_revisions` are append-only: a database trigger rejects UPDATE and DELETE.

### Billing (invoices) and orders

Phase 5. One invoice row is also the customer's **order**, with three separate statuses:

- `order_status`: `draft → confirmed → processing → completed`, or `cancelled`.
- `delivery_status`: `in_shop → ready_for_dispatch → dispatched → on_the_way → reached_destination → delivered`, or `failed_returned`.
- `payment_status`: `unpaid | partially_paid | paid` with `amount_paid` / `balance_due`, kept up to date from receipts, advances and credit notes (Phase 6). A cancelled bill is `unpaid` with 0 paid.

**Bill types** (`doc_type`): `tax_invoice` (GST, numbered from the invoice prefix, e.g. `INV-00001`) and `estimate`
(no GST, not a tax document, own series `EST-00001`). Numbers are given on confirmation; a draft has none.

**Stock.** A draft changes nothing. Confirming reserves each line's pieces (available → reserved); dispatch turns them into
a sale (reserved → sold); cancelling releases them. Lines are bundle-based: one line = some or all pieces of one bundle.

**Amounts** (server-side, rounded half-up to paise, all money as strings):

1. `list_amount` = bundle selling price ÷ pieces in the bundle × pieces sold (a whole bundle costs exactly its price).
2. `amount` = `list_amount`, or `rate_per_piece × pieces` when the rate was changed (`rate_overridden`).
3. Line discount: `discount_percent` of `amount`.
4. Bill discount (`bill_discount`, an amount) is spread over the lines in proportion (`bill_discount_share`; the last line takes the rounding).
5. `taxable_amount` → GST at the product's rate: CGST + SGST if the customer's state equals the business state (or the customer has no state), else IGST. Estimates: 0.
6. `total` is rounded to the rupee; `round_off` holds the difference (±0.50).

**Price limits.** Anyone with `invoices.create` may give discounts up to `max_staff_discount_percent` (business setting,
default 5) per line and on the whole bill. A changed rate, or a bigger discount, needs `prices.override` (403
`override_required`, `details.reasons`) and an `override_reason` (400 without it). The approver and reason are stored
(`override_by`, `override_reason`). Later edits by others keep the approval as long as they don't go beyond it (same changed
rate, discounts no higher); removing the override clears it.

**Edit a confirmed bill** (Phase 6c, Q18; replaces the Phase 5 *amend*). `POST /invoices/{id}/edit` opens an edit draft
(linked by `replaces_invoice_id`); confirming it with an `edit_reason` updates the **same bill and number**, also after dispatch. Only
Owner / Manager (`invoices.edit`). In one transaction: the old version is saved in `invoice_revisions` (append-only, every
version viewable), `revision_no` goes up, stock moves by the difference (before dispatch: reservations; after dispatch:
sold ↔ available, movement type `bill_edit`), and the customer ledger gets an `invoice_revision` credit for the old amount and
a new `invoice` entry for the new one; money already paid moves to the new amount and any excess becomes advance. Pieces
already returned can't be removed (400 `returned_pieces`); an open draft return blocks editing (409 `return_open`). Approved
credit notes keep their values. The bill page warns when the bill's month is over (GST return may be filed).

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/invoices` | `invoices.view` | `?q&doc_type&order_status&delivery_status&payment_status&customer_id&date_from&date_to`; statuses accept a comma list. Sort `invoice_date, number, total, customer, order_status, delivery_status, created_at`. `q` matches number, customer name / code / phone, LR / tracking no., transporter. |
| POST | `/invoices` | `invoices.create` | Draft. `{doc_type?, customer_id?, invoice_date?, due_date?, bill_discount?, override_reason?, delivery_address?, notes?, lines: [{bundle_id, pieces, rate_per_piece?, discount_percent?}]}`. 400 per line (`lines.0.pieces`: "Only 7 pieces of bundle B-00002 are available"); a bundle once per bill. |
| GET | `/invoices/{id}` | `invoices.view` or `orders.view` | Plus `revision_no`, `revised_at`, `revised_by`, `revisions`, `print_format` (business default), `editing` (on an edit draft: the bill being edited, its dispatch state and returned pieces), `lines` (with `list_rate_per_piece`, `is_full_bundle`, `returned_pieces`, and `cost_amount` / `margin` / `cost_total` only for users with `purchases.view`), `hsn_summary`, `amount_in_words`, `seller` (business details for printing), `events`, `replaces_number`, `replaced_by`, `settlements` (receipts / credit notes / advances that paid it), `returns`, `returnable`, `credit_override_reason` / `credit_override_by`. |
| PATCH | `/invoices/{id}` | `invoices.create` | Drafts only (409 `not_draft`). Same body as POST; `lines` replaces all lines. |
| DELETE | `/invoices/{id}` | `invoices.create` | Drafts only. |
| POST | `/invoices/{id}/confirm` | `invoices.confirm` | **Idempotent.** Needs a customer (422 `customer_required`) and, for taxed tax invoices, the business GST state. Re-reads bundle prices and stock under lock, copies the customer's details onto the bill, sets `due_date` (default: bill date + `default_invoice_due_days`), numbers it, reserves the pieces. Not enough stock: 400 on the line. Already confirmed: 409. Confirming an edit draft needs `invoices.edit` (403 `edit_not_allowed`) and `edit_reason` (400 without it; no `payment` allowed) and returns the original bill. Optional body `{credit_override_reason?, edit_reason?, payment?: {amount, payment_method_id, reference_no?}}`: `payment` (needs `payments.create`; not more than the bill, 400 `payment.amount`) records a receipt for this bill at once. Credit limit: if the customer has a limit and the bill (less `payment`, less the original bill when editing for the same customer) takes the balance over it, 403 `credit_limit_exceeded` with `details {credit_limit, balance, this_bill, after, over_by}`, unless the user has `credit.override` and gives `credit_override_reason` (without it: 400 `credit_limit_exceeded`, the same `details` plus `credit_override_reason`). The bill becomes owed in the customer ledger. |
| POST | `/invoices/{id}/dispatch` | `invoices.dispatch` | **Idempotent.** `{delivery_method: pickup\|transport\|own_vehicle\|courier, transporter?, tracking_no?, vehicle_no?, delivery_address?, dispatch_date?, expected_delivery_date?, note?}`. Pieces become sold. `pickup` → delivered and completed at once; otherwise dispatched and processing. 409 if already dispatched, cancelled or a draft. |
| POST | `/invoices/{id}/cancel` | `invoices.cancel` | **Idempotent.** `{reason}`. Before dispatch only (409 `already_dispatched`); releases the pieces; the number stays on record. Drafts are deleted instead (409 `is_draft`). |
| POST | `/invoices/{id}/edit` | `invoices.edit` + `invoices.create` | **Idempotent.** Confirmed, processing or completed bills (409 `not_editable` otherwise; 409 `return_open` with an open return). Returns the edit draft (201) with the bill's lines, dates and customer. One open edit per bill (409 `edit_open`, `details.invoice_id`). Discarding the draft leaves the bill unchanged. |
| GET | `/invoices/{id}/revisions` | `invoices.view` | Earlier versions: `revision_no, reason, total_before, total_after, created_by, created_at`. |
| GET | `/invoices/{id}/revisions/{n}` | `invoices.view` | The bill as it was at version `n` (`snapshot`; cost fields only with `purchases.view`). |
| GET | `/orders` | `orders.view` | Confirmed bills (no drafts); same filters as `/invoices`. |
| GET | `/orders/{id}/delivery-events` | `orders.view` | Order and delivery history, oldest first: `{kind: order\|delivery\|edit, from_status, to_status, note, details, created_by, created_at}`. Append-only. |
| POST | `/orders/{id}/delivery-events` | `orders.manage` | **Idempotent.** `{status?, note?, transporter?, tracking_no?, vehicle_no?, delivery_address?, expected_delivery_date?}`. Before dispatch: `in_shop ↔ ready_for_dispatch` (ready sets the order to processing). After dispatch: forward only, to any later step or `failed_returned`; `delivered` completes the order. `dispatched` itself must go through `/dispatch` (422 `use_dispatch`); other moves 422 `invalid_transition` with `details.allowed`. Same status + a note or tracking change records an update. |

The print screen `/print/bill/{id}?format=a4|thermal` lays the bill out for A4 or an 80 mm roll (default from the business setting `bill_print_format`: `a4`, `thermal` or `both`); lines with the same product, rate, discount and GST print as one line with their bundle codes; the browser's
"Save as PDF" produces the file to attach on WhatsApp (the WhatsApp button opens `wa.me/91…` with a ready message).

### Customer accounts, receipts and refunds

Phase 6. Customer ledger (`customer_ledger_entries`, append-only): **debit** = the customer owes more (bill, opening balance,
receipt reversal, refund), **credit** = owes less (receipt, credit note, cancelled bill, opening advance); balance = debits − credits.
A bill is owed from confirmation (estimates too). Allocations work like the supplier side: a receipt settles the **oldest
due** bills first (by due date) unless `allocations` names them, the rest is an **advance** that settles the next bill
automatically; cancelling a bill frees its money as advance (an edited bill keeps its money). Changes lock
the customer row; there is never an open bill and an unused credit at the same time.

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/customers/{id}/summary` | `ledger.view` | `{opening, billed, paid, credit_notes, refunded, balance, outstanding, advance, overdue, open_bills, oldest_due_date, oldest_due_days, credit_limit, credit_available, last_payment}`. |
| GET | `/customers/{id}/ledger` | `ledger.view` | `?entry_type&date_from&date_to&q`; rows with `running_balance`. |
| GET | `/customers/{id}/bills` | `ledger.view` | `?status=open\|overdue\|paid&date_from&date_to&q`; sort `due_date` (default), `entry_date, outstanding, amount`. Rows: `id` (ledger entry, used as `bill_id`), `invoice_id, number, entry_date, due_date, amount, paid, outstanding, status, age_days, overdue_days`. |
| GET | `/customer-bills` | `ledger.view` | The same across customers, plus `?customer_id` and `customer_name`. |
| GET | `/customers/{id}/statement` | `ledger.view` | Like the supplier statement, plus `overdue`; printed at `/print/customer-statement/{id}`. |
| GET | `/receivables` | `ledger.view` | Customers with a balance: `?q&status=due\|overdue\|advance\|over_limit`; sort `overdue` (default), `balance, oldest_due, name, last_payment`. |
| GET | `/receivables/summary` | `ledger.view` | `{receivable, overdue, customers_owing, advances}`. |
| GET | `/payments` | `payments.view` | Receipts: `?q&status&customer_id&payment_method_id&kind&date_from&date_to`. |
| POST | `/payments` | `payments.create` | **Idempotent.** `{customer_id, payment_method_id, amount, payment_date?, reference_no?, notes?, allocations?: [{bill_id, amount}] \| invoice_id?}`. Number `RCT-` (receipt prefix). `invoice_id` pays that bill first, then oldest first. Future dates 400; a closed cash day 409 `day_closed` (cash methods). Returns `allocations`, `unallocated`, `balance_after`. |
| GET | `/payments/{id}` | `payments.view` | Plus `seller`, `amount_in_words`; printed at `/print/receipt/{id}?format=a4\|thermal`. |
| POST | `/payments/{id}/reverse` | `payments.reverse` | **Idempotent.** `{reason}`. Dated today; the bills it paid reopen. |
| GET | `/refunds` | `payments.view` | `?q&customer_id&date_from&date_to`. |
| POST | `/refunds` | `returns.settle` (Owner) | **Idempotent.** `{customer_id, payment_method_id, amount, refund_date?, goods_return_id?, reference_no?, notes?}`. Pays back unused credit (422 `refund_exceeds_credit`); with `goods_return_id` it takes that credit note first (422 `credit_note_used` when nothing is left). Number `RF-`. |

### Goods returns and credit notes

Draft (billing / manager record it from a dispatched bill) → each line inspected (inventory: `good` → available,
`damaged` → damaged, `supplier_return` → quarantined) → approved (owner / manager): stock moves from sold to those buckets
(`customer_return` movements), a credit note `CN-` is issued with GST reversed at the bill line's rates (value in
proportion to the pieces; exact when the whole line comes back), and its value is applied first to that bill's unpaid
amount, then to other bills, then kept as credit. Draft and approved returns together can't exceed the pieces sold.

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/goods-returns` | `returns.view` | `?q&status&pending_inspection=true\|false&customer_id&invoice_id&date_from&date_to`. |
| GET | `/invoices/{id}/returnable` | `returns.create` | Lines with `sold_pieces, returned_pieces, returnable_pieces, value_per_piece`. |
| POST | `/goods-returns` | `returns.create` | **Idempotent.** `{invoice_id, reason, return_date?, notes?, lines: [{invoice_line_id, pieces}]}`. Number `GR-`. 422 `not_returnable` (draft / cancelled bill), `not_dispatched`; 400 `return_exceeds_sold` on `lines.{i}.pieces`. |
| GET | `/goods-returns/{id}` | `returns.view` | Lines, value, `settlement` (when approved), `returnable` (drafts), `seller`, `amount_in_words`; cost only with `purchases.view`. Credit note print: `/print/credit-note/{id}`. |
| PATCH | `/goods-returns/{id}` | `returns.create` | Drafts only; `lines` replaces them. |
| POST | `/goods-returns/{id}/inspect` | `returns.inspect` | **Idempotent.** `{lines: [{line_id, condition, note?}]}`. |
| POST | `/goods-returns/{id}/approve` | `returns.approve` | **Idempotent.** 422 `inspection_pending`; 409 `already_approved`. |
| POST | `/goods-returns/{id}/cancel` | `returns.create` | **Idempotent.** `{reason}`; drafts only. |

### Expenses, cash book and day close

The cash book is computed, never stored: receipts, refunds, supplier payments, expenses / other income (and their
reversals) paid by a **cash**-kind method, plus bank deposits / withdrawals. Opening cash for a day = `opening_cash` +
movements from `cash_start_date` to the day before + count differences of closed days. The cash book is **closed up to
the latest closed day**: a new or reversed cash entry dated on or before it is rejected (409 `day_closed`,
`details {date, closed_until}`), including a skipped, unclosed day before it, because such an entry would change the
opening of the later closed days. Non-cash methods are not affected. The Owner reopens days from the latest closed day
backwards.

| Method | Path | Permission | Notes |
|---|---|---|---|
| GET | `/expense-categories` | `expenses.view` | `?kind=expense\|income&is_active`. Defaults are created with every business. |
| POST / PATCH | `/expense-categories[/{id}]` | `expenses.manage` | `{kind, name}` / `{name?, is_active?}`; names unique per kind. |
| GET | `/expenses` | `expenses.view` | `?q&kind&status&category_id&payment_method_id&date_from&date_to`. |
| GET | `/expenses/totals` | `expenses.view` | `?date_from&date_to` (default this month) → `{expense, income}`. |
| POST | `/expenses` | `expenses.manage` | **Idempotent.** `{kind, category_id, payment_method_id, amount, entry_date?, party_name?, reference_no?, notes?}`. Numbers `EXP-` / `INC-`. |
| POST | `/expenses/{id}/reverse` | `expenses.manage` | **Idempotent.** `{reason}`. |
| POST / GET | `/expenses/{id}/attachment` | `expenses.manage` / `expenses.view` | Multipart `file`: JPG, PNG, WEBP or PDF up to 5 MB (content checked). GET streams it (`?download=1` to save). |
| GET | `/cash-book` | `cashbook.view` | `?date` (default today) → `{opening_cash, cash_in, cash_out, expected_cash, closing_cash, is_closed, close, history, entries, collections, collections_cash, collections_other, closed_until, unclosed_day}`. `closed_until` = latest closed day; `unclosed_day` = latest day after it, before today, with cash entries. |
| GET | `/cash-book/closes` | `cashbook.view` | Day-close history. |
| POST | `/cash-book/close` | `cashbook.manage` | **Idempotent.** `{date, counted_cash, note?}`; a note is required when counted ≠ expected (400 `note_required`). 409 `already_closed`; 409 `closed_later` for a day before the latest closed day. |
| POST | `/cash-book/reopen` | `cashbook.reopen` (Owner) | **Idempotent.** `{date, reason}`. Only the latest closed day (409 `reopen_later_first`); 409 `not_closed`. |
| GET / POST | `/cash-transfers` | `cashbook.view` / `cashbook.manage` | `{kind: deposit\|withdrawal, amount, transfer_date?, reference_no?, notes?}`; a deposit can't exceed cash in hand (422 `not_enough_cash`). Number `CT-`. |
| POST | `/cash-transfers/{id}/reverse` | `cashbook.manage` | **Idempotent.** `{reason}`. |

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
