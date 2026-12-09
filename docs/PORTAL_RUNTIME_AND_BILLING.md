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
| DEMO_MAX_FILES_PER_DAY and DEMO_MAX_CONCURRENT_JOBS | Enforced by the shared reviewer reservation ledger before guarded inference. Defaults are 5 daily submissions per account, 1 concurrent reviewer job. |
| DEMO_LIVE_INFERENCE_ENABLED | Global admission gate. Set false in the runtime template. The authenticated portal queues uploads. The private worker requires independent activation. |
| DEMO_RETENTION_HOURS, APP_TIMEZONE and scheduler intervals | Retention defaults to 24 hours and is enforced by the private worker. Africa/Lagos sets the day boundary for quotas. Scheduler intervals and the daily cron are used by the private worker. |

Generate passwords outside Git and enter runtime credentials only over a secure administrator connection. SQLite stores salted scrypt hashes. Redeploying with the same email and password preserves the workspace and sessions. Changing the password for the same email preserves its workspace and invalidates existing sessions. Removing a password from runtime configuration leaves the provisioned account in place. Changing the email provisions a different workspace, so retire or migrate the old identity explicitly before doing that. Keep the account database, workspace databases and shared reviewer usage ledger on a protected persistent volume.

## Application expenditure and internal budgets

Persisted Bridge response data powers administrator reports. Filter by today, the last seven calendar days, this month, all time, model, source, workspace, processing mode and role. Date boundaries use the configured timezone. Totals include reported cost, responses, tokens, average reported cost per priced document, and average measured latency. Estimates are shown separately. The local portal imports the pinned Arovia receipt when present. Its verification date is recorded at the start of that reporting day because the receipt lacks a purchase timestamp. Its NGN 1.74 is Bridge-reported expenditure.

The local Drive worker records its completed results. The shared accounting API accepts guarded direct and future batch item responses and deduplicates settlement by workspace, job and known provider request ID. Reviewer views include only the authenticated account's usage. Missing reported costs may be estimated from the verified Stage 5A direct catalogue snapshot for gemini-3.5-flash-lite when both token counts are available. Unknown models, missing token counts and unverified batch pricing remain unpriced.

The shared reviewer ledger serializes admissions across accounts and modes. Unpriced or uncertain submissions retain their unresolved document admission. Administrator jobs do not consume reviewer quotas. An interruption between result persistence and settlement preserves the reservation and the durable attempt reference. The private worker recovers from persisted outcomes, and native batch polling uses the saved remote identifier. The separately enabled Wekoya account monitor uses read-only wallet and usage endpoints and has no role in admission. [Batch accounting and account snapshot](NATIVE_BATCH_ACCOUNTING_RELEASE.md)

## Verification

The regression suite reported 110 passed. A local authenticated check imported the actual saved receipt into a temporary ledger and reproduced NGN 1.74, one response, 817 input tokens, 342 output tokens and 2,601 ms latency. No Bridge API requests were needed for this check.

See [release integration verification](RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.
