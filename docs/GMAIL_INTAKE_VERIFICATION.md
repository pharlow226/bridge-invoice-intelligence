# Gmail intake filtering and provenance

Gmail uses independent read-only OAuth to discover Inbox messages with PDF attachments. Label, sender, recipient and subject filters are optional. The adapter also enforces a lookback, message and attachment caps, and a durable pagination cursor. It never modifies source email. Query exclusions do not produce per-message events because those messages are never retrieved. Sender filtering inside the query result and attachment decisions produce structured inspector events without exposing email addresses, subjects or attachment names.

The adapter screens individual attachments before Drive transfer. Inline and unsupported parts are skipped before download. PDFs are checked for size, readable content and page limit, then hashed and compared with workspace records. A bounded local PDF text reader classifies likely invoices, clearly irrelevant documents and uncertain documents. Missing text alone produces uncertainty. The default uncertainty policy records an intake-review outcome with the message checkpoint and performs no inference. Review the original in the approved mailbox before manually admitting it. The explicit bridge policy permits an uncertain PDF through the existing extraction request and existing allowlist. It does not introduce another inference call or change the 16-field extraction contract.

For authorized administrator intake, Gmail and portal handoffs share a Drive journal and the workspace job database. A reserved Drive file ID is persisted against the canonical job before upload. If a request times out, either channel can resume with the same ID. A returned object must match the expected PDF and reside in the authorized workflow. A known Drive file is reused, and later Drive discovery becomes another sighting of the same job. The earliest registered source remains the expenditure source. Deduplication uses persisted workspace knowledge. Files placed in Drive before the first discovery become known when the Drive scan observes them.

Administrator portal uploads feed the Drive inbox when shared Drive mode is enabled. Reviewer uploads stay isolated and the portal worker never reads or transfers reviewer bytes to Drive. Centralized admin Drive intake currently uses direct inference. Native batch remains separately gated and does not yet route centralized administrator Drive originals.

## Runtime settings

| Setting | Default or use |
| --- | --- |
| GMAIL_ENABLED / GMAIL_DISCOVERY_ENABLED | Off. GMAIL_ENABLED overrides the legacy switch when supplied. |
| GMAIL_AUTH_MODE / GMAIL_OAUTH_TOKEN_FILE | OAuth, with a dedicated ignored Gmail token path. |
| GMAIL_SEARCH_QUERY / GMAIL_QUERY / GMAIL_LABEL_IDS | The default searches the business Inbox for PDF attachments outside spam and trash. The new query overrides the legacy query. Label IDs are optional. |
| GMAIL_ALLOWED_SENDERS | Optional comma-separated email addresses. |
| GMAIL_MAX_MESSAGES_PER_SCAN / GMAIL_MAX_ATTACHMENTS_PER_SCAN | 50 / 50. Attachments already checkpointed are counted separately. |
| GMAIL_LOOKBACK_DAYS / GMAIL_SCAN_INTERVAL_SECONDS | 7 days / configured seconds, or the existing Gmail minute interval if omitted. |
| GMAIL_IGNORE_INLINE_ATTACHMENTS / GMAIL_ALLOWED_FILE_TYPES | true / pdf. |
| GMAIL_RELEVANCE_SCREENING_ENABLED / GMAIL_UNCERTAIN_POLICY | true / review. Choose bridge explicitly to admit uncertain PDFs. |
| ADMIN_SHARED_DRIVE_QUEUE / DRIVE_APPROVED_PDF_SHA256 | Shared administrator workspace flag and optional comma-separated SHA-256 allowlist for approved synthetic Drive PDFs. |

## Proposed recording sequence

1. Use the Rivermark clear invoice and practice invoices 002 and 003 for the first three Drive uploads. Use the administrator workspace, approve the exact hashes, and show each observed direct outcome. The private Drive worker processes at most one approved candidate per pass.
2. Reupload those exact bytes in the administrator portal. The inspector should show the existing canonical jobs and zero **additional** requests and expense. Use the reviewer only to demonstrate isolation and document limits.
3. Send practice invoice 015 with an irrelevant inline image to the approved Gmail intake and apply Bridge-Invoices. Use the isolated screening command for the initial read. In the separately approved handoff test, trigger a scoped Gmail scan with inference disabled. Local text inspection identified all four proposed PDFs as likely invoices. Bridge extraction and final routing for these new runs remain unverified.
4. Show actual scheduled history and the approved native batch canary separately. Keep credentials, email headers, private document details and Coolify environment screens out of the recording.

No private Gmail reads, new OAuth consent, live Drive changes or billable inference were performed during implementation.

## Local verification

The full regression suite reported 127 passed in 62.62 seconds. Mocked tests covered inline and sender filtering, multiple PDFs under an attachment cap, missing text, repeated scans, lost Drive responses, administrator portal deduplication, reuse of a Gmail transfer from portal intake, and preserved first-source attribution. A synthetic brochure was independently screened as irrelevant. Intermediate tests caught and corrected the search-scope check and traversal ordering. Compose YAML and portal JavaScript syntax checks passed.

On 6 December 2026 the operator's PowerShell output confirmed that the separate Gmail OAuth client and saved token exist and that live token refresh succeeded. The credential paths are ignored and untracked. Gmail discovery and Drive handoff remain separate live checks.

Production Gmail discovery defaults to `in:inbox has:attachment filename:pdf -in:spam -in:trash` for the business mailbox. Labels and sender allowlists are optional. The adapter screens PDF attachments locally before Drive handoff and records uncertain PDFs for intake review. Discovery defaults to a seven-day window and up to 50 messages and 50 attachments per pass. An interrupted scan retains its date bounds and cursor. A subsequent scan can extend the lower bound to cover time since the last completed scan. Messages must satisfy the current Inbox policy.

For the controlled Gmail gate, open **Show original** on a fresh synthetic inbox email and copy its Message-ID locally. After separate approval, run `python -m app.gmail_intake --inspect-message-id '<MESSAGE-ID>'` with the Stage 4A dependencies available. This screens at most one matching message and ten attachments, uses disposable local state and prints aggregate counts. The command has zero Drive uploads and Bridge requests. Keep automatic Gmail discovery disabled.

On 6 December 2026 the first live screen reported one inspected attachment, zero eligible and one skip. The MIME filter treated any Content-ID as inline and applied INLINE_ATTACHMENT to a PDF explicitly marked as an attachment. The corrected filter honors the disposition and uses Content-ID as an inline hint for images without a disposition. The isolated live rerun reported messages=1, inspected=1, eligible=1, uploaded=0, skipped=0, duplicates=0, review=0, previous=0, skip_reasons=none and fixture_sha256=match. This verifies authentication, exact Message-ID lookup, attachment retrieval, PDF validation, fingerprinting and relevance screening. The screen made zero Bridge requests.


The full regression suite passed 143 tests with the Stage 4A dependencies available. The MIME cases check the fingerprint of the renamed fixture and confirm that the inspector events preserve the screening reason codes.

On 6 December 2026 a scoped live Gmail transfer found one synthetic message and one eligible PDF and created one Drive original. A download matched the approved SHA-256. SQLite retained Gmail as the original source and the canonical job stayed queued. The Drive journal identifies the administrator root and records the attachment and transfer reference. The administrator SQLite database links Gmail message and MIME part provenance to the canonical job and Drive file. Persisted inspector events covered download, validation, fingerprinting and handoff. Scoped Drive discovery rediscovered only that original and preserved its provenance. The first replay reached content deduplication with zero uploads. After switching the attachment checkpoint to the stable MIME part identity, a repeat hit the checkpoint with zero attachment inspections and zero uploads. No additional extraction or Bridge expenditure occurred.

Local multi-attachment tests cover distinct and identical bytes across filenames, two and five eligible documents, concurrent workers sharing the same journal, nested MIME parts, corrupt input, lost transfer responses, restart and per-pass limits. Transport failures allow sibling attachments to proceed and retain a retry checkpoint. An explicit encrypted PDF or multiple distinct printed invoice references is recorded for intake review before transfer. The reference check is heuristic, with bounded PDF text extraction. It cannot reliably detect separate invoices without distinctive printed references or with image-only text. An attached .eml is screened only if Gmail exposes nested MIME parts.

Next approval gate: send one synthetic email with practice invoice-015.pdf and invoice-016.pdf plus the local synthetic company brochure. Keep the subject generic, leave the message unlabeled, and provide its Message-ID. Run the isolated screening command against that exact message. Expect two eligible and one IRRELEVANT_PDF, with zero uploads and zero inference. Request a separate approval for transferring those two originals after screening.

The full regression suite passed 148 tests. A separate local check confirmed that an encrypted synthetic PDF returns ENCRYPTED_PDF_REVIEW. Both Gmail and worker switches were off in the local environment during the scoped verification.

On 6 December 2026 the exact-message Gmail canary screened three synthetic PDFs. The transfer preflight matched all three local SHA-256 fingerprints. Both eligible invoices were independently uploaded, downloaded from the configured administrator Inbox, and matched their original hashes. The brochure produced IRRELEVANT_PDF and no job or Drive upload. Canonical jobs increased from 2 to 4 and discoverable PDF/image files in the Drive Inbox from 1 to 3. Both jobs shared one parent Gmail message with distinct MIME part identities. Each job had its own persisted attachment download, validation, fingerprint and handoff events. A replay found three completed attachment checkpoints, inspected zero attachments and created zero files or jobs. Scoped Drive discovery reconciled both originals to the same queued jobs and preserved their Gmail origin. The pre-existing Gmail job, Drive reference and earlier checkpoints remained intact. Bridge requests and added expenditure were zero.

## Next gate — controlled autonomous discovery

Ask for approval to run a single isolated scheduled Gmail discovery tick in the dedicated business mailbox, with Drive transfer and inference disabled. Deliver a new synthetic message with a generic subject, an approved fixture and no label. Use the normal Inbox PDF query with a narrow test time window and cap the candidate list. Preflight the returned message identifiers against the synthetic canary before retrieving attachments. If other messages match, stop before reading them. Persist a separate test cursor and sanitized inspector stages. Verify that the scheduled tick discovers the message without an exact Message-ID query or dashboard trigger, screens the expected PDF, and makes zero Drive uploads and Bridge requests. Keep the persistent worker switches off during this check. Continuous scheduling and hosted operation remain separate gates.
The full local regression suite passed all 148 tests after the live gate.

The isolated scheduled-discovery harness is prepared and its mock dry run passed. It uses the application Scheduler tick and production Gmail Inbox PDF query with a fixed window. The guarded read-only callback verifies a sole candidate's Message-ID after discovery and then checks the PDF hash. The replay uses the saved checkpoint and cached Gmail responses. The full suite passed 148 tests. The subsequent live result is recorded below.

The isolated live Gmail scheduler canary for the 6 December 2026 synthetic delivery query found one candidate using the normal Inbox PDF policy within the fixed test window. The supplied Message-ID matched only after discovery. The scheduled tick inspected one attachment and classified one invoice as eligible. The PDF matched the recorded practice fixture invoice-018 SHA-256. SQLite recorded the scheduled trigger, Gmail discovery and download, validation, fingerprinting and relevance events. A restarted scheduler replay used cached Gmail responses and the persistent checkpoint, recorded previous=1 and inspected=0, and created no jobs. The check ran without a dashboard. It made zero Drive uploads and zero Bridge requests. The canary used the production scheduler and Gmail intake with a guarded read-only callback. Continuous scheduling and the hosted production worker remain pending.
The full local regression suite passed all 148 tests after the scheduled-discovery gate.
