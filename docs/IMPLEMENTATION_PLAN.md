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
| **4** ✅ | Inventory | Immutable `stock_movements`, reservations, adjustments with reason + approval, stock summary, row locking / conditional updates, no negative stock. | Movement ledger reconciles; concurrency test passes. | Q3 |
| **4b** ✅ | Catch-up (client list, §6) | Low-stock alert: reorder level per product, "Low stock" filter + dashboard tile + warning on scan. Excel (.xlsx) export on every existing list (products, suppliers, customers, purchases, bundles, stock summary, movements, adjustments, supplier ledger, supplier payments) using the list's current filters. Supplier payments allocated to purchase bills (bill-wise outstanding, oldest first by default) + supplier statement PDF. Units: product `unit` (PCS / BOX / KG …) per Q11. Responsive pass on scan, bundle, stock and count screens for phones on the shop Wi-Fi. **Done 2026-12-25 except units, which wait for Q11** (moved to Phase 5 if the answer comes then). Evidence: 111 tests pass (11 new: oldest-first and chosen-bill allocation, validation, advance, reversal, opening balance, supplier return, 4 concurrent payments never over-allocate, bills/statement permissions, low stock, export page size); migration back-fill checked on a copy with opening balances, purchases, a reversed payment and a return (balances unchanged, every supplier consistent, downgrade/upgrade clean); browser walk-through incl. Excel files opened and checked, statement PDF, and phone width 390 px (no sideways scrolling, menu closed on phones). | Tests for reorder level, export row counts = list totals, allocation never exceeds a bill; screens usable at 390 px width. | Q11 (units only) |
| **5** ✅ | Billing & orders | POS screen (large scan input, keyboard flow), invoice draft → confirm (reserve) → dispatch (sale movement) → cancel; proportional piece rate + authorised override; orders with separate order / delivery / payment status and history. **Plus (§6):** bill types per Q10 (GST tax invoice / non-GST bill of supply or estimate, each with its own automatic number series); GST % per line from the product, changeable with permission; bill shows subtotal → discount → taxable value → CGST/SGST or IGST → round-off → total, with HSN-wise tax summary; line and bill discounts with limits by role; **PDF download and print** (A4 and 80 mm thermal); **WhatsApp share** per Q12; "edit old bill" done as *amend* (cancel + re-issue linked to the original, or credit note once dispatched), drafts freely editable; customer purchase history tab; low-stock warning while billing; units in billing (Q11). **Done 2026-12-25** (branch `phase-5-billing`). Units: pieces only, a whole bundle prints as "1 box" (Q11), so no unit field was needed. Evidence: 127 tests pass (16 new): proportional part-bundle price, GST + round-off, bill discount spread and IGST, HSN summary, estimate series, staff discount limit and owner override with reason, approval kept within its terms, confirm reserves / dispatch sells / cancel releases, idempotent confirm, customer and stock required, Manager amend trail, abandoned amendment, delivery history, business isolation, 3 concurrent confirms never oversell, dashboard; migration downgrade/upgrade clean; production build; browser walk-through (billing staff, manager, owner, phone width) with stock reconciling and no console errors. | End-to-end billing acceptance tests pass, incl. tax maths, PDF content and amend trail. | Q2, Q10–Q12 |
| **6** ✅ | Payments, returns & cash | Payments, allocations across invoices, receipts, customer ledger, credit limit; goods returns with inspection, approval, settlement (offset / credit / future invoice / refund), credit notes (with GST reversal). **Plus (§6):** udhaar/credit tracking with due dates and payment reminders (WhatsApp text); cash vs online by payment method kind; **expenses and other income** (categories, payment method, bill photo optional); **cash book / cash in hand**: opening cash, cash sales and receipts, cash expenses, cash supplier payments, bank deposits/withdrawals, daily close with counted cash and difference. | Ledgers and cash book balance; return limits enforced; no duplicate settlement; day close locks the day. | Q5, Q8, Q13 |
| **6c** ✅ | Client clarifications | **Design QR** (Q17): one QR per supplier + design code, reused across purchases; bundles keep their own ID and QR; billing scans the design QR, asks the colour and pieces, and takes them from the oldest bundles first, each at its own rate; same-rate lines print as one line. Design QR list, labels and print log; scan screen shows the design. **Agents** (Q19): agent master with commission %, editable per purchase, on the value before GST; agent ledger (payable), payments (`AP-`) with reversal, statement, cash book. **Bill edit** (Q18): same number, also after dispatch, Owner / Manager only, with reason and every version kept; stock, customer balance and payments adjust by the difference (extra money becomes advance); returned pieces can't be removed; past-month GST warning. Replaces the Phase 5 amend. **Default print size** setting (Q20). **Done 2026-12-26** (branch `phase-6c-client`). Evidence: 155 tests pass (9 new + edit tests rewritten); migration upgrade → downgrade → upgrade clean, design back-fill checked on purchase data (same grouping after a round trip, no bundle left without a design); production build; browser check on a throwaway database. | Design pick never oversells and takes oldest first; agent balance = commission − payments; edited bill reconciles stock, ledger and payments. | Gap 2 (supplier's own bundle code as barcode) unanswered |
| **7** | Reports & hardening | Dashboard KPIs, sales / purchase / stock / gross-margin / returns / collections / outstanding reports (server-side filters), audit log viewer, backup + restore scripts, offline test. **Plus (§6):** daily and monthly **profit & loss** (sales − returns − cost of goods sold − expenses + other income); **GST reports**: GSTR-1 (B2B, B2C, HSN summary, credit notes), GSTR-3B summary, purchase/ITC register, all exportable; low-stock and stock-ageing reports; customer and supplier outstanding with ageing; day book; **Excel export on every report**; **automatic backup** (scheduled `pg_dump` + copy to a second disk/USB/cloud per Q14, retention, failure alert on dashboard) and a tested restore; **crash recovery** requirements below. | Acceptance tests (spec §14), P&L and GST totals match the invoices, and a restore test pass. | Q14 |
| **8** | Packaging & release | Ubuntu install script, Nginx + Gunicorn systemd units, firewall notes, update/rollback scripts, release manifest, user docs. **Plus (§6):** mobile access on the shop Wi-Fi (HTTPS on the LAN so phone cameras can scan QR codes; installable as an app/PWA); optional remote access per Q14; PostgreSQL durability settings, UPS/auto-start after power cut, documented recovery steps. | Clean-machine install, update, power-cut and restore drills verified. | Q6, Q14 |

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
| Q10 | GST and non-GST bills? | **Tax invoice + estimate.** GST tax invoice (`INV-`, from the invoice prefix) and an estimate / rough bill (`EST-`, no GST, marked "not a tax invoice"). Both reserve and sell stock the same way. |
| Q2 | Negotiated prices and discounts? | **Limits by role.** Staff may discount up to a % the Owner sets (`max_staff_discount_percent`, default 5) per line and on the whole bill. A changed rate or bigger discount needs `prices.override` (Owner) and a reason, recorded on the bill with the approver. Others may then edit the bill without going beyond the approval. |
| Q11 | Units? | **Pieces only; box = bundle.** Whole pieces, no decimal stock. A line sells a full bundle (printed "1 box") or some of its pieces. |
| Q12 | WhatsApp? | **Share the PDF manually.** The bill prints / saves as PDF (A4 or 80 mm); a WhatsApp button opens `wa.me/91…` with a ready message and the user attaches the PDF. No paid API. |
| Q13 | Edit old bills? (default announced 2026-12-25, not objected; **replaced by Q18, Phase 6c**) | **Amend before dispatch only, by Owner or Manager,** as a linked cancel-and-reissue: the corrected copy gets a new number and cancels the original when it is confirmed. After dispatch, changes go through returns / credit notes (Phase 6). The Manager role now has `invoices.create/confirm/dispatch/cancel` (migration adds them to existing Manager roles). |
| Q5 | One payment for several bills? | **Oldest first, or choose.** A receipt settles the customer's oldest unpaid bills first (by due date), or the bills the staff choose. Money left over is kept as an advance and settles the next bill automatically. A bill is owed from the moment it is confirmed (estimates too); cancelling reverses it, and money on a cancelled bill becomes advance (on an amendment it moves to the new bill first). |
| Q8 | Credit without advance; who approves? | **Block; Owner / Manager override.** Billing staff can't confirm a bill that takes the customer over their credit limit (money taken at the counter counts). Owner or Manager (`credit.override`) may confirm with a reason, recorded on the bill. Customers with no limit are not checked. |
| Q15 | Goods returns? | **Staff record, owner approves.** Billing / Manager record the return from the bill; Inventory staff inspect each item (good → available, damaged → damaged, supplier return → kept aside); Owner / Manager approve, which moves the stock and issues a credit note (`CN-`, GST reversed at the bill's rates). The value goes first to that bill's unpaid amount, the rest becomes customer credit. Cash refunds are Owner only (`returns.settle`). |
| Q16 | Day close? | **Locked; owner can reopen.** Closing a day records counted cash and the difference from expected (a note is required when they differ) and locks that day's cash entries. Only the Owner (`cashbook.reopen`) can reopen it, with a logged reason. Follow-up (25 Dec 2026): the cash book is closed *up to* the latest closed day, so a skipped day before it is locked too (no backdated cash entries, can't be closed later); days are reopened from the latest backwards. |
| Q17 | Same QR for the same company + design? (client, 26 Dec 2026) | **One design QR per supplier + design code; ask the colour.** Created when the design is first purchased from that supplier and reused after. Each bundle keeps its own code and QR (traceability, returns, partial bundles). Billing scans the design QR, picks the colour (product) and pieces; pieces come from the oldest bundles first, each bundle at its own selling rate; lines with the same rate print as one line. Existing bundles were grouped by the migration. |
| Q18 | Edit bills after confirming / dispatch? (client, 26 Dec 2026) | **Same number, Owner / Manager, reason, full history.** Replaces Q13's amend. Allowed after dispatch. The old version is kept (viewable); stock, the customer balance and payments adjust by the difference; extra money paid becomes advance. Pieces already returned can't be removed; approved credit notes keep their values. A warning is shown when the bill's month is over (the GST return may already be filed). New permission `invoices.edit` (Owner, Manager). |
| Q19 | Agents / brokers? (client, 26 Dec 2026) | **Commission % per agent; the shop pays.** The agent's % is the default and can be changed per purchase; it is worked out on the purchase value before GST and owed to the agent (agent ledger). Payments (`AP-`) and reversals like supplier payments; statement; cash payments in the cash book. |
| Q20 | A4 or thermal by default? (client, 26 Dec 2026) | **A setting.** `bill_print_format` (A4, thermal or both) in Business settings picks which print the bill and receipt screens open first. |

### Before Phases 3–6 (business — ask the shop, spec §17)

1. Are all sarees in a bundle the same design/value, or can a bundle be mixed?
2. ~~Negotiated bundle prices?~~ Answered: limits by role, override with reason (Q2).
3. ~~When is stock deducted?~~ Answered: reserve at confirmation, deduct at dispatch (P4a).
4. Is GST invoicing required, and with which registration/tax setup?
5. ~~One payment for several bills?~~ Answered: oldest first or chosen; extra is an advance (Q5).
6. How many computers, simultaneous users and printers (and which label printer model)?
7. Is supplier payment / supplier ledger tracking needed in release 1?
8. ~~Credit without advance?~~ Answered: limit blocks staff; Owner / Manager override with reason (Q8).
9. Hindi UI, English UI, or both?
10. ~~GST and non-GST bills?~~ Answered: tax invoice + estimate (Q10).
11. ~~Units?~~ Answered: pieces only; box = bundle (Q11).
12. ~~WhatsApp?~~ Answered: share the PDF manually (Q12).
13. ~~Edit old bills?~~ Default applied: amend before dispatch by Owner/Manager; credit note after (Q13). Day limit not set; tell us if one is wanted.
14. Backup and access: where should the automatic backup be copied (second disk, USB, Google Drive)? Must the owner see the system from outside the shop (mobile data), or only on the shop Wi-Fi?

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

| 5 | Done 2026-12-25 (branch `phase-5-billing`) | 127 backend tests pass (16 new; see the Phase 5 row in §3); migration upgrade → downgrade → upgrade clean; production build passes; browser walk-through on a throwaway database: billing staff scan by code, duplicate and unknown scans, discount over the limit blocked, Ctrl+S / F9, confirm reserves; print A4 and 80 mm; WhatsApp link with the customer's number; manager marks ready, dispatches by transport (LR, vehicle) and delivered; owner bills another state with a changed rate and reason (IGST); manager amends it (INV-00002 cancelled, replaced by INV-00003); estimate EST-00001; bills, orders and customer history lists; phone width 390 px; stock reconciles, no console errors |

Phase 5 notes:
- Delivered: `invoices` (doc type, three statuses, customer snapshot, totals, override, delivery details, amend link), `invoice_lines` (bundle, pieces, list price, rate, discounts, HSN / GST, tax, cost, reservation), append-only `invoice_events`; `business_settings.max_staff_discount_percent`; `EST-` series. Screens: New bill (counter / POS with scan box, F2 / Ctrl+S / F9, live totals, low-stock warning, override panel), Bills, Orders & delivery, bill page (statuses, items, HSN summary, history, dispatch / delivery / amend / cancel, WhatsApp), print page (A4 and 80 mm), customer page with purchase history; dashboard tile "Sales today" and quick actions.
- Fixed while building: locking reads (`SELECT … FOR UPDATE`) now refresh rows already loaded in the session (`populate_existing`). Without it, confirming two bills for the same bundle at the same moment could both succeed on stale counts. Found by the new concurrency test; applied to every locking read.
- Default roles: Billing Staff can bill and confirm but not dispatch, cancel or amend; Manager can do all four; only the Owner has `prices.override`. The Owner can grant dispatch to Billing Staff in Roles if the counter hands goods over itself.
- Payment status stays "Unpaid" until Phase 6 (receipts, allocation, customer ledger, credit limit).
- On a phone the bill's line table scrolls sideways for rate / discount; the counter is meant for a PC with a scanner.
- Next: Phase 6 (payments, returns, cash book). Questions 5, 8 and 9 in §4 are needed.

| 6 | Done 2026-12-25 (branch `phase-6-payments`) | 145 backend tests pass (18 new; the last added with the documentation fixes: the cash book is closed up to the latest closed day, a skipped day is locked, reopen goes backwards): receipt pays oldest first; chosen bill then advance used by the next bill; reversal reopens the bill; money taken at the counter; credit limit blocks staff, manager overrides with reason; cancel frees money and amend moves it to the new bill; concurrent receipts never over-allocate; receivables, overdue and statement; opening balances posted; inventory staff can't see accounts; return inspection → approval → stock buckets + credit note + GST reversal; return credit becomes advance and only the Owner refunds; cancelled draft return frees its pieces; expenses, cash book and day close (lock, note on difference, reopen); expense reversal and bill photo; cash book hidden from billing / inventory staff. Migration upgrade → downgrade → upgrade clean, and the back-fill checked on Phase 5 data (opening debts and advances, confirmed bills, cancelled bills left out, advance applied to the oldest bill, ledger trigger back). Production build passes. Browser walk-through on a throwaway database: billing staff blocked by the credit limit, then confirm with money received now; receive payment from the bill; owner receives a payment with chosen bills; receipt A4 / 80 mm / WhatsApp; statement; outstanding by customer and by bill; return recorded by billing, inspected by inventory, approved by manager (CN-00001, ₹1,418 taken off the bill); credit note PDF; accounts staff expense with photo, bank deposit, day close short ₹20 with note, entries locked (409), owner reopens; dashboard tiles; phone width; no console errors |

Phase 6 notes:
- Delivered: `customer_ledger_entries` (append-only), `customer_payments` (RCT-), `customer_allocations`, `customer_refunds` (RF-), `goods_returns` / `goods_return_lines` (GR-, CN-), `expense_categories`, `expenses` (EXP- / INC-, optional photo or PDF up to 5 MB), `cash_transfers` (CT-), `day_closes`; `business_settings.opening_cash` / `cash_start_date`; credit-override fields on bills. Screens: Outstanding (by customer and by bill, WhatsApp reminder), Receipts & refunds, receipt print (A4 / 80 mm), customer page with balance cards and Bills / Ledger / Purchase history / Receipts / Returns tabs, customer statement, bill page payment card and "Return goods", confirm dialog with "Received now" and the credit-limit override, Goods returns list and detail (inspect, approve, cancel, refund), credit note print, Expenses & income (categories, photo), Cash book (entries, collections cash vs online, bank deposit / withdrawal, close, reopen); dashboard tiles To collect / Collected today / Cash in hand and quick actions.
- New permissions: `credit.override`, `expenses.view/manage`, `cashbook.view/manage/reopen`. Accounts Staff no longer has `returns.settle` (refunds are Owner only); Billing Staff gains `ledger.view`, `returns.view/create`; Inventory Staff gains return inspection.
- The migration posts existing customers' opening balances and confirmed bills to the new ledger and applies opening advances to the oldest bills.
- The cash book is worked out from cash-kind payments, expenses and transfers; nothing is stored twice. Set the opening cash and start date in Business settings before closing the first day; they lock after that. The cash book is closed up to the latest closed day: cash entries dated on or before it are refused, including on a skipped day, so a closed day's figures never change; the Owner reopens from the latest closed day backwards.
- Uploaded bill photos are stored under `instance/uploads/<business>/expenses/` (not in git). Include that folder in backups (Phase 7).
- Next: Phase 7 (reports, backup). Questions 9 and 14 in §4 are needed.


| 6c | Done 2026-12-26 (branch `phase-6c-client`) | 155 backend tests pass (9 new in `test_phase6c.py`, the amend tests rewritten as edit tests): one design QR per supplier + design, reused on the next purchase and kept apart for another supplier; FIFO pick across bundles and colours, never more than available; design labels and print log; agent commission on the value before GST, payment, reversal and balance; clearing the agent; edit before dispatch (reservations) and after dispatch (sold ↔ available) keeping the number; returned pieces can't be removed; paid money moves to the new amount and the excess becomes advance; edit changing the customer, with the credit limit; edit needs Owner / Manager and a reason; versions append-only; abandoned edit leaves the bill intact; print format setting. Migration upgrade → downgrade → upgrade clean on a copy with purchase data; the design back-fill gives the same grouping after a round trip and no bundle without a design. Production build passes. Browser check on a throwaway database: Design QRs list and labels, scan a design QR (colours, oldest bundle marked), bill editor design pick (15 pcs taken as 10 + 5 from the two oldest bundles), edited bill with version banner and history, agents list and page, purchase editor with agent, settings print size; no console errors |

Phase 6c notes:
- Delivered: `design_qrs` (+ `bundles.design_qr_id`, design rows in `qr_print_logs`), `agents`, `agent_ledger_entries` (append-only), `agent_payments` (AP-), purchase `agent_id` / `commission_percent` / `commission_amount`, `invoice_revisions` (append-only) with `invoices.revision_no` / `revised_at` / `revised_by_id`, customer ledger entry type `invoice_revision`, `business_settings.bill_print_format`, permission `invoices.edit`. Screens: Design QRs (list, detail, print), scan screen and bill editor read design QRs, label printing uses the design QR by default; Agents list and page (ledger, purchases, payments, statement); purchase editor agent + commission; bill page "Edit bill", "Earlier versions", edit history; bill editor edit mode; settings "Bill print size".
- `POST /invoices/{id}/amend` is gone; use `/edit` and confirm with `edit_reason`. Bills amended in Phase 5 keep their cancelled / replacement pair.
- The migration groups existing bundles into design QRs by supplier + design code (or product SKU when there is no design code).
- Open: gap 2 (scanning the supplier's own bundle code / barcode) has no answer from the client; the design QR probably covers it. Ask before building.
- Next: Phase 7 (reports, backup). Questions 9 and 14 in §4 are needed.
---

## 6. Client requirements (WhatsApp list) — traceability

Checked against what is built (Phases 1–6c), not only the spec. ✅ built · 🟡 partly built · ❌ not built yet · ⏭ belongs to a later phase.

| Client requirement | Built so far | Status | Where it goes |
|---|---|---|---|
| GST and non-GST bills | GST tax invoice (`INV-`) and non-GST estimate (`EST-`), each numbered automatically (Q10). | ✅ | Phase 5 |
| Automatic invoice number | Row-locked numbering per business: INV- (prefix in settings), EST-, PUR-, SP-, B-, ADJ-, SC-. | ✅ | Phase 5 |
| Item name, code, qty, rate, total | Purchase lines and bill lines (design, bundle code, HSN, pieces / box, rate per piece, total). | ✅ | Phase 5 |
| Discount option | Line % and bill amount discounts; staff limit with owner override and reason (Q2). | ✅ | Phase 5 |
| Select GST percentage | GST rate on products, copied to purchase and bill lines; IGST vs CGST + SGST by state. | ✅ | Phase 5 |
| GST shown separately after subtotal | Bill: amount → discount → taxable value → CGST/SGST or IGST → round-off → total, plus HSN-wise summary and amount in words. | ✅ | Phase 5 |
| Download / print PDF bills | Bill print page, A4 and 80 mm thermal; "Save as PDF" from the browser. | ✅ | Phase 5 |
| View old bills | Bills list with search and filters (type, statuses, customer, dates), Excel export; bill page. | ✅ | Phase 5 |
| Edit old bills | Drafts editable; confirmed bills edited by Owner / Manager with the same number, also after dispatch, reason and every version kept (Q18, Phase 6c); goods returns with credit notes (Q15). | ✅ | — |
| Same QR for same company + design | One design QR per supplier + design; billing takes pieces oldest bundle first (Q17, Phase 6c). | ✅ | — |
| Agent commission | Agents with commission %, per-purchase commission, agent ledger, payments, statement (Q19, Phase 6c). | ✅ | — |
| Share bills on WhatsApp | WhatsApp button opens the customer's chat with a ready message; the PDF is attached by hand (Q12). Also receipts, credit notes, statements and payment reminders. | ✅ | — |
| Stock updates automatically | Posting, split, adjustments, counts; bills reserve on confirm and sell on dispatch; reconcile check. | ✅ | — |
| Low-stock alert | Reorder level per product; "Low stock" filter; dashboard count; warning on scan and while billing. | ✅ | — |
| Product-wise purchase and selling rates | Per bundle and per piece, cost hidden from billing staff. | ✅ | — |
| PCS, BOX, KG units | Pieces only; a whole bundle prints as 1 box (Q11). KG not needed. | ✅ (as decided) | — |
| Customer name and mobile | Customer master with phone, GSTIN, credit limit. | ✅ | — |
| Customer purchase history | Customer page with all their bills (filters, export). | ✅ | Phase 5 |
| Customer outstanding / payment history | Customer ledger, balance, overdue, bills with paid / due, receipts, statement PDF. | ✅ | — |
| Supplier details and purchase history | Supplier page, purchases filter by supplier. | ✅ | — |
| Supplier payment and outstanding | Ledger, running balance, payments + reversal, returns as debit notes; payments settle bills (oldest first or chosen), advances, bill-wise outstanding with age, supplier statement PDF (4b). | ✅ | Ageing report Phase 7 |
| Daily income and expenses | Expenses and other income with categories, method and optional bill photo; monthly totals. | ✅ | Reports in Phase 7 |
| Cash vs online payment separation | Payment method kind on every receipt, refund, expense and supplier payment; collections split cash / online on the cash book and dashboard. | ✅ | Reports in Phase 7 |
| Daily/monthly profit and loss | Stock value at cost only. | ❌ | Phase 7 |
| Total sales and purchases | Sales today, collections today, purchases on the dashboard. | 🟡 | Phase 7 (period reports) |
| Udhaar / credit tracking | Credit limit enforced at confirm (override with reason), due dates, overdue days, WhatsApp reminders. | ✅ | — |
| Cash in hand | Cash book: opening, cash in / out, expected, day close with counted cash and difference, reopen by Owner. | ✅ | — |
| Daily/monthly sales reports | — | ⏭ | Phase 7 |
| Purchase and stock reports | Purchase list, stock summary, movements, reconcile (on screen). | 🟡 | Phase 7 (report pages + export) |
| Profit/loss report | — | ❌ | Phase 7 |
| GST report | — | ❌ | Phase 7 (GSTR-1, 3B, ITC register) |
| Customer outstanding report | Outstanding page (by customer / by bill, overdue, over limit) with Excel export. | ✅ | Ageing buckets in Phase 7 |
| Login and password | Argon2id, rate limit, admin reset. | ✅ | — |
| Admin/staff permissions | Roles + permissions, per-business scope, approvals. | ✅ | — |
| Automatic backup | — | ⏭ | Phase 7 (Q14) |
| Excel data export | Excel button on every list, using the screen's filters (4b). | ✅ lists / ⏭ reports | Phase 7 (reports) |
| Mobile and computer access | Checked at phone width (390 px): no sideways scrolling, menu closes after a tap (4b). LAN only; no camera scan. | 🟡 | Phase 8 (HTTPS on LAN, PWA, remote per Q14) |
| Data survives a software crash | Every money/stock change is one DB transaction; idempotency keys stop double posting; append-only ledgers; reconcile check. No backup/restore or recovery plan yet. | 🟡 | Phase 7 (backup, restore test) + Phase 8 (power-cut drill) |

### Crash and data-loss requirements (added to Phases 7–8)

- No lost committed work: PostgreSQL `fsync` and `synchronous_commit` stay on; every bill, payment and stock change is one transaction (already true).
- Recovery point: automatic backup at least daily plus on shutdown, kept 30 days, with a second copy off the machine (Q14). Target: lose at most one day's data if the disk dies; nothing if only the app crashes.
- Recovery time: restore script brings a new PC back within 1 hour; restore tested before go-live and every quarter.
- After a power cut the database, API and web server start by themselves; the UI retries and idempotency prevents duplicates.
- Dashboard shows the last successful backup and warns if it is older than 24 hours.
