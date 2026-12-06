# Remaining product release verification

## Local implementation

- Reviewer admission uses atomic daily document quotas, a shared active-job limit, duplicate protection, an operator pause and explicit availability flags. Reported and estimated inference expenditure are read-only metrics. Legacy SQLite columns are retained for compatibility. New reservations have no monetary value and historical receipts, IDs and reports are preserved.
- The authenticated portal exposes effective limits, queue state, the Lagos reset time, retention and availability. Oversized and invalid uploads return structured errors. Queued uploads and existing results stay accessible during service interruptions. Admin status is derived from the worker heartbeat and task runs.
- Gmail reads filtered attachments with a separate gmail.readonly credential, validates PDFs, persists attachment provenance and uses durable reserved Drive IDs before upload. The destination is the shared Drive inbox. Gmail failure is isolated from portal and Drive tasks.
- Native batch uses Bridge's documented POST batches, GET status and JSON Lines results. A durable intent precedes submission. Remote IDs and per-item job correlations survive restart. Uncertain submissions and missing results remain quarantined. Reported costs and available token counts settle idempotently. Batch responses without per-item latency or cost preserve unknown values.
- The private scheduler performs local direct queue processing, guarded Drive discovery and pilot inference, Gmail intake, scheduled native batch submission/polling, recovery, reviewer PDF expiry and daily aggregate reporting. Acceptable defaults are a single worker on one host and explicit opt-in for remote operations.
- Reviewer retention clears stored original PDF bytes and keeps accounting and audit records. SQLite files and backups require separate retention administration. The shared administrator queue is opt-in locally and configured in Compose to share Drive, Gmail and administrator portal byte deduplication. Reviewer workspaces use independent databases.

## Provider contracts and approvals

- Gmail attachments use Google Gmail API message and attachment reads with the minimum document-access scope. No mailbox mutations are implemented. [Google Gmail attachment authorization](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages.attachments/get)
- Bridge documents Gemini native batches and counts files in its payload limit. The adapter uses the verified direct PDF attachment shape inside the native per-item request. Native acceptance of that exact model/PDF combination and actual batch response billing remain live verification gates. [Bridge native batches](https://bridge.wekoya.tech/docs/batches)
- Native submission and all billable inference remain off by default. Obtain separate approval for Gmail consent, Gmail access, unified direct inference and the native batch canary. This stage made no live requests.

## Setup for live verification after approval

1. Back up the existing local Drive journal, its SQLite database and the portal data directory. Keep the already authorized Drive token private.
2. In Google Cloud, enable Gmail API for the approved dedicated project, configure the consent screen and save a Desktop OAuth client JSON at credentials/gmail-oauth-client.json. Use only the approved dedicated mailbox. After consent approval, run python -m app.gmail_intake --approve-gmail-readonly. The ignored Gmail token is separate from the Drive token.
3. Configure a dedicated Gmail label or sender/query filter. With read approval, enable Gmail and Drive discovery and verify an approved synthetic attachment reaches the existing Drive inbox. The Drive journal must already contain the authorized seven folder IDs.
4. Approve one billable direct request for a fresh authorized synthetic PDF. Enable the direct portal worker only, keep other intake and inference paths disabled, and queue only that item. Reupload identical bytes and verify the response count stays constant.
5. Separately approve one native batch canary item. Keep direct processing off and use one fresh synthetic PDF in native batch mode. Verify remote ID, result correlation, actual provider-cost fields and replay behavior. Keep reviewer native batches disabled until this compatibility check passes.
6. Verify retention, restart, session invalidation and heartbeat on the target Docker host. Only then consider enabling approved reviewer access.

## Coolify preparation and rollback

The checked-in compose.yaml defines the non-root web and private worker services. Only the web service is exposed on port 8000 behind HTTPS. The shared named volume stores portal accounts, isolated PDFs and SQLite state. Configure the public domain for the web service only. The public branding-only app remains the rollback target.

Create the host OAuth credential directory with access restricted to UID 10001 before deployment. Mount it read-only and provision token files only for approved integrations. Store SESSION_SECRET, account passwords and the Bridge key as runtime secrets. The Bridge key is only injected into the worker. Set ADMIN_PASSWORD, DEMO_PASSWORD and SESSION_SECRET privately when approved. Keep DEMO_ENABLED, DEMO_LIVE_INFERENCE_ENABLED, WORKER_DIRECT_ENABLED, WORKER_DRIVE_INFERENCE_ENABLED, WORKER_BATCH_PDF_VERIFIED and both discovery flags false for an infrastructure-only smoke check.

On a Docker host, validate the Compose file with docker compose config --quiet, build the images, and verify the web /health response and worker heartbeat. Check UID, shared volume permissions and persistence after restarting both services. Run these checks only after infrastructure approval. Local Docker execution is pending because this Windows environment has no Docker or Podman CLI.

To roll back, pause new processing, stop the worker, back up the named volume and switch the domain back to the prior public FastAPI release. Keep the volume and verified receipts. Preserve uncertain requests for manual resolution and never resubmit solely because deployment was rolled back.

## Runtime variables

| Settings | Use |
| --- | --- |
| ADMIN_EMAIL, ADMIN_PASSWORD, DEMO_EMAIL, DEMO_PASSWORD, SESSION_SECRET, SESSION_EXPIRY_HOURS | Account provisioning and web sessions. Runtime secrets only. |
| DEMO_ENABLED, DEMO_LIVE_INFERENCE_ENABLED | Reviewer access and processing admission. The persistent administrator pause is independent. |
| DEMO_MAX_FILES_PER_UPLOAD, DEMO_MAX_FILES_PER_DAY, DEMO_MAX_FILE_SIZE_MB, DEMO_MAX_PDF_PAGES, DEMO_MAX_CONCURRENT_JOBS, DEMO_RETENTION_HOURS | Defaults are 3 uploads, 5 daily submissions, 5 MB, 5 pages, 1 active job and 24-hour original-PDF retention. |
| WEKOYA_API_KEY, WEKOYA_BASE_URL, WEKOYA_MODEL, WEKOYA_BATCH_ENABLED, WEKOYA_CURRENCY, WEKOYA_AUTO_RETRY | Bridge adapter and activation. NGN only and automatic retries disabled. |
| WORKER_ENABLED, WORKER_DIRECT_ENABLED, WORKER_DRIVE_INFERENCE_ENABLED, WORKER_BATCH_PDF_VERIFIED | Private worker plus independent direct, allowlisted Drive inference and verified native PDF batch switches. |
| GOOGLE_DRIVE_ROOT_ID, GOOGLE_DRIVE_AUTH_MODE, GOOGLE_DRIVE_OAUTH_TOKEN_FILE, DRIVE_STATE_FILE, DRIVE_DISCOVERY_ENABLED, ADMIN_SHARED_DRIVE_QUEUE | Existing Drive credential and workflow journal. Shared administrator deduplication is enabled in Compose. |
| GMAIL_DISCOVERY_ENABLED, GMAIL_OAUTH_TOKEN_FILE, GMAIL_QUERY, GMAIL_LABEL_IDS | Read-only Gmail attachment intake. The query can include a dedicated sender filter. |
| PORTAL_DATA_DIR, OAUTH_HOST_DIR | Named-volume workspace data and protected read-only host credential directory. |
| APP_TIMEZONE, DRIVE_SCAN_INTERVAL_MINUTES, GMAIL_SCAN_INTERVAL_MINUTES, PORTAL_POLL_SECONDS, BATCH_SUBMIT_INTERVAL_MINUTES, BATCH_POLL_INTERVAL_MINUTES, RETRY_INTERVAL_MINUTES, DAILY_REPORT_CRON | Scheduler cadence. Daily reporting accepts a fixed minute and hour, and all other cron columns remain wildcard. |

## Verification results

The full regression command python -m pytest -q --tb=short finished with 115 passed in 28.64 seconds. The first intermediate run exposed a SQL SELECT regression during monetary-field removal. That query was corrected and the full suite rerun. Tests include quota reset, guarded mixed-mode admission, Gmail reserved-ID replay, native batch restart and partial results, uncertain POST without resubmission, scheduler isolation and reviewer-only PDF retention. Headless Chromium passed dynamic limits, quota/reset messaging, unavailable-service messaging and configuration retry at 390, 768 and 1440 pixels. Compose YAML parsed locally. Container runtime, volume ownership, TLS and provider validation await approved host testing.
