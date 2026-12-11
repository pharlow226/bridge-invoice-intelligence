# Global Expenditure Safeguards and Cross-Role Concurrency Protection

10 December 2026

This document records the architecture, accounting contract, security boundaries, configuration, verification evidence, and rollout procedure for application-wide Bridge expenditure safeguards and cross-role concurrency protection.

## Scope and architectural principle

All direct and native batch inference admissions across administrator and reviewer workspaces pass through one authoritative SQLite ledger (`usage.sqlite`, table `usage_attempts`) using atomic `BEGIN IMMEDIATE` write transactions (`timeout=30`, `PRAGMA busy_timeout=30000`, WAL journal mode). No secondary admission ledger, cache, or external broker is introduced.

> **Important boundary:** These safeguards are **application-level admission limits** governing inference requests submitted by Bridge Invoice Intelligence. They are **not** guaranteed provider-side hard spending caps and cannot govern external Wekoya Playground sessions, other API keys, or third-party account activity.

## Configured production limits

All limits are integer-validated at startup (`app/runtime_settings.py`) and fail fast on missing, zero, negative, non-integer, or inconsistent settings (`monthly < daily`, `reservation > min(workspace_daily, global_daily)`). All monetary calculations use exact integer minor units (kobo) with zero floating-point arithmetic.

| Safeguard | Administrator | Reviewer (per workspace) | Global platform | Environment variable(s) |
| --- | --- | --- | --- | --- |
| Daily expenditure limit (WAT) | ₦50 (`5,000` kobo) | ₦35 (`3,500` kobo) | ₦100 (`10,000` kobo) | `ADMIN_DAILY_BUDGET_NGN`, `DEMO_DAILY_BUDGET_NGN`, `GLOBAL_DAILY_BUDGET_NGN` |
| Monthly expenditure limit (WAT) | ₦500 (`50,000` kobo) | ₦350 (`35,000` kobo) | ₦1,000 (`100,000` kobo) | `ADMIN_MONTHLY_BUDGET_NGN`, `DEMO_MONTHLY_BUDGET_NGN`, `GLOBAL_MONTHLY_BUDGET_NGN` |
| Max concurrent inference jobs | 1 | 1 | 1 | `ADMIN_MAX_CONCURRENT_JOBS`, `DEMO_MAX_CONCURRENT_JOBS`, `GLOBAL_MAX_CONCURRENT_JOBS` |
| Daily submission / upload quota | 10 | 5 | Enforced via per-role quotas | `ADMIN_DAILY_SUBMISSION_LIMIT`, `DEMO_MAX_FILES_PER_DAY` |
| Initial reservation per item | ₦7 (`700` kobo) | ₦7 (`700` kobo) | Shared reservation accounting | `ADMIN_RESERVATION_NGN`, `DEMO_RESERVATION_NGN` |

### Reservation calibration (₦7) and input-size parity

All three intake channels enforce equivalent document limits (`DEMO_MAX_FILE_SIZE_MB=5` -> `5,000,000` bytes and `DEMO_MAX_PDF_PAGES=5` pages):
- **Portal uploads (administrator and reviewer):** `app/portal.py` checks `settings.max_file_bytes` and `validate_pdf(content, settings.max_pages)`.
- **Gmail intake (administrator):** `app/gmail_intake.py` enforces `max_bytes=settings.max_file_bytes` and `validate_pdf(pdf, settings.max_pages)`.
- **Google Drive intake (administrator):** `app/demo_worker.py` enforces `0 < int(size) <= settings.max_file_bytes` and `validate_pdf(document, settings.max_pages)` whenever `ADMIN_INVOICE_ADMISSION=authorized` (and hash allowlist in `demo` mode).
- **Output token ceiling:** `app/bridge_client.py` hard-caps `"max_tokens": 1500` on both direct and native batch requests.

Verified catalogue pricing for `gemini-3.5-flash-lite` is ₦471.90 / 1M input tokens and ₦3,932.50 / 1M output tokens (`1,500` output tokens = ₦5.90 max output cost). Observed hosted invoices cost ₦1.45–₦1.75 (direct) and ₦0.87 (native batch). Modeled catalog estimates place worst-case single-page direct inference at 1,500 output tokens around ~₦6.29, typical 5-page direct inference around ~₦3.90, and dense 5-page direct PDFs at 1,500 output tokens around an **estimated** ~₦7.83–₦9.68 depending on input tokenization density. These figures are modeled estimates based on published token rates and are **not** guaranteed maximum provider charges. Native batch inference (50% discount) is estimated well below ₦7 even on dense 5-page PDFs (~₦3.92).

- **Administrator & reviewer alignment:** ₦7 (`700` kobo) covers typical direct and batch runs without starving allowances and aligns cleanly with the reviewer daily cap (`5 × ₦7 = ₦35`).
- **Overrun behavior and documented limitation:** Because ₦7 is an initial reservation rather than a provider-enforced cap, a dense 5-page PDF admitted against the final ₦7 of a daily budget can settle above the daily limit (for example, an estimated ~₦7.83 or more on that final item). On settlement, the actual reported amount immediately replaces the ₦7 hold (no double counting), drives remaining daily allowance to `₦0.00` (`max(0, limit - committed)`), and debits the full actual amount from monthly and global allowances immediately. Operators can raise `ADMIN_RESERVATION_NGN` / `DEMO_RESERVATION_NGN` (e.g., to `10`) without code changes if dense 5-page documents become common.

### Concurrency unit and unresolved-outcome trade-off

Concurrency is measured **per invoice inference item** (`state IN ('reserved', 'uncertain')`), not per HTTP batch envelope. Under `GLOBAL_MAX_CONCURRENT_JOBS=1`, a multi-item native batch cannot bypass global concurrency or claim multiple simultaneous slots.

> **Deliberate financial safety trade-off:** Because `GLOBAL_MAX_CONCURRENT_JOBS=1` counts unresolved `uncertain` attempts across all workspaces, a single unresolved `uncertain` inference (for example, an unconfirmed post-dispatch timeout or ambiguous HTTP rejection) intentionally occupies the global execution slot and pauses new inference across **both** administrator and reviewer roles until safely reconciled. Discovery, duplicate detection, PDF access, and routing of already-extracted jobs continue unaffected while inference remains paused.

## Atomic admission, settlement, and recovery lifecycle

Admission (`UsageLedger.reserve` and `UsageLedger.reserve_batch`) acquires a SQLite `BEGIN IMMEDIATE` write lock and validates in deterministic order:

1. Reviewer enablement / live inference / batch switch / administrator kill switch (`demo_control.paused`).
2. Canonical job uniqueness (`(workspace, job)` or `attempt` with `state != 'released'`).
3. Daily submission/upload count quota (`ADMIN_DAILY_SUBMISSION_LIMIT` or `DEMO_MAX_FILES_PER_DAY`).
4. Role/workspace active concurrency and global active concurrency (`GLOBAL_MAX_CONCURRENT_JOBS`).
5. Workspace daily and monthly committed expenditure, then global daily and monthly committed expenditure (`reported + outstanding_reservations + unresolved_commitments + needed_reservation <= limit`).

| Event / failure mode | Job state | Ledger state | Execution slot | Financial hold | Auto-retry? |
| --- | --- | --- | --- | --- | --- |
| Reservation admitted (direct or batch) | `claimed` / `submitting` | `reserved` | Occupied (1 per item) | Held (`estimate` kobo) | N/A |
| Successful direct / priced batch reply | `extracted` -> `routed` | `reported` | Released | Replaced by actual `reported` kobo | Never |
| Malformed extraction with provider billing evidence | `extracted` -> `05_Failed` | `reported` | Released | Replaced by actual `reported` kobo | Never |
| Unpriced completed reply (e.g., multi-item batch without item cost) | `extracted` -> `routed` | `unpriced` | Released | Retained (`MAX(estimate, estimated_cost, fallback_reserve)`) until reconciled | Never |
| Proven local pre-dispatch rejection (`unsupported_or_empty_document`, zero HTTP request sent) | `uncertain` (`rejected_before_billing=true`) | `released` | Released | Released (`0` kobo) | Never (requires review) |
| Post-dispatch HTTP error WITH explicit confirmed `cost_ngn` | `uncertain` | `reported` | Released | Replaced by actual `reported` kobo | Never (requires review) |
| Post-dispatch HTTP `400, 401, 402, 403, 422, 429, 5xx` without explicit `cost_ngn`, or timeout / transport error (direct & native batch) | `uncertain` | `uncertain` (**fail closed**) | Retained across restarts | Retained (`MAX(estimate, estimated_cost, fallback_reserve)`) | Never (requires reconciliation) |
| Worker crash before submission intent (`queued` direct or `claimed` batch intent) | `queued` | `released` (via `recover_workspace` / batch `poll`) | Released | Released (`0` kobo) | Resumes safely from queue |
| Worker crash after submission intent (`submitting` -> expired `uncertain`) | `uncertain` | `uncertain` | Retained across restarts | Retained across restarts | Never |
| Worker crash after `record_extraction` and before `record_response` | `extracted` -> `routed` on recovery | `reserved` -> `reported` on recovery (idempotent) | Released once settled | Replaced by saved `receipt` cost | Never (reuses saved extraction) |

## WAT period attribution and rollover policy

- Reporting boundaries follow `APP_TIMEZONE` (`Africa/Lagos`, WAT = UTC+1).
- Settled expenditure (`state IN ('reported', 'reconciled')`) remains permanently attributed to the attempt's original WAT admission `day` (`substr(day, 1, 7)` for month), while the additive `settled_at` column records exact settlement time. Delayed batch settlement therefore never distorts the settlement day's daily total.
- Outstanding reservations (`reserved`) and unresolved financial commitments (`uncertain`, `unpriced`) count toward **both** current daily and current monthly committed spend across WAT day and month rollovers until settled, reconciled, or released.
- Execution slots (`reserved`, `uncertain`) remain occupied across rollover and restarts until terminal; `unpriced` releases its execution slot because provider processing completed, while retaining its conservative financial commitment.

## Deferred processing and non-billable availability

When admission is blocked by workspace or global limits, queued invoices are **deferred**, never marked failed:

- Discovery (`drive`, `gmail`), portal uploads, SHA-256 duplicate detection, protected PDF downloads, invoice reporting, CSV export, and Drive routing of already-`extracted` jobs continue operating normally.
- Workers run a read-only `UsageLedger.check_admission(...)` preflight before external Drive moves/downloads or claim churn.
- `job_deferrals` records the current deferral state per queued job and emits a single `deferred` execution event only when `(code, scope, reason)` changes, preventing event spam across 5-second worker polls.
- Manual controls (`Process Now`, `batch_submit`) enter the same worker queue and cannot bypass admission safeguards.
- Deferred invoices automatically resume once concurrency slots or WAT allowances become available, clearing their deferral record upon submission.

## Security and workspace isolation

- Reviewer APIs (`/portal/state`, `/portal/config`, `/portal/documents/{id}`, `/portal/traces/{ref}`, `/portal/analytics/*`) expose only the authenticated reviewer's own workspace limits, reported spend, reservations, and remaining workspace allowance (`daily_remaining_minor` and `monthly_remaining_minor` are strictly workspace-scoped, never `min(workspace, global)`).
- Any global deferral (`scope == 'global'`) affecting a reviewer is sanitized server-side (`sanitize_deferral` / `AdmissionDenied.public_for("reviewer")`) to generic `PLATFORM_CAPACITY` without revealing administrator expenditure, global totals, or Wekoya credit.
- Administrator endpoints (`/portal/admin/usage`, `/portal/admin/wekoya-account`, `/portal/admin/operations`) enforce server-side administrator authentication (`401` anonymous, `403` reviewer).
- `/portal/admin/usage` returns the additive `protection` snapshot powering the **Expenditure Protection** panel on Bridge Expenditure while keeping **Wekoya Account** visually and semantically separate.

## Additive schema changes (restart-safe, backward-compatible)

1. `usage.sqlite` (`usage_attempts`): adds nullable column `settled_at INTEGER` (`ALTER TABLE ... ADD COLUMN`) and covering index `usage_attempts_admission(state, role, workspace, day)` (`CREATE INDEX IF NOT EXISTS`) idempotently inside a `BEGIN IMMEDIATE` startup transaction. Existing historical `reported`, `reconciled`, `unpriced`, `reserved`, and `uncertain` rows remain intact (`settled_at` defaults to `NULL` for historical rows, while all accounting and reporting queries use `day` and `state` and require no backfill).
2. Workspace `jobs.sqlite`: adds table `job_deferrals(job_id PRIMARY KEY, code, scope, reason, deferred_at, updated_at)` (`CREATE TABLE IF NOT EXISTS`) idempotently on startup. Read-only analytics queries guard table lookups via `sqlite_master`.

## Environment and Compose changes

Six variables were added to `compose.yaml` (`x-reviewer` shared anchor for `web` and `worker`), `.env.example`, local `.env`, `.env.coolify`, and `.env.coolify.final`:

- `GLOBAL_DAILY_BUDGET_NGN=100`
- `GLOBAL_MONTHLY_BUDGET_NGN=1000`
- `GLOBAL_MAX_CONCURRENT_JOBS=1`
- `DEMO_DAILY_BUDGET_NGN=35`
- `DEMO_MONTHLY_BUDGET_NGN=350`
- `DEMO_RESERVATION_NGN=7`

Both Coolify profiles grew cleanly from 73 to 79 runtime-only (`# coolify: literal buildtime=false runtime=true`) assignments with zero duplicate keys, 100% Compose interpolation coverage, and all four sensitive keys (`ADMIN_PASSWORD`, `DEMO_PASSWORD`, `SESSION_SECRET`, `WEKOYA_API_KEY`) left blank.

## Verification evidence (local and mocked; zero billable requests)

- **Full regression suite:** `python -m pytest -q` (with `.venv/stage4a` on `PYTHONPATH`) passed **234 tests** (up from 186 baseline; +48 tests in `tests/test_global_safeguards.py`), covering configuration validation, multi-thread and multi-process SQLite WAL admission contention, atomic batch rollback, exact daily/monthly kobo boundaries, over-reservation settlement, WAT day and month rollover, fail-closed post-dispatch HTTP 400/401/402/403/422/429 handling across both direct and native batch paths, local pre-dispatch rejection release, billed HTTP error settlement, uncertain timeout holds, crash-between-response-and-settlement recovery, dual-role restart recovery, in-place startup migration on pre-release SQLite schemas, non-billable availability, anti-spam deferrals, manual-trigger bypass prevention, malformed-reply billing settlement, and reviewer isolation.
- **Responsive browser verification:** Local Chromium via Playwright verified public homepage (`/`), administrator Overview and Bridge Expenditure (`Expenditure Protection` + `Wekoya Account`), and reviewer Overview (`Workspace expenditure allowance` + sanitized deferral notice), `My Expenditure`, `My Invoices` (`Deferred` badge), and invoice detail interpretation (`Processing deferred`) at **390 px**, **768 px**, and **1440 px** with zero console/page errors, zero horizontal overflow, verified keyboard table focus, verified HTTP 403 on admin routes for reviewers, and zero `BridgeClient.complete` calls.
- **Live charges incurred:** `0` Wekoya inference requests, `₦0.00` charges.

## Deployment, acceptance, and rollback procedure

1. **Pre-deploy backup (OCI):** Back up all persistent SQLite databases (`drive-state.sqlite`, workspace `jobs.sqlite`, `usage.sqlite`, `accounts.sqlite`, `native-batches.sqlite`, `operator.sqlite`) using SQLite's WAL-safe online backup API and verify `PRAGMA integrity_check = ok` before updating Coolify.
2. **Coolify environment update:** Import the updated `.env.coolify.final` (80 runtime-only assignments; all four shared sensitive fields blank, secrets retained in service-scoped read-only host mounts). `INVOICE_SYNTHETIC_POLICY=review` is the fail-safe default; supported values are `review` and `allow_demo`.
3. **Rollout & health checks:** Push the approved commit to `main` (triggering the Coolify webhook), verify both `web` and `worker` containers reach `healthy` with zero restarts and matching `SOURCE_COMMIT`.
4. **Read-only hosted acceptance (₦0.00):** Verify `GET /portal/admin/usage` renders `Expenditure Protection` with configured limits (`₦100` / `₦1,000` global, `₦50` / `₦500` admin, `₦35` / `₦350` reviewer, `1 / 1` concurrency capacity) and unchanged baseline spend (`₦8.70` total: `₦5.50` admin, `₦3.20` reviewer); verify reviewer `/portal/state` shows strictly workspace-scoped remaining allowance (e.g., on a new WAT day after the 2026-12-09 baseline runs: `₦35.00` daily remaining / `₦346.80` monthly remaining in December 2026) and receives HTTP 403 on admin endpoints; verify existing credential mounts (`portal-auth` web-only, Wekoya key worker-only).
5. **Rollback boundaries (schema vs behavioral & financial safety):**
   - **Additive schema compatibility:** Because `settled_at` (nullable column), `usage_attempts_admission` (index), and `job_deferrals` (separate table) are strictly additive, rolling back container images to `1e29aa3` will not fail schema validation and preserves existing historical rows without destructive DDL.
   - **Behavioral and financial rollback limitations:** Additive schema compatibility does **not** constitute behavioral or financial rollback safety. Reverting application code to `1e29aa3` removes global daily/monthly budget caps, reviewer daily/monthly budget caps, cross-role concurrency enforcement (`GLOBAL_MAX_CONCURRENT_JOBS=1`), and fail-closed post-dispatch HTTP `400/401/402/403/422/429` quarantine. Furthermore, any `job_deferrals` rows or unresolved `uncertain` commitments recorded after rollout would no longer be surfaced or enforced identically under `1e29aa3`. Therefore, before rolling back, operators must pause billable processing, reconcile any outstanding `reserved`/`uncertain` rows, and restore the verified pre-deploy SQLite backups if post-rollout ledger mutations must be unwound cleanly.
