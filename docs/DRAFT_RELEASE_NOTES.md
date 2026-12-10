# Draft Release Notes — Financial Reliability & Invoice Reconciliation Release

> [!WARNING]
> **DRAFT ONLY — NOT PUBLISHED.** No Git tag has been created, no GitHub release has been published, and no code has been pushed or deployed to production yet. Live production remains on commit `f0062fe`.

---

## 1. Release Summary

This release hardens the boundary between probabilistic AI extraction and deterministic financial execution in **Bridge Invoice Intelligence**. Following the multi-attachment Gmail rehearsal on production baseline `f0062fe`, a full read-only audit surfaced 18 downstream normalization, validation, discount-modeling, expenditure-lookup, timestamp, and UI presentation defects (none caused by AI hallucination). This candidate resolves all 18 items plus PDF-backed `NOT_PAYABLE_MARKING` protection, expands automated test coverage from `234` to **`248` passing tests**, and verifies zero-inference historical reconciliation on an isolated copy of all 9 production invoices (`₦0.00` additional spend).

## 2. Production Baseline (`f0062fe`)

- **Hosted baseline:** `f0062fe` (`https://bridge.faloyesamuel.com`), `web` and `worker` healthy (`0` restarts), service-scoped credential mounts intact.
- **Canonical inventory:** `9` canonical invoices (`7` administrator, `2` reviewer; Reviewer Job #1 expired under 24-hour retention).
- **Financial baseline:** `9` settled inference attempts, `10,084` total tokens, **`₦13.39`** hosted expenditure (`₦10.19` administrator, `₦3.20` reviewer; Gmail channel `₦8.74`), `0` unpriced attempts, `0` outstanding financial commitments, **`₦1,967.58`** live Wekoya spendable credit (`15` requests).

## 3. Rehearsal & Historical Audit Findings

- **Gmail 3-PDF rehearsal (`Norvessa`, `Tavren`, `Meridale`):** Multi-PDF ingestion, SHA-256 deduplication, sequential execution under `GLOBAL_MAX_CONCURRENT_JOBS = 1`, and provider ledger settlement (`+₦4.69` to the single kobo) all succeeded — but comma-formatted amounts (`"50,000.00"`) broke monolithic `Decimal(value)` parsing, collapsing arithmetic validation to `ARITHMETIC_UNCHECKABLE`, masking Tavren's genuine `+₦1,500.00` VAT error, excluding `₦216,500.00` from Gmail Review totals, dropping `₦` symbols in the UI, leaving `"10 December 2026"` unformatted, and repeating missing-field observations.
- **Revalo Event Hire (`REH/26/500`, Native Batch):** The original PDF prints an explicit `₦6,000.00` pre-tax discount (`61,000 − 6,000 = 55,000`; `7.5% × 55,000 = 4,125`; `55,000 + 4,125 = 59,125`, `₦0.00` error), but the frozen v1 16-field contract had no discount field — causing false `-₦450` tax and `-₦6,000` total errors. Separately, Revalo's reconciled `₦0.87` native batch charge in `usage.sqlite` displayed as `Unavailable` in Details, Under the Hood, and CSV because those views read stale `processing_outcomes` instead of the authoritative ledger.
- **Additional operational findings:** Invoice tables lacked persisted WAT `Processed at` timestamps; Gmail Scan Controls mixed stale `manual_counts` onto `0`-count scheduled runs; Under the Hood rendered browser-local times without calendar dates; and narrow `NOT_PAYABLE_MARKING` regex matching missed compound markings on Revalo and Arovia.

## 4. Key Engineering Changes

- **Shared Deterministic Normalization (`app/financial_normalization.py`):** Exact `Decimal` money parsing (commas, spaces, matching currency symbols/prefixes, valid zeros, signed discounts, rejecting malformed/ambiguous/conflicting-currency inputs), percentage parsing (`7.5%`, `7.5 %`, `0%`), ISO-4217 currency normalization, unambiguous date normalization (`DD Mon YYYY`, preserving ambiguous `04/12/2026` verbatim), observation deduplication, explicit `NOT PAYABLE` PDF evidence detection (excluding negated phrases), and SHA-256-verified PDF discount extraction.
- **Independent 4-State Financial Validation (`app/financial_validation.py`):** Independently evaluates `lines_match`, `subtotal_matches`, `discount_matches`, `taxable_amount_matches`, `tax_matches`, and `total_matches` with explicit `passed`, `failed`, `uncheckable`, and `not_applicable` states and `ROUND_HALF_UP` `Decimal` math.
- **Backward-Compatible v2 Discount Contract (`app/invoice_contract.py`, `app/background_worker.py`):** Preserves frozen v1 16-field `InvoiceExtraction` verbatim while adding `InvoiceExtractionV2`, `bridge_schema_v2()`, `PROMPT_V2`, and `validate_extraction()` (strict `extra="forbid"` on both v1 and v2).
- **Explicit Policy & `NOT_PAYABLE_MARKING` Protection (`app/invoice_policy.py`, `app/processing_engine.py`, `app/native_batches.py`):** Explicit deterministic checks for `supplier_tax_id`, `due_date`, and PDF + observation `NOT_PAYABLE_MARKING` (`payment_restriction = "not_payable"`, `review_priority = "high"`).
- **Authoritative Ledger Cost Resolution (`app/usage_ledger.py`, `app/portal.py`, `app/invoice_interpretation.py`):** Workspace- and role-scoped `UsageLedger.job_expenditure()` and `workspace_job_costs()` resolve Revalo's `₦0.87` reconciled batch charge consistently across `/portal/state`, `/portal/documents/{id}`, Under the Hood `summary_view`, and `/portal/report` CSV exports while preventing numeric `job_id` collisions across roles.
- **Persisted WAT Lifecycle Timestamps & UI Fixes (`app/portal_analytics.py`, `app/portal.html`, `app/background_worker.py`):** Sortable `Processed at (WAT)` column across Admin and Reviewer tables, full Details timestamps (`Received at`, `Processing started at`, `Processed at`, `Last seen`, separate `Revalidated at`), CSV timestamp columns, separated scheduled vs manual Gmail scan lines, WAT date+time Under the Hood trace formatting, winning-fence `timing.claim`, and deduplicated Bridge observations.
- **Additive Schema Migrations & Zero-Inference Historical Revalidation (`app/job_repository.py`, `app/historical_revalidation.py`):** Adds `extraction_supplements` and `revalidation_history` (with atomic CAS concurrency guard and reviewer retention scrubbing under `PRAGMA secure_delete = ON`) and an operator-only CLI (`dry-run` default) implementing approved Option A verified PDF supplements.

## 5. Verification Evidence (Local & Isolated Only — `₦0.00` Additional Spend)

- **Automated Regression Suite:** **`248 passed`** (`+14` new tests in `tests/test_financial_reliability.py`, `0` failures, `0` live Wekoya requests). Includes 6 new isolated synthetic fixtures in `evaluation/reliability_fixtures/` (`Orvellan`, `Cendrix`, `Velmora`, percentage pre-tax discount, post-tax discount, `NOT PAYABLE` synthetic) while keeping the frozen 20-case `evaluation/manifest.csv` and 7 private holdouts untouched.
- **Isolated 9-Invoice Production Snapshot Dry-Run, Apply & Replay (`0` production DB writes, `0` Bridge calls, `₦0.00`):**
  - `canonical_total = 9` (`7` admin, `2` reviewer), `eligible = 8`, `skipped_retention_expired = 1` (Reviewer Job #1 redacted placeholder preserved untouched), `supplements_proposed = 1` (Revalo Job #3 `"Discount 6000.00"`), `routing_changes_required = 0`.
  - Isolated apply updated `8` eligible jobs and recorded `1` supplement; immediate replay reported `would_change = 0`, `applied = 0`, `already_current = 8` (100% idempotent).
  - Gmail Review aggregate rose from `₦241,090.00` (`3 unavailable`) to **`₦457,590.00`** (`0 unavailable`); Revalo Details/Under the Hood/CSV resolved **`₦0.87`**; `usage.sqlite` remained byte-identical (`9` attempts, `10,084` tokens, `₦13.39`).
- **Local Responsive Browser Verification (Chromium Playwright):** Verified Public `/`, Admin, and Reviewer views at **390, 768, and 1440 px** (`0` console/page errors, `0` horizontal overflow, reviewer HTTP `403` isolation, `0` Bridge calls).
- **Environment & Compose Audit:** Zero environment variable or Compose changes required (all 79 Coolify assignments and 4 blank shared sensitive credential fields remain identical).

## 6. Known Limitations & Rollback Notes

- **Live Bridge API v2 compatibility unverified:** `PROMPT_V2` and `InvoiceExtractionV2` have been verified via deterministic unit/integration mocks only; live Bridge multimodal extraction under the v2 schema requires a separately authorized controlled live test after rollout.
- **Unsupported commercial structures remain `Human Review`:** Multi-component tax schedules (such as Zaveli's VAT + 2% levy), tax-inclusive line prices, mixed-currency invoices, withholding tax, and ambiguous stacking discounts route deterministically to `04_Human_Review`.
- **Reviewer retention timing:** Reviewer Job #2 (`Arovia`) approaches its 24-hour retention expiry at `10 Dec 2026, 11:54:13 AM WAT`; historical revalidation rechecks retention eligibility live at execution time and never reconstructs expired reviewer data.
- **Safe rollback:** Database changes are strictly additive (`extraction_supplements`, `revalidation_history`), and every revalidated job stores its exact prior decision in `revalidation_history.previous_decision_json`. Never blindly restore an older SQLite backup if any post-deployment billable inference or reservation occurred; see [Historical Revalidation Runbook](HISTORICAL_REVALIDATION_RUNBOOK.md).
