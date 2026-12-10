# Portal runtime configuration and Bridge financial monitoring

The credential-free public Coolify deployment continues to use an empty environment. These settings belong to a future authenticated portal and worker deployment on the existing server. No Coolify environment or credentials were changed during verification.

| Runtime setting | Supported behavior |
| --- | --- |
| ADMIN_EMAIL and ADMIN_PASSWORD | Defaults to samuel@faloyesamuel.com. A supplied password provisions or rotates this administrator. |
| DEMO_EMAIL and DEMO_PASSWORD | Defaults to demo@faloyesamuel.com. A supplied password provisions or rotates this reviewer. No mailbox is required. |
| SESSION_SECRET and SESSION_EXPIRY_HOURS | Use a generated secret of at least 32 characters for HTTPS. Opaque sessions use a keyed digest in SQLite. Default expiry is eight hours. Secret rotation invalidates existing sessions. |
| DEMO_ENABLED | Controls reviewer access and reviewer admissions. The administrator kill switch is separate and preserves reviewer access to existing results. |
| WEKOYA_API_KEY, WEKOYA_BASE_URL, WEKOYA_MODEL | Existing server-side Bridge adapter settings. Provision the inference key on the worker when deployed. Keep it out of the public app and build variables. |
| WEKOYA_CURRENCY and WEKOYA_AUTO_RETRY | NGN is supported. Uncertain requests are never automatically retried. |
| WEKOYA_BATCH_ENABLED | Billing admission gate for a future native Bridge batch worker. Keep disabled until the batch contract is verified. |
| DEMO_MAX_FILES_PER_UPLOAD, DEMO_MAX_FILE_SIZE_MB, DEMO_MAX_PDF_PAGES | Enforced on portal uploads. Defaults are 3 files, 5 MB and 5 pages. |
| DEMO_MAX_FILES_PER_DAY and DEMO_MAX_CONCURRENT_JOBS | Enforced by the shared reservation ledger before guarded inference. Defaults are 5 daily submissions per workspace and 1 concurrent reviewer inference item. |
| DEMO_DAILY_BUDGET_NGN, DEMO_MONTHLY_BUDGET_NGN, DEMO_RESERVATION_NGN | Per-workspace reviewer expenditure limits (WAT) and per-item reservation. Defaults are ₦35 daily, ₦350 monthly, and ₦7 initial reservation (`5 × ₦7 = ₦35`). |
| GLOBAL_DAILY_BUDGET_NGN, GLOBAL_MONTHLY_BUDGET_NGN, GLOBAL_MAX_CONCURRENT_JOBS | Platform-wide application safeguards across both administrator and reviewer workspaces and across direct and native batch modes. Defaults are ₦100 daily, ₦1,000 monthly, and 1 concurrent invoice inference item. |
| ADMIN_DAILY_BUDGET_NGN, ADMIN_MONTHLY_BUDGET_NGN, ADMIN_DAILY_SUBMISSION_LIMIT, ADMIN_MAX_CONCURRENT_JOBS, ADMIN_RESERVATION_NGN | Administrator expenditure and submission limits (WAT). Defaults are ₦50 daily, ₦500 monthly, 10 daily submissions, 1 concurrent item, and ₦7 initial reservation. |
| DEMO_LIVE_INFERENCE_ENABLED | Global reviewer admission gate. Set false in the non-billable template. The authenticated portal queues uploads. The private worker requires independent activation. |
| DEMO_RETENTION_HOURS, APP_TIMEZONE and scheduler intervals | Retention defaults to 24 hours and is enforced by the private worker. Africa/Lagos sets the day and month boundary for quotas and expenditure limits. Scheduler intervals and the daily cron are used by the private worker. |

Generate passwords outside Git and enter runtime credentials only over a secure administrator connection. SQLite stores salted scrypt hashes. Redeploying with the same email and password preserves the workspace and sessions. Changing the password for the same email preserves its workspace and invalidates existing sessions. Removing a password from runtime configuration leaves the provisioned account in place. Changing the email provisions a different workspace, so retire or migrate the old identity explicitly before doing that. Keep the account database, workspace databases and shared usage ledger on a protected persistent volume.

## Application expenditure and internal budgets

Persisted Bridge response data powers administrator reports. Filter by today, the last seven calendar days, this month, all time, model, source, workspace, processing mode and role. Date boundaries use the configured timezone. Totals include reported cost, responses, tokens, average reported cost per priced document, and average measured latency. Estimates are shown separately. The local portal imports the pinned Arovia receipt when present. Its verification date is recorded at the start of that reporting day because the receipt lacks a purchase timestamp. Its NGN 1.74 is Bridge-reported expenditure.

The local Drive worker records its completed results. The shared accounting API accepts guarded direct and batch item responses and deduplicates settlement by workspace, job and known provider request ID. Reviewer views include only the authenticated workspace's usage and strictly workspace-scoped remaining expenditure allowances. Missing reported costs may be estimated from the verified Stage 5A direct catalogue snapshot for gemini-3.5-flash-lite when both token counts are available. Unknown models, missing token counts and unverified batch pricing remain unpriced.

The shared SQLite ledger (`usage.sqlite`) atomically serializes all administrator and reviewer admissions across direct and native batch modes via `BEGIN IMMEDIATE` write transactions. Reservations (`reserved`) and unresolved holds (`uncertain`, `unpriced`) count toward daily and monthly admission limits across WAT period rollovers; execution slots (`reserved`, `uncertain`) block competing items across roles until terminal; unpriced completions release the execution slot while keeping their financial commitment until reconciled. Definite pre-execution provider rejections release the ledger hold while keeping the job quarantined (`rejected_before_billing=true`) to prevent blind retries. These limits govern application-submitted inference only and are not guaranteed provider-side hard spending caps. The separately enabled Wekoya account monitor uses read-only wallet and usage endpoints and has no role in admission. [Global expenditure safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md) · [Batch accounting and account snapshot](NATIVE_BATCH_ACCOUNTING_RELEASE.md)

## Verification

Earlier Stage 6 verification reported 110 passing tests and imported the saved Arovia receipt (NGN 1.74, 817 input tokens, 342 output tokens, 2,601 ms latency) with zero live Bridge calls. The 10 December 2026 global expenditure safeguards release expanded the full local regression suite to 220 passing tests (including multi-thread and multi-process SQLite WAL contention, WAT rollover, restart recovery, and workspace isolation).

See [global expenditure safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md) and [release integration verification](RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.
