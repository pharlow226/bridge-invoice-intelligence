# Release acceptance

> **Historical checklist note (10 December 2026):** The evidence table below records earlier pre-rollout gates (at the 140-test stage) preserved for audit traceability. Google Drive, Gmail, authenticated administrator and reviewer portals, direct and native batch inference, audited ₦0.87 batch settlement, intake provenance, canonical inventory, and OCI/Coolify Compose deployment have since completed hosted production acceptance (`1e29aa3`). Global expenditure safeguards and cross-role concurrency are locally verified (234 tests) and awaiting rollout. See the authoritative [Capability Matrix](CAPABILITY_MATRIX.md) and [Global Expenditure Safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md) for current release status.

## Evidence

| Capability | Highest verified evidence | Open gate |
| --- | --- | --- |
| Administrator Drive OAuth, workflow folders, hash, upload and routing | Historical live provider pilot | Hosted worker with dedicated mounts and restart |
| Bridge direct PDF and Decimal decision | Historical live pilot, 2.601 s and NGN 1.74 reported | One fresh synthetic request |
| Single discovery, multiple queued invoices, worker restart | Local integration with Drive and Bridge doubles | One hosted scan and verified queue drain |
| Gmail filtering, upload reconciliation and handoff, independent Drive scheduling | Local integration with mocks | Live refresh verified from operator output. Exact-message synthetic screening verified. Single-PDF transfer and replay verified. Multi-PDF transfer, replay and isolated scheduled discovery verified. Hosted execution pending |
| Administrator and reviewer batch selection and settlement | Local integration with mocks | One native PDF canary with the approved Gemini model |
| Authentication, quota, workspace access and expenditure | Local HTTP integration and existing browser evidence | Hosted reviewer sign-in and scoped invoice |
| Reviewer private Drive originals and retention | Local integration with mocks | Dedicated OAuth, owner-only folders, expiry |
| Inspector, durable manual commands and browser refresh | Local integration and existing browser evidence | Hosted reconnect and scheduled run |
| Web and private worker Compose | Inspected image, mounts and health checks | Docker build, process UID, storage permissions, HTTPS, heartbeat, restart |
| Git publication, hosted release and recruiter handoff | Pending release approval | Push reviewed commit, then deploy and record |

Local regression command in PowerShell

```powershell
$env:PYTHONPATH = (Resolve-Path '.venv/stage4a').Path
python -m pytest -q
```

The regression suite passed 140 tests. The two new cases exercised the private worker entry points with Drive and Bridge doubles.

Docker and Podman were unavailable in this Windows environment. The base interpreter lacked the Google OAuth package. Use the existing dependency directory above for local verification. The history audit checked tracked paths for local credentials, SQLite files, private documents, archives and held-out answers, and searched reachable revisions for common Bridge, Google OAuth and private-key signatures. The private interview dossier and recording script are ignored. The existing untracked Word document was left out of the release.

## Separate live approval gates

Use fresh synthetic documents. Keep automatic discovery, direct inference and batch submission off outside the scoped gate. Treat a lost provider response as uncertain and reconcile the saved intent before considering a retry.

| Gate | Exact external action | Bridge requests |
| --- | --- | --- |
| Gmail consent | Enable Gmail API in the selected Cloud project. Store the Desktop JSON in ignored `credentials/gmail-oauth-client.json`. Run `python -m app.gmail_intake --approve-gmail-readonly` and grant `https://www.googleapis.com/auth/gmail.readonly` for the dedicated inbox. Store the resulting token privately. | 0 |
| Reviewer Drive consent | Configure the distinct owner-only folder ID and `REVIEWER_DRIVE_OAUTH_TOKEN_FILE=credentials/reviewer-drive-oauth-token.json` locally. Place the Desktop client at `credentials/reviewer-drive-oauth-client.json`. Run `python -m app.drive_oauth --reviewer --approve-full-drive`. Use a dedicated Drive account. OAuth scope `https://www.googleapis.com/auth/drive` grants account-wide access, while the application enforces parentage and ownership checks. | 0 |
| Reviewer folders | Enable isolated storage for a test reviewer and upload one synthetic PDF with inference disabled. Verify the six application-created folders, expected parents and owner-only permissions. | 0 |
| Reviewer retention | Expire only the synthetic reviewer document and run the retention task. Verify the original and sensitive records are removed and usage remains. | 0 |
| Fresh direct inference | Select one approved SHA-256 original, run `python -m app.bridge_smoke --pdf <verified-synthetic-pdf> --approve-live` once, and retain the sanitized receipt. Historical cost is illustrative. | ≤1 |
| Native PDF canary | In an isolated candidate queue, admit one fresh synthetic original in batch mode. With explicit approval, submit one item through `POST /v1/batches`, poll its returned ID and read its results once terminal. Verify usage and Drive routing. Bridge documents a temporary hold based on maximum tokens. | ≤1 batch item |
| Gmail handoff | Apply `Bridge-Invoices` via a narrow sender/filter, deliver one permitted synthetic attachment, then run the Gmail scan once with inference disabled. Check Gmail provenance, preserved bytes, one canonical Drive original and immediate SQLite eligibility. | 0 |
| Duplicate replay | Replay the same bytes through Gmail, direct Drive and administrator portal with inference disabled. Assert the same job, separate sightings and unchanged expenditure. | 0 |

On 6 December 2026 the operator's PowerShell output confirmed that the separate Gmail OAuth client and saved token exist and that live token refresh succeeded. The credential paths are ignored and untracked. Gmail discovery and Drive handoff remain separate live checks. For the controlled Gmail gate, open **Show original** on a fresh synthetic inbox email and copy its Message-ID locally. After separate approval, run `python -m app.gmail_intake --inspect-message-id '<MESSAGE-ID>'` with the Stage 4A dependencies available. This screens at most one matching message and ten attachments, uses disposable local state and prints aggregate counts. The command has zero Drive uploads and Bridge requests. Keep automatic Gmail discovery disabled. Bridge API batch contract and limits are documented by the provider. [Bridge batch documentation](https://bridge.wekoya.tech/docs/batches)

## Coolify acceptance procedure

1. Validate the supplied Compose with `docker compose config --quiet`. Build with `docker compose build`. Route HTTPS only to web port 8000. Keep one worker replica and keep automatic redeploy disabled during canaries.
2. Create private host credential directories for the bind mounts. Provision only approved credentials, readable by UID/GID `10001:10001`. Use directory mode `0700` and token mode `0600` with matching ownership. Keep worker credentials in the worker-only mount. The reviewer token is mounted read-only in both services because web can stage reviewer uploads.
3. Confirm both containers report `id -u` as `10001`, both can write `/data`, and the expected private token mounts are readable without printing contents. Check `/health` over HTTPS and check worker heartbeat age is under five minutes.
4. Queue a synthetic document, restart the worker, verify preserved state and inspector cursor history, then complete the approved canary. Confirm that reviewer access remains scoped and an overlapping manual and scheduled scan retains one job per document.
5. Record commit, deployment time, health output and sanitized public screenshots. Mark production verification after the hosted checks.

## Compose runtime environment

The table lists the resolved Compose defaults. An empty value delegates to the adapter default when available. Feature-specific requirements apply when the corresponding feature is enabled. Credentials and configuration belong at runtime. The images require no provider build secrets.

| Name | Purpose and runtime effect | Requirement | Default | Scope | Secret |
| --- | --- | --- | --- | --- | --- |
| `PORTAL_DATA_DIR` | Portal state and heartbeat | Optional | `/data/portal` | Web + worker | No |
| `REVIEWER_DRIVE_ENABLED` | Use isolated reviewer Drive storage | Optional | `false` | Web + worker | No |
| `REVIEWER_DRIVE_ROOT_ID` | Owner-only reviewer storage container | Reviewer Drive | `(empty)` | Web + worker | No |
| `REVIEWER_DRIVE_OAUTH_TOKEN_FILE` | Reviewer token mount path | Optional | `/run/reviewer-credentials/reviewer-drive-oauth-token.json` | Web + worker | No |
| `GOOGLE_DRIVE_ROOT_ID` | Administrator workflow container | Admin Drive | `(empty)` | Web + worker | No |
| `ADMIN_EMAIL` | Administrator account identity | Optional | `samuel@faloyesamuel.com` | Web + worker | No |
| `DEMO_EMAIL` | Reviewer account identity | Optional | `demo@faloyesamuel.com` | Web + worker | No |
| `MANUAL_TRIGGER_ENABLED` | Enable administrator manual operations | Optional | `false` | Web + worker | No |
| `DEMO_ENABLED` | Enable reviewer account access | Optional | `false` | Web + worker | No |
| `DEMO_LIVE_INFERENCE_ENABLED` | Allow live portal inference | Optional | `false` | Web + worker | No |
| `DEMO_MAX_FILES_PER_UPLOAD` | PDF count per upload | Optional | `3` | Web + worker | No |
| `DEMO_MAX_FILES_PER_DAY` | Daily per-reviewer allowance | Optional | `5` | Web + worker | No |
| `DEMO_MAX_FILE_SIZE_MB` | PDF size limit in MiB | Optional | `5` | Web + worker | No |
| `DEMO_MAX_PDF_PAGES` | PDF page limit | Optional | `5` | Web + worker | No |
| `DEMO_MAX_CONCURRENT_JOBS` | Shared reviewer active-job limit | Optional | `1` | Web + worker | No |
| `DEMO_RETENTION_HOURS` | Reviewer retention period | Optional | `24` | Web + worker | No |
| `WEKOYA_BATCH_ENABLED` | Enable native batch mode | Optional | `false` | Web + worker | No |
| `ADMIN_SHARED_DRIVE_QUEUE` | Use shared administrator Drive database | Optional | `true` | Web + worker | No |
| `DRIVE_STATE_FILE` | Drive journal and sibling SQLite path | Optional | `/data/drive-state.json` | Web + worker | No |
| `APP_TIMEZONE` | Reporting and quota timezone | Optional | `Africa/Lagos` | Web + worker | No |
| `ADMIN_PASSWORD` | Provision administrator password | Admin login | `(empty)` | Web | Yes |
| `DEMO_PASSWORD` | Provision reviewer password | Reviewer login | `(empty)` | Web | Yes |
| `SESSION_SECRET` | Sign portal sessions | Required | `(empty)` | Web | Yes |
| `SESSION_EXPIRY_HOURS` | Session lifetime | Optional | `8` | Web | No |
| `SCHEDULER_ENABLED` | Enable periodic discovery and submission | Optional | `false` in Compose | Worker | No |
| `RETENTION_CLEANUP_INTERVAL_SECONDS` | Reviewer cleanup cadence | Optional | `3600` | Worker | No |
| `WORKER_ENABLED` | Enable processing worker | Optional | `true` | Worker | No |
| `WORKER_DIRECT_ENABLED` | Enable direct portal processing | Optional | `false` | Worker | No |
| `WORKER_DRIVE_INFERENCE_ENABLED` | Enable direct Drive queue drain | Optional | `false` | Worker | No |
| `WORKER_BATCH_PDF_VERIFIED` | Enable native PDF batch worker after canary | Optional | `false` | Worker | No |
| `WEKOYA_API_KEY` | Authorize Bridge inference | Inference | `(empty)` | Worker | Yes |
| `WEKOYA_BASE_URL` | Bridge API endpoint | Optional | `https://wekoya-api.wekoya.tech/v1` | Worker | No |
| `WEKOYA_MODEL` | Exact Bridge model identifier | Inference | `(empty)` | Worker | No |
| `GOOGLE_DRIVE_AUTH_MODE` | Administrator Drive auth mode | Optional | `oauth` | Worker | No |
| `GOOGLE_DRIVE_OAUTH_TOKEN_FILE` | Administrator token mount path | Optional | `/run/credentials/drive-oauth-token.json` | Worker | No |
| `DRIVE_DISCOVERY_ENABLED` | Enable administrator Drive discovery | Optional | `false` | Worker | No |
| `ADMIN_DRIVE_PROCESSING_MODE` | Persist direct or batch for newly admitted Drive and Gmail PDFs | Optional | `direct` | Worker | No |
| `GMAIL_DISCOVERY_ENABLED` | Legacy Gmail toggle | Optional | `false` | Worker | No |
| `GMAIL_OAUTH_TOKEN_FILE` | Gmail read-only token mount path | Optional | `/run/credentials/gmail-oauth-token.json` | Worker | No |
| `GMAIL_QUERY` | Legacy Gmail query fallback | Optional | `(empty)` | Worker | No |
| `GMAIL_ENABLED` | Enable Gmail independently of Drive scan | Optional | `(empty)` | Worker | No |
| `GMAIL_AUTH_MODE` | Gmail OAuth auth mode | Optional | `oauth` | Worker | No |
| `GMAIL_SEARCH_QUERY` | Optional search override; adapter defaults to Inbox PDF attachments outside spam and trash | Optional | `(empty)` | Worker | No |
| `GMAIL_ALLOWED_SENDERS` | Allowed sender addresses | Optional | `(empty)` | Worker | No |
| `GMAIL_MAX_MESSAGES_PER_SCAN` | Message scan cap | Optional | `50` | Worker | No |
| `GMAIL_MAX_ATTACHMENTS_PER_SCAN` | Attachment inspection cap | Optional | `50` | Worker | No |
| `GMAIL_LOOKBACK_DAYS` | Discovery lookback | Optional | `7` | Worker | No |
| `GMAIL_IGNORE_INLINE_ATTACHMENTS` | Skip inline content | Optional | `true` | Worker | No |
| `GMAIL_ALLOWED_FILE_TYPES` | Attachment file types | Optional | `pdf` | Worker | No |
| `GMAIL_RELEVANCE_SCREENING_ENABLED` | Enable local document screening | Optional | `true` | Worker | No |
| `GMAIL_UNCERTAIN_POLICY` | Disposition for uncertain attachments | Optional | `review` | Worker | No |
| `GMAIL_SCAN_INTERVAL_SECONDS` | Override Gmail cadence in seconds | Optional | `(empty)` | Worker | No |
| `GMAIL_LABEL_IDS` | Restrict discovery to Gmail label IDs | Optional | `(empty)` | Worker | No |
| `DRIVE_SCAN_INTERVAL_MINUTES` | Drive discovery cadence | Optional | `5` | Worker | No |
| `GMAIL_SCAN_INTERVAL_MINUTES` | Gmail discovery fallback cadence | Optional | `5` | Worker | No |
| `PORTAL_POLL_SECONDS` | Direct work polling cadence | Optional | `5` | Worker | No |
| `BATCH_SUBMIT_INTERVAL_MINUTES` | Native batch submission cadence | Optional | `60` | Worker | No |
| `BATCH_POLL_INTERVAL_MINUTES` | Native batch reconciliation cadence | Optional | `5` | Worker | No |
| `RETRY_INTERVAL_MINUTES` | Recovery cadence | Optional | `30` | Worker | No |
| `DAILY_REPORT_CRON` | Daily report schedule in APP_TIMEZONE | Optional | `55 23 * * *` | Worker | No |
| `OAUTH_HOST_DIR` | Host directory for admin Drive and Gmail tokens | Mount must exist | `/var/lib/bridge-invoice/credentials` | Worker | No |
| `REVIEWER_OAUTH_HOST_DIR` | Host directory for reviewer Drive token | Mount must exist | `/var/lib/bridge-invoice/reviewer-credentials` | Web + worker | No |

On 6 December 2026 the first live screen reported one inspected attachment, zero eligible and one skip. The MIME filter treated any Content-ID as inline and applied INLINE_ATTACHMENT to a PDF explicitly marked as an attachment. The corrected filter honors the disposition and uses Content-ID as an inline hint for images without a disposition. The isolated live rerun reported messages=1, inspected=1, eligible=1, uploaded=0, skipped=0, duplicates=0, review=0, previous=0, skip_reasons=none and fixture_sha256=match. This verifies authentication, exact Message-ID lookup, attachment retrieval, PDF validation, fingerprinting and relevance screening. The screen made zero Bridge requests.


On 6 December 2026 a scoped live Gmail transfer found one synthetic message and one eligible PDF and created one Drive original. A download matched the approved SHA-256. SQLite retained Gmail as the original source and the canonical job stayed queued. The Drive journal identifies the administrator root and records the attachment and transfer reference. The administrator SQLite database links Gmail message and MIME part provenance to the canonical job and Drive file. Persisted inspector events covered download, validation, fingerprinting and handoff. Scoped Drive discovery rediscovered only that original and preserved its provenance. The first replay reached content deduplication with zero uploads. After switching the attachment checkpoint to the stable MIME part identity, a repeat hit the checkpoint with zero attachment inspections and zero uploads. No additional extraction or Bridge expenditure occurred.

Next approval gate: send one synthetic email with practice invoice-015.pdf and invoice-016.pdf plus the local synthetic company brochure. Keep the subject generic, leave the message unlabeled, and provide its Message-ID. Run the isolated screening command against that exact message. Expect two eligible and one IRRELEVANT_PDF, with zero uploads and zero inference. Request a separate approval for transferring those two originals after screening.

The full regression suite passed 148 tests. A separate local check confirmed that an encrypted synthetic PDF returns ENCRYPTED_PDF_REVIEW. Both Gmail and worker switches were off in the local environment during the scoped verification.

On 6 December 2026 the exact-message Gmail canary screened three synthetic PDFs. The transfer preflight matched all three local SHA-256 fingerprints. Both eligible invoices were independently uploaded, downloaded from the configured administrator Inbox, and matched their original hashes. The brochure produced IRRELEVANT_PDF and no job or Drive upload. Canonical jobs increased from 2 to 4 and discoverable PDF/image files in the Drive Inbox from 1 to 3. Both jobs shared one parent Gmail message with distinct MIME part identities. Each job had its own persisted attachment download, validation, fingerprint and handoff events. A replay found three completed attachment checkpoints, inspected zero attachments and created zero files or jobs. Scoped Drive discovery reconciled both originals to the same queued jobs and preserved their Gmail origin. The pre-existing Gmail job, Drive reference and earlier checkpoints remained intact. Bridge requests and added expenditure were zero.

## Next gate — controlled autonomous discovery

Ask for approval to run a single isolated scheduled Gmail discovery tick in the dedicated business mailbox, with Drive transfer and inference disabled. Deliver a new synthetic message with a generic subject, an approved fixture and no label. Use the normal Inbox PDF query with a narrow test time window and cap the candidate list. Preflight the returned message identifiers against the synthetic canary before retrieving attachments. If other messages match, stop before reading them. Persist a separate test cursor and sanitized inspector stages. Verify that the scheduled tick discovers the message without an exact Message-ID query or dashboard trigger, screens the expected PDF, and makes zero Drive uploads and Bridge requests. Keep the persistent worker switches off during this check. Continuous scheduling and hosted operation remain separate gates.

The isolated scheduled-discovery harness is prepared and its mock dry run passed. It uses the application Scheduler tick and production Gmail Inbox PDF query with a fixed window. The guarded read-only callback verifies a sole candidate's Message-ID after discovery and then checks the PDF hash. The replay uses the saved checkpoint and cached Gmail responses. The full suite passed 148 tests. The subsequent live result is recorded below.

The isolated live Gmail scheduler canary for the 6 December 2026 synthetic delivery query found one candidate using the normal Inbox PDF policy within the fixed test window. The supplied Message-ID matched only after discovery. The scheduled tick inspected one attachment and classified one invoice as eligible. The PDF matched the recorded practice fixture invoice-018 SHA-256. SQLite recorded the scheduled trigger, Gmail discovery and download, validation, fingerprinting and relevance events. A restarted scheduler replay used cached Gmail responses and the persistent checkpoint, recorded previous=1 and inspected=0, and created no jobs. The check ran without a dashboard. It made zero Drive uploads and zero Bridge requests. The canary used the production scheduler and Gmail intake with a guarded read-only callback. Continuous scheduling and the hosted production worker remain pending.

## Reviewer preflight result

Reviewer storage requires a distinct token and private root. The dedicated account authorization and synthetic live storage checks passed. An isolated live synthetic retention test passed. See the [reviewer storage guide](REVIEWER_DRIVE_STORAGE.md).

## Live reviewer storage result

On 7 December 2026 the live Drive API confirmed distinct expected administrator and reviewer identities. The dedicated reviewer root was owned by the reviewer account and exposed only an owner grant. The isolated portal used two synthetic reviewer workspaces with six workflow folders each. Three canonical Drive originals were verified against fixture SHA-256 hashes. The same bytes replayed in one workspace reused its job and original, while those bytes in another workspace created an independent job and Drive file. Repeated initialization and storage preparation reused the same IDs. Authenticated owner downloads matched fixture bytes and exposed scoped execution traces. Cross-reviewer and administrator document requests were denied, and reviewers could not open integration settings, scheduler controls or global usage. Inspected reviewer responses excluded private Drive identifiers. The configured upload cap was enforced. All six credential files were byte-identical before and after and remained ignored and untracked. No administrator Drive original was accessed or changed.

The complete regression suite passed 148 tests, including atomic daily document quotas and interrupted-upload and retention behavior with test doubles. The live gate invoked storage preparation through the existing adapter in isolated local application state. It made zero Bridge requests and incurred zero additional expenditure. Live Drive deletion, production-worker processing and hosted isolation remain separate checks.

Next approval gate: permanently delete one specifically approved synthetic reviewer canary original through the existing retention path. Verify Drive absence, denial of owner download and trace access, preserved non-sensitive usage accounting, and a second cleanup pass with no further deletion. Base the test on isolated state and target no other original.

## Reviewer retention acceptance

Live retention acceptance permanently deleted exactly one hash-verified synthetic reviewer original through the application retention task after checking owner-only access, folder ancestry, canonical identity and idle state. The canary advanced its isolated clock and restricted the task to one canonical job. Drive returned 404 after deletion. Authenticated download and trace access returned 404, while the document's staged bytes, filename and synthetic extraction marker were redacted. An artificial zero-cost usage receipt remained intact. Replay issued zero additional delete calls. The other reviewer's two originals and the reviewer workspace folder passed follow-up checks. The canary permitted only the designated reviewer Drive file ID and made no administrator Drive mutations. All six OAuth files matched their pre-test bytes. Zero Bridge requests and zero additional expenditure.

## Next approval gate — one live direct invoice run

Approve one new billable Bridge request for one agreed synthetic PDF through the authenticated portal and existing private worker. Use isolated local state, one workspace and one queued canonical job. Keep scheduled discovery, native batch and unrelated intake disabled. Preview the exact job, workspace, destination and cost basis using verified catalogue pricing. After approval, verify the original hash, staged Drive reference, atomic claim, one request, 16-field schema, Decimal validation, final Drive routing and duplicate replay. Report actual latency, tokens and Bridge-reported charge separately from any estimate. Quarantine an ambiguous submission without resending. A separate approval is required for any second billable test.

Proposed fixture for that preview is practice invoice-016.pdf in a fresh synthetic reviewer workspace. The fixture expects Human Review for multiple taxes. Use the established Gemini 3.5 Flash Lite baseline and verify current pricing before requesting the single paid call.

## Reviewer direct-processing preflight

On 7 December 2026 the direct reviewer canary preflight verified practice invoice-016.pdf against its case SHA-256. The one-page fixture expects Human Review for multiple taxes. Authenticated Process now upload through the loopback portal created one queued canonical job in an isolated database. The job had no extraction, and its persisted inspector trace was reachable. Five daily documents remained. Configured limits were three files per upload, 5 MB per file, five pages, and one active job. The worker and live inference were disabled during preview.

The current public Bridge catalogue listed native PDF support for gemini-3.5-flash-lite at NGN 471.90 per million input tokens and NGN 3,932.50 per million output tokens. Using the earlier 817 input and 342 output token counts yields an illustrative NGN 1.73. With the same illustrative input and the request's 1,500-token output limit, the estimate is NGN 6.28. Actual PDF tokenization and charge remain unknown. The worker uses the existing 16-field extraction contract and does not rely on a saved AI Task for this direct request.

The private canary invokes the existing scheduler and reviewer queue for one isolated tick. It restricts the snapshot to one reviewer, one canonical job and the verified PDF. Its transport checks the destination and model, records an exclusive attempt marker before sending and uses zero automatic retries. This stage made zero billable requests. The full suite passed 149 tests. The public website already distinguishes the prior live pilot from hosted reviewer operation. The preview adds no public processing capability.

## Live reviewer direct processing

On 7 December 2026 the operator ran the approved single direct Bridge request through the authenticated reviewer portal and guarded private worker. Practice invoice-016 returned all 16 fields and routed to Human Review. Bridge reported NGN 1.67, 817 input tokens, 326 output tokens, 1,143 total tokens and 2,814 ms latency. The earlier smoke test reported NGN 1.74, for NGN 3.41 across two requests. These are provider-reported canary measurements.

Next gate: preview a single administrator direct run using a fresh approved synthetic PDF and isolated queue state. Check its hash, model and pricing, no existing extraction, and provision a one-POST transport guard. Request separate billable approval before submitting. Native batch and hosted operation remain separately gated.

Independent acceptance checks confirmed one persisted routed job, one extraction and one reviewer ledger entry. The final Drive parent was Human Review and the protected PDF matched the practice fixture SHA-256. The reviewer details and CSV export were accessible to the owner. A separate reviewer was denied the original and trace and saw zero personal usage. Reuploading identical bytes reused the job, Drive reference, charge and daily quota. Rebuilding the local portal application against the same database preserved those results. The SSE endpoint resumed saved events from a cursor. The browser's uninterrupted delivery during the paid operation was not independently observed. The already-completed run was verified from the operator-supplied dashboard output and stored events. No additional Bridge request was made. The full suite passed 149 tests. The homepage was checked at 390, 768 and 1,440 pixels, and four branding checks passed.

## Administrator direct-processing preflight

The administrator direct preflight selected the existing Gmail-origin Rivermark Office Demo Ltd job for DEMO-2026-005. The live Drive inbox download matched the original SHA-256. The job is queued in direct mode, with no extraction, request ID, uncertain state or recorded submission. The synthetic PDF prints four document folders at NGN 12,500 each, NGN 50,000 subtotal, VAT 7.5% of NGN 3,750 and total NGN 53,750. No required printed field is missing or ambiguous. Processed is conditional on a complete extraction, successful arithmetic and guard checks. The actual outcome remains unmeasured.

The public Bridge catalogue lists native PDF support for gemini-3.5-flash-lite at NGN 471.90 per million input tokens and NGN 3,932.50 per million output tokens. The previous reviewer token counts imply NGN 1.67. With the earlier input count and 1,500 output tokens, the estimate is NGN 6.28. Actual cost depends on tokenization.

Local administrator authentication, structured JSON details, Gmail provenance and persisted Under the Hood events passed. One manual Drive operation was queued for the isolated administrator portal. The guarded worker is off. On separate approval it will execute one manual tick via the existing scheduler and due job processing path. It verifies the selected Drive reference and hash, limits outbound POST to the expected model, URL and bytes, and writes an exclusive attempt marker before sending. Retries and unrelated jobs are excluded.

Credential initialization and refresh measured 2,863 ms combined, workflow folder verification 3,870 ms and the verified Drive download 3,379 ms in the read-only preview. New non-sensitive stage timing covers verified download, move to Processing and post-move verification. Worker and provider timing remains pending the paid test.

The protected PDF route currently returns 404 for administrator Drive-only jobs, and CSV export omits them. Detail and trace are available. Track those separately from the billable gate and preserve the worker-only administrator OAuth boundary when adding the download path.

## Mandatory portal usability acceptance before release

Finish the currently approved live backend acceptance gates before implementing the dedicated portal refinement. Refine the existing authenticated portal and preserve the public site's green, white and neutral visual language. Verify accessible keyboard interaction and mobile, tablet and desktop layouts.

- Reviewer workspace: use plain financial language, status and next actions, grounded invoice totals, searchable history, drag-and-drop PDF upload, immediate or scheduled processing choices, workspace-scoped expenditure, and clear availability and error states. Read all upload, allowance, reset and retention limits from authenticated runtime settings.
- Administrator workspace: keep operational navigation for invoices, intake, queue, batch, Human Review, expenditure, integration health, scheduling and settings. Enforce administrator permissions on the server.
- Invoice details: use a structured view with supplier, dates, line items, totals, validation, missing and ambiguous fields, independent AI and backend decisions, and authorized PDF preview or download. Offer optional authorized raw JSON. Describe the multiple-tax example as extracted tax information requiring verification.
- Under the Hood: default reviewers to a business overview derived from persisted events. Provide a technical view with timestamps, durations, model, tokens, request ID and expenditure. Distinguish queue wait, worker duration and inference latency. Verify live updates, reconnect, history and independent scrolling.
- Preserve APIs, state machine, role and workspace isolation, credential boundaries, retention, idempotency and quota enforcement. Keep Drive references and internal billing attempt IDs private. Show only measured metrics, recorded events and functioning controls.
- Before release, verify authentication, uploads, filters, details, PDF access, inspector, expenditure, permissions and responsive layouts. Capture screenshots, run the full regression suite and synchronize public and private project materials.

## Mandatory evidence-based invoice interpretation

During the dedicated pre-release portal refinement, make the default administrator and reviewer invoice details explain the invoice and next action in plain language. Derive the interpretation deterministically from the existing structured extraction, validation results and persisted routing outcome. Rendering and regenerating an interpretation must make zero Bridge requests.

- Summarize known supplier, line items, dates, category and totals. Show what was checked, missing or ambiguous information, findings, next actions, authorized PDF access and recorded processing expenditure. Offer expandable, workspace-authorized raw JSON, model, tokens, request ID, validation flags, exception codes and execution history.
- Use the backend decision as the application outcome. Interpret successful, review, duplicate, invalid, uncertain and failed states using the evidence available. Claim reuse or avoided inference cost only when recorded. Use a generic next action where the cause is unknown. Preserve existing API contracts, authorization, retention and the 16-field schema.
- Show supported arithmetic with extracted values, calculated values and the difference. Distinguish extracted-data inconsistencies from verified source-document errors. For the verified multiple-tax sample, explain the NGN 2,140 discrepancy without claiming the application detected a levy. Avoid invented values, legal conclusions, fraud claims or payment authorization.
- Require regression coverage for successful processing, multiple-tax discrepancies, missing and ambiguous fields, duplicates, invalid documents, uncertain submissions and processing failures. Assert consistency with persisted decisions and zero provider requests on rendering or regeneration.

## Administrator direct acceptance

On 7 December 2026 the approved Rivermark administrator queue submitted one native-PDF direct request. The Gmail-origin job reached 03_Processed. All 16 fields passed schema validation and all 11 source-verifiable top-level fields matched the original, including line items and the printed tax. The four review and completeness signals agreed with the clean fixture. Office Supplies was the extracted category and has no annotated category for scoring. All four Decimal arithmetic checks passed. Bridge reported NGN 1.45, 817 input tokens, 270 output tokens, 1,087 total tokens and 2,399 ms inference latency. Claim to completion was 16,007 ms. The three separately verified canaries total NGN 4.86 in provider-reported expenditure. The private report retains the provider request ID.

One routed job and one Gmail-origin usage entry persisted. The final Drive parent and SHA-256 matched. Administrator details and the execution trace remained available. The protected PDF response matched the fixture, and CSV contained the canonical job once. Uploading the same bytes through the portal reused the job, original Drive reference, Gmail provenance and charge. Reopening the local application on the same data preserved the result. No additional inference was made during verification.

## Next gate — native PDF batch preflight

The existing Gmail-origin practice invoice-015 job is queued, matches its fixture metadata hash and has no saved outcome. Before submission, verify its original Drive hash and batch-only isolation and preview one keyed PDF item using the existing 16-field schema and one authorized native POST. Poll only the returned batch ID, then reconcile the result into the canonical job. Reject direct fallback and quarantine ambiguous submission outcomes. The provider documents Gemini batch pricing at half the direct rate and a temporary hold based on the configured token cap. Actual native compatibility and charges remain unverified. [Bridge batches](https://bridge.wekoya.tech/docs/batches)

The full local suite passed 150 tests, including administrator download and CSV coverage across all three intake channels. Four public branding checks passed after the website copy update.

Final administrator acceptance rechecked the running portal. It returned four distinct canonical CSV jobs, and authenticated downloads of Rivermark and historical Arovia matched their original SHA-256 values. Rivermark retained one extraction, one reported usage entry, one original Drive reference and Gmail provenance alongside Drive and portal sightings. The 64 persisted events include five duplicate-content events. The earlier controlled reupload and local portal restart preserved the result without inference, extra expenditure or another original. Field agreement remains 11 of 11 source-verifiable top-level values. The four clean-fixture review and completeness signals agreed. Category was unscored.

The three direct canaries total NGN 4.86 reported, with an observed mean of NGN 1.62, mean inference latency of 2.605 seconds, 2,451 input tokens and 938 output tokens. These are measurements from three synthetic PDFs.

## Native PDF batch dry preflight

The existing Gmail-origin practice invoice-015 is queued with no prior outcome or recorded Bridge submission. The live Drive inbox PDF matched the practice metadata SHA-256. The offline 4,718-byte batch envelope uses gemini-3.5-flash-lite, one keyed PDF item, the existing extraction prompt and a 1,500-token output cap. The fixture expects Human Review. The provider transport was blocked and the production job was left untouched.

Next gate: approve one billable native batch item. Isolate the selected job in batch mode, post once, persist the returned ID and reconcile only that ID. Use status and results GET requests. Preserve Gmail provenance, protected download and canonical reporting. Quarantine ambiguous submission outcomes. Bridge documents half-price Gemini batch processing with a temporary authorization hold. Actual native PDF compatibility, latency and charge remain unverified. [Bridge batch contract](https://bridge.wekoya.tech/docs/batches)

## Native batch submission readiness

The invoice-015 native batch execution is staged behind a one-item transport guard. The public model catalogue lists native PDF support for gemini-3.5-flash-lite at NGN 471.90 per million input tokens and NGN 3,932.50 per million output tokens for direct inference. Bridge documents half-price Gemini batch rates, yielding derived rates of NGN 235.95 and NGN 1,966.25 per million, respectively. At the Rivermark token counts (817 input and 270 output), indicative cost is NGN 0.72. At the same illustrative input and the 1,500-token output cap, the estimate is NGN 3.14. Actual tokens and temporary hold can differ. [Bridge batches](https://bridge.wekoya.tech/docs/batches)

The automatic approval review rejected the billable submission because explicit approval for this exact paid action was supplied in the pasted attachment rather than the trusted chat transcript. The command did not start. Post-checks found no submission marker, provider ID or submission event. The unchanged Gmail-origin job is still queued and has no result. Direct approval in chat is required before invoking the single native POST. The private guard then selects batch mode, records the model, correlation key and attempted timestamp before the POST, and persists any returned remote ID for a separate GET-only reconciliation run.
The full regression suite passed all 150 tests during this preflight.

## Native PDF batch accepted

Bridge accepted one approved native batch item for practice invoice-015.pdf with HTTP 201 and initial status in_progress. The guarded POST used gemini-3.5-flash-lite and a 1,500-token output cap. Reopening SQLite independently confirmed one persisted remote batch identifier and one item keyed to the canonical Gmail-origin job. Local state is active and the job is submitting in batch mode. Completion and actual expenditure are pending. The next reconciliation uses GET requests for the persisted ID. Two existing batch regression tests passed.

## Native batch reconciliation complete

Bridge completed the single native batch on 7 December 2026. The result matched the original canonical Gmail-origin practice invoice and returned an item HTTP 200. The shared validator accepted all 16 fields and routed the original to 04_Human_Review with ARITHMETIC_MISMATCH and MODEL_REVIEW_REQUIRED. The Drive SHA-256 matched the fixture. One extraction and one batch ledger entry persisted. A fresh reconciliation process reopened the saved batch state and performed zero additional settlements or moves. The running administrator portal served the verified PDF, included the job once in CSV and displayed persisted batch stages.

The provider returned 817 input tokens, 342 output tokens and 1,159 total tokens. Batch creation to completion took 113.205 seconds. Measured local poll start to routing completion was 14.434 seconds, including a 4.960-second recorded routing span. The status and result responses supplied neither a final charge nor model inference latency. The ledger retained an unpriced batch entry. An estimate based on observed tokens and documented half-price rates is NGN 0.87. The confirmed direct total remains NGN 4.86, with the actual batch charge pending. [Bridge batch pricing](https://bridge.wekoya.tech/docs/batches)

## Non-billable release preparation

For the workload preflight, validate the frozen prompt, model and 16-field contract. Use practice cases only to check import and scoring. Keep held-out answers private and separate from model selection. Report extractable field agreement, deterministic decision agreement, time and cost independently. Obtain separate approval for the first paid workload run before optimisation or Live Name changes.

During portal refinement, map durable batch states to Scheduled processing, Processing, Complete or Needs attention. Derive these statuses from stored events. In the plain-language view, report the extracted and calculated tax and totals, and recommend comparing the figures with the original. Keep technical identifiers, provider waiting time and application processing time in the authorized inspector.


## Native workload evaluation gate

Local dataset integrity and live saved schema inspection passed. Practice import, provider baseline-only execution, billing checks and independent held-out evaluation remain open. See the [Stage 7A preflight](BRIDGE_WORKLOAD_PREFLIGHT.md).


Stage 7B verified saved baseline settings. Keep the native paid evaluation gate closed until the pilot is reconciled and the exact case set, inferencing controls and provider estimate are confirmed. [Baseline readiness](BRIDGE_BASELINE_READINESS.md)


## Stage 7C review

Keep native evaluation, hosted acceptance and publication open. Separate locally verified visuals and interpretation from prior live integration evidence. [Workload decision](BRIDGE_WORKLOAD_DECISION.md)

See [local portal acceptance](PORTAL_LOCAL_ACCEPTANCE.md) for the recorded Chromium and regression evidence. Hosted acceptance remains open.


## Stage 8A publication gate

Zaveli tax and total reconciliation are presented separately. The scheduler defaults to disabled in Compose. See the [Stage 8A publication and Coolify runbook](STAGE_8A_RELEASE_RUNBOOK.md) for the deployment, backup, rollback and hosted checks.

[Stage 8A local verification](STAGE_8A_LOCAL_VERIFICATION.md) records the final local evidence.


The mandatory natural-language report check is recorded in [invoice report acceptance](INVOICE_REPORT_ACCEPTANCE.md).


Stage 8B local visual and regression evidence is recorded in [UI acceptance](STAGE_8B_UI_ACCEPTANCE.md). Hosted acceptance and deployment approval remain open.


Keep paginated channel outcomes, workspace totals and filtered ledger usage explicitly scoped. See [dashboard metric availability](DASHBOARD_METRIC_AVAILABILITY.md).


Keep contextual invoice actions separate from business overview and administrative monitoring. See [ingestion history UI](INGESTION_HISTORY_UI.md) for exact history coverage.


The Stage 8B sidebar monitor supersedes the earlier contextual-only placement. See [live execution monitor](LIVE_EXECUTION_MONITOR_UI.md) for placement, stream evidence and active-list limits.


Reviewer presentation shares the administrator visual shell while remaining workspace scoped. See [reviewer workspace acceptance](REVIEWER_WORKSPACE_UI.md) for exact metric and history coverage.

## Stage 8B final visual gate

The frontend-only corrections are ready for local visual review. Hosted runtime acceptance and Stage 8C remain separate approval gates. See the [Stage 8B UI acceptance evidence](STAGE_8B_UI_ACCEPTANCE.md#final-visual-review-corrections).

## Stage 8C local analytics gate

Review the authorized read-only endpoints, updated administrator and reviewer screenshots, regressions and recording limitations in the [Stage 8C verification report](STAGE_8C_VERIFICATION.md). Publication and hosted acceptance remain separate approval gates.

## Stage 8D consolidated local gate

Review the sanitized Desktop archive and [local verification report](STAGE_8D_VERIFICATION.md). Before hosted activation, rehearse the additive operator database initialization on a volume backup, verify the configured administrator workspace, and check authorized durable scan retrieval, retention and interruption recovery. Confirm the hosted usage ledger coverage before displaying totals externally.

## Stage 9A preparation checkpoint

The frozen candidate passed 164 local tests. Git ancestry, security scanning, static Docker configuration and synthetic operator database migration were checked. Visual approval, Docker build and restored-volume rehearsal remain open. [Publication and hosted acceptance checklist](STAGE_9A_RELEASE_PREPARATION.md)

## Final Stage 8 visual approval

On 8 December 2026 the operator approved the visual design represented in the 79-screenshot archive for `de21be0`, following review of the index and representative screens. The approval covers the visual design for release preparation. Docker runtime, hosted migration, hosted assistive-technology testing and live processing are independent gates. See the [stage 9A release preparation runbook](STAGE_9A_RELEASE_PREPARATION.md) before requesting publication approval.
