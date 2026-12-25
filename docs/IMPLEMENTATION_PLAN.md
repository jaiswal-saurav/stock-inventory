# Wholesale Saree Management System — Implementation Plan

Phase 0 deliverable (repository audit + phase plan), written 2026-12-25.
Source of truth: *Trebots Wholesale Management — Claude Code Specification* (the "spec").

---

## 1. Repository audit (current state)

| Area | What exists today | Gap against the spec |
|---|---|---|
| Source control | **Not a git repository.** `.gitignore` exists (ignores `config.py`, `venv/`, `node_modules/`). | Spec §11 needs a private GitHub repo, branches, PRs, semantic releases. |
| Backend layout | Single `app.py` (login, logout, session check, user create, forgot-password OTP) + `config.py` + `models/__init__.py`. | Spec §7 needs an app factory, `api/v1/<module>` blueprints, `services/`, `policies/`, `schemas/`, `tests/`. |
| Backend stack | Flask 3.1.3, SQLAlchemy 2.1.10, Flask-Migrate 4.1 / Alembic 1.20, psycopg2, Flask-Session on **Redis**, boto3 (SES email). Python 3.14. | Matches spec. Redis and SES are extra services: see decisions D2–D3. |
| Database | Local Postgres `inventory`; tables `user`, `audit_log` made with `db.create_all()`. **No migrations folder.** | Needs Alembic migrations from the first table. Needs the `businesses`, `roles`, `permissions` model and `business_id` on every business table. |
| Auth / RBAC | Cookie session. `User.privilege` is a text array; `requires_auth(privileges=[...])` decorator. Passwords hashed with PBKDF2-SHA512. `/api/create/` is **unauthenticated**. | Spec §4/§12: roles + permissions tables, business scoping, Argon2id/bcrypt, login rate limiting, `/api/v1/auth/*`. |
| API shape | `/api/...`, ad-hoc `{ok, data, error}` JSON, always HTTP 200. | Spec §8: `/api/v1`, correct status codes, `{items, page, page_size, total}` lists, idempotency keys. |
| Secrets | `SECRET_KEY` and DB URL hard-coded in `config.py` (git-ignored). | Spec §11: environment file outside repo. |
| Frontend stack | Quasar 2.37, @quasar/app-vite 3.11, Vue 3.5, vue-router 5, Pinia 4, Tailwind 3 (`tw-` prefix), Axios. Fonts/icons bundled locally (offline-safe). | Matches spec. |
| Frontend code | Login (with forgot-password dialog), MainLayout, IndexPage, 404. Route guard calls the backend on every navigation. **Components use `<script setup>` (Composition API).** | Spec §6.1: **Options API** for components; Pinia Options Stores; permission metadata on routes. |
| Tests | **None** (backend or frontend). | Spec §14/§16: tests for every stock/financial rule; phases end only when tests pass. |

**Conclusion:** what exists is a login skeleton. Nothing here conflicts with the spec in a way that loses work, but the backend must be reorganised (Phase 1) before any business module is added.

---

## 2. UI direction (applies to every phase)

"SaaS look and feel", built once in Phase 1 and reused everywhere:

- **Design tokens**: one colour palette, 3 elevation levels (card / raised / modal shadow), radius scale, spacing scale. Defined as Tailwind theme + Quasar brand variables so both libraries agree.
- **App shell**: dark sidebar with grouped navigation by module, top bar with global search, business name and user menu, breadcrumb page header.
- **Depth**: soft layered shadows on cards, raised hover state on clickable cards, subtle 3D tilt/gradient only on dashboard KPI tiles and empty states (not on data tables, where it hurts readability).
- **`ServerTable` component** (one reusable component for every list screen):
  - server-side pagination, sorting, search (debounced) and filters, sent as `?page=&page_size=&sort=&order=&q=&<filter>=`;
  - reads `{items, page, page_size, total}` from the API;
  - filter bar slot, column chooser, loading skeleton, empty state, row actions;
  - URL query kept in sync so filtered views can be bookmarked and survive refresh.
- **Backend list helper** (pairs with `ServerTable`): one function that applies business scope, whitelisted sort columns, search across named columns, typed filters and pagination, and returns the standard envelope. Every list endpoint uses it.
- Other shared pieces: `PageHeader`, `StatCard`, `StatusBadge` (order / delivery / payment states), `MoneyText` (INR formatting), `ConfirmDialog`, form field wrappers with server-error display.

---

## 3. Phases

Each phase: plan + files listed before starting → implement → tests → report. A phase is not done while critical tests fail.

| # | Phase | Main deliverables | Exit condition | Blocked by |
|---|---|---|---|---|
| **0** | Repository audit | This document. | Architecture and gaps documented. | — |
| **1** ✅ | Foundation | Config from environment file; `api/` modules under `/api/v1` beside `app.py`; Alembic baseline migration; models: businesses, business_settings, users, roles, permissions, user_roles, role_permissions, audit_logs, document_sequences; Argon2id hashing; login rate limit; `auth/login`, `auth/logout`, `auth/me`, `auth/refresh`; RBAC decorator with business scope; standard response/error envelope; list helper; `system/health`, `system/version`; pytest setup. Frontend: convert to Options API; Pinia Options stores (`auth`, `business`, `ui`); central Axios client (normalised errors, request id, idempotency key helper); routes with `meta.permission`; SaaS app shell + design tokens + `ServerTable` + shared components; Users & Roles screens as the first real `ServerTable` screens. | Login, permissions and migrations tested; Users list uses server-side pagination/search/filter end to end. | — (decided, see §4) |
| **2** ✅ | Masters & purchasing | Product categories, products, suppliers, customers, payment methods (CRUD + server tables); purchase drafts with lines (bundle count, pieces/bundle, purchase & selling price per bundle); receive/post purchase creating bundles and stock movements. | Posting 5 × 10-piece bundles creates 5 bundles and 50 available pieces. | — (decided, see §4) |
| **3** ✅ | Bundles & QR | Bundle list/detail, opaque QR token, QR label print + reprint log, revoke/replace QR, atomic bundle split with lineage, `GET /scan/{token}`. | QR lookup and split tests pass. | Q1 |
| **4** | Inventory | Immutable `stock_movements`, reservations, adjustments with reason + approval, stock summary, row locking / conditional updates, no negative stock. | Movement ledger reconciles; concurrency test passes. | Q3 |
| **5** | Billing & orders | POS screen (large scan input, keyboard flow), invoice draft → confirm (reserve) → dispatch (sale movement) → cancel; proportional piece rate + authorised override; orders with separate order / delivery / payment status and history. | End-to-end billing acceptance tests pass. | Q1–Q4 |
| **6** | Payments & returns | Payments, allocations across invoices, receipts, customer ledger, credit limit; goods returns with inspection, approval, settlement (offset / credit / future invoice / refund), credit notes. | Ledger balances; return limits enforced; no duplicate settlement. | Q4, Q5, Q8 |
| **7** | Reports & hardening | Dashboard KPIs, sales / purchase / stock / gross-margin / returns / collections / outstanding reports (server-side filters + export), audit log viewer, backup + restore scripts, offline test. | Acceptance tests (spec §14) and a restore test pass. | — |
| **8** | Packaging & release | Ubuntu install script, Nginx + Gunicorn systemd units, firewall notes, update/rollback scripts, release manifest, user docs. | Clean-machine install and update verified. | Q6 |

---

## 4. Decisions needed

### Phase 1 technical decisions (decided 2026-12-25)

| # | Decision | Outcome |
|---|---|---|
| D1 | Backend layout | **Keep `app.py`** as the entry point. New code goes in packages beside it: `api/` (one module per area, imported at the end of `app.py`), `services/` (business rules), `models/`, `tests/`. Routes under `/api/v1`. |
| D2 | Session storage | **Keep Redis** (cookie sessions via Flask-Session). Redis must be installed on the shop server. |
| D3 | Password reset | **Admin reset only.** The emailed-code flow and AWS SES dependency are removed; the owner/admin resets staff passwords in the app (works offline). |
| D4 | Source control | Private GitHub repo `jaiswal-saurav/stock-inventory`. Baseline committed on `main`; each phase is built on its own branch and merged by pull request. |
| D5 | Dev database | Local `inventory` database is development-only; recreated from migrations plus a dev-only seed command. |

### Business decisions (decided 2026-12-25)

| # | Question | Outcome |
|---|---|---|
| Q1 | Mixed bundles? | **Same design.** One bundle = one product with N identical pieces. |
| Q4 | GST? | **Yes, GST invoices.** Products carry HSN + GST rate; businesses, suppliers and customers carry a GST state. Same state → CGST + SGST, other state → IGST. |
| Q7 | Supplier ledger in release 1? | **Yes.** Supplier ledger, balances and supplier payments (with reversal) are in Phase 2. |
| P2 | When does purchased stock become available? | **On posting.** Draft → Posted; posting creates the bundles and stock in one transaction. |
| P3a | QR label size? | **Configurable.** 50×25 mm thermal (default), 75×50 mm thermal, A4 sheet of 24 (70×37 mm). Business setting, can be changed at print time. Fix the default once the printer is bought (Q6). |
| P3b | Split pricing? | **Proportional.** Child cost and selling price = parent's per-piece rate × pieces moved (half-up to the paisa); parent keeps its original quantity and prices, so its per-piece rate is unchanged. |
| P3c | QR content? | **Token only.** Random opaque token; works with USB scanners offline and survives a change of server address. |
| Q3 / P4a | When is stock deducted? | **Reserve, then dispatch.** Confirming an invoice reserves the pieces (they can't be sold twice); dispatch turns them into a sale; cancelling the invoice releases them. |
| P4b | Who approves adjustments? | **Approver, not requester.** Requests need `inventory.adjust`; applying needs `inventory.approve`, and nobody approves their own request. The Owner's own adjustments apply at once. |
| P4c | Returns to a supplier? | **Pieces + debit note.** Returned pieces leave stock and a debit (cost share + GST at the purchase line's rate) goes into the supplier ledger, reducing the balance owed. |
| P4d | Stock locations? | **One location.** No rack/godown tracking in release 1. |

### Before Phases 3–6 (business — ask the shop, spec §17)

1. Are all sarees in a bundle the same design/value, or can a bundle be mixed?
2. Can a full bundle be sold at a negotiated price different from the listed bundle price?
3. ~~When is stock deducted?~~ Answered: reserve at confirmation, deduct at dispatch (P4a).
4. Is GST invoicing required, and with which registration/tax setup?
5. Can one payment settle several outstanding invoices for the same customer?
6. How many computers, simultaneous users and printers (and which label printer model)?
7. Is supplier payment / supplier ledger tracking needed in release 1?
8. Is customer credit allowed without an advance payment? Who approves?
9. Hindi UI, English UI, or both?

---

## 5. Phase status

| Phase | Status | Evidence |
|---|---|---|
| 0 | Done 2026-12-25 | This document |
| 1 | Done 2026-12-25 (branch `phase-1-foundation`) | 35 backend tests pass (`pytest`), incl. API-level permission + business-scope tests and a concurrent document-number test; production frontend build passes; browser walk-through of login, dashboard, users, roles, settings |

Phase 1 notes:
- Quasar CLI disables Vue's Options API by default; `build.vueOptionsAPI: true` is set in `quasar.config.js`.
- Tailwind preflight is disabled so it doesn't fight Quasar's base styles.
- Dev database is `stock_inventory` (the earlier `inventory` database is untouched and no longer used).

| 2 | Done 2026-12-25 (branch `phase-2-masters-purchasing`) | 66 backend tests pass (31 new), incl. the exit test "5 × 10-piece bundles → 5 bundles, 50 pieces", GST CGST/SGST/IGST and round-off, duplicate supplier bills, idempotent and concurrent posting (3 threads → stock created once), append-only ledger triggers, running supplier balance across pages, per-business isolation and role checks (incl. supplier balances hidden without `supplier_ledger.view`); migration downgrade/upgrade verified; production frontend build passes; browser walk-through on a throwaway database: category → product → supplier (GSTIN → state) → purchase draft → post → 5 bundles / 50 pieces → supplier ledger ₹15,250 → payment → reversal → dashboard |

Phase 2 notes:
- Delivered: categories, products (live stock), suppliers (balance, ledger, payments), customers (credit limit), payment
  methods, purchases (draft → posted), bundles list, dashboard KPIs.
- New permissions `supplier_ledger.view`, `supplier_payments.create`, `supplier_payments.reverse`. The migration grants them
  to the built-in Owner, Manager (view only) and Accounts roles of existing businesses; no other role is changed.
- Bundles already get an opaque QR token at posting; printing/scanning/splitting is Phase 3.
- Customer opening balances are stored now and posted to the customer ledger in Phase 6.
- Set your business's GST state in Business settings before posting taxed purchases.
- Next: Phase 3 (bundles & QR). Questions 2, 3, 5, 6, 8 and 9 in §4 are needed for Phases 4–8; question 6 (label printer model) matters for Phase 3 label size.

| 3 | Done 2026-12-25 (branch `phase-3-bundles-qr`) | 82 backend tests pass (16 new), incl. one unique QR per bundle, scan (unknown / other business / replaced label → 410), reprint reuses the same QR and is logged, print log append-only, split 4 of 10 → child 4 pcs at ₹1,200/₹1,800 with lineage and new QR and total stock unchanged, split-all closes the parent, half-up rounding, idempotent split, 3 concurrent splits never oversell, cost hidden from billing staff; migration downgrade/upgrade verified; production build passes; browser walk-through on a throwaway database (print 3 layouts, scan, split, replace QR, scan old label); a printed 50×25 mm QR decoded back to the right token |

Phase 3 notes:
- Delivered: QR history (`bundle_qr_codes`), append-only `qr_print_logs`, `bundles.parent_bundle_id` / `print_count` / `last_printed_at`, `business_settings.label_layout`; scan page (USB scanner or bundle code), bundle detail (QR, movements, lineage, QR and print history), split dialog, label print page, "Print QR labels" after posting, unlabelled-bundle count on the dashboard.
- Bundle cost (`purchase_price_per_bundle`) is now returned only to users with `purchases.view`; billing staff see selling prices only.
- Print labels from Chrome/Edge with margins *None* and scale *100%*; confirm the real label stock and printer (Q6) before go-live.
- Next: Phase 4 (inventory: reservations, adjustments with approval, stock summary). Question 3 (when stock is deducted) is needed.

| 4 | Done 2026-12-25 (branch `phase-4-inventory`) | 100 backend tests pass (18 new), incl. database constraints (no negative bucket, pieces conserved), reserve → dispatch "3 sold, 7 remain" and release, over-reserving refused, concurrent reservations never oversell, staff request → approver applies, approver can't approve own request, Owner applies at once, reject/cancel, approval re-checks stock, found pieces and closing statuses, supplier return 2 × ₹300 + 5% GST = ₹630 debit, stock count → write-off/found adjustments, count scope, movements append-only, every bucket reconciles with its movements; migration upgrade → downgrade → upgrade checked on Phase 3 data with real splits (7 bundles reconcile); production build passes; browser walk-through on a throwaway database (staff: adjust by code, adjust from bundle page, stock count by QR and code, finish; owner: approve, return to supplier with ₹630 debit preview, supplier balance reduced, ledger balanced) |

Phase 4 notes:
- Delivered: stock buckets on `bundles` with database checks, `stock_movements.bucket`, `stock_reservations`, `stock_adjustments` (ADJ-), `stock_counts` / `stock_count_lines` (SC-), supplier-return ledger entries; screens Stock summary, Adjustments, Stock counts (scan and count), Movements, Reservations; bundle page shows where its pieces are, its adjustments and an "Adjust stock" button; dashboard tile and quick actions for pending approvals.
- The migration back-fills `pieces_split_out` and the matching `split_out` bucket movements for bundles split in Phase 3.
- Reserved pieces can't be adjusted; release the reservation (cancel the invoice) first.
- Counts are blind: the expected number is shown only after a bundle is counted. Uncounted bundles are never adjusted.
- Next: Phase 5 (billing / POS and orders), which uses the reservation functions. Questions 2, 5, 8 and 9 in §4 are needed.
