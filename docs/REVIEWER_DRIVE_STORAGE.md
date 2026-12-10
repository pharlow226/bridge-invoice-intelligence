# Reviewer Drive storage

The optional reviewer Drive backend keeps the existing administrator root and journal intact. A dedicated private My Drive container named Demo Reviewer Workspace holds one unshared child per reviewer workspace. Each child has Incoming, Processing, Processed, Human Review, Failed and Reports folders. The administrator's Evaluation Dataset remains separate. The backend verifies parentage and owner-only permissions before using reviewer folders or serving originals. Google Drive credentials and file references remain server-side. [Google Drive permission listing](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions/list)

Reviewer uploads still use the authenticated portal, validated PDF limits and workspace-local fingerprints. SQLite stages the original while the private worker reserves a Drive ID. A retry reuses that ID and validates the uploaded original. After verification, staging bytes are cleared. The worker uses the shared fenced processing engine, rereads the verified PDF, and routes it only within that reviewer's folders. The portal proxies authorized downloads without exposing Drive links. Direct and native batch completion share reviewer routing. Native PDF batch remains behind its existing live compatibility gate.

## Retention

The 24-hour retention countdown is anchored to the canonical job's first portal upload timestamp (`MIN(portal_documents.created_at)` = `first_received`, stored in UTC). Downloads, invoice details, and trace access expire automatically once `first_received <= now - retention_hours * 3600` (24 hours under the current policy) — enforced identically for both Drive-backed (`REVIEWER_DRIVE_ENABLED=true`) and non-Drive local reviewer workspaces. The worker deletes the recorded Drive original, clears staged bytes, and scrubs filenames, extraction data, `extraction_supplements`, `revalidation_history`, and job events under `PRAGMA secure_delete=ON`. Local document identity and non-sensitive `usage.sqlite` totals remain intact to prevent duplicate charges, preserve historical processing expenditure (`₦3.20`), and ensure document expiry never resets daily or monthly expenditure allowances.

In the local Reviewer Retention UX candidate (`256` passing tests, pending deployment), retention-expired Reviewer documents are automatically excluded at the backend query/API level from all active Reviewer views (Overview, All Invoices, Processing Queue, Manual Upload, Drive, search, sorting, filtering, pagination, and `/portal/report` CSV exports) rather than rendered as `"Expired document"` rows. Direct `/portal/documents/{id}`, `/pdf`, and `/traces/{ref}` requests return `HTTP 404`. Active Reviewer documents display their exact `Expires at` timestamp in WAT (`Africa/Lagos`) inside Invoice Details, while Overview and `My Expenditure` display a clear 24-hour empty state alongside non-sensitive `Active invoices` and `Expired invoices` aggregate counts and preserved historical processing expenditure. Administrator invoice visibility and retention remain completely unaffected. A late batch reply can settle usage without restoring an expired original or retaining the extraction. Cleanup does not alter Bridge's own storage. SQLite and host backups require independent access and retention controls.

## Setup after approval

1. Use a dedicated Google account for reviewer storage. Create an owner-only My Drive folder named Demo Reviewer Workspace outside the administrator root. Keep administrator storage and OAuth credentials unchanged.
2. Set REVIEWER_DRIVE_ROOT_ID and REVIEWER_DRIVE_OAUTH_TOKEN_FILE in the local ignored environment. The authorization helper expects credentials/reviewer-drive-oauth-client.json and credentials/reviewer-drive-oauth-token.json. After explicit OAuth consent approval, run python -m app.drive_oauth --reviewer --approve-full-drive while signed into the dedicated reviewer storage account.
3. Install the reviewer token as reviewer-drive-oauth-token.json in the protected REVIEWER_OAUTH_HOST_DIR shown by Compose. The web and worker mount only this separate directory for reviewer access. The worker keeps its existing administrator credentials mount. Use a distinct root ID and token. Keep REVIEWER_DRIVE_ENABLED and DEMO_LIVE_INFERENCE_ENABLED false while preparing the host.
4. After review, enable reviewer storage separately. Verify folder creation with two test workspaces using synthetic PDFs and inspect the owner-only grants. Verify that downloads and traces fail across workspaces. Verify deletion with an approved short retention test. Independently approve one direct synthetic inference and, if needed, one native batch canary before inviting reviewers.

The web service uses the reviewer credential only on the server to proxy originals. The worker creates, moves and removes files. This feature adds no storage service. Drive and OAuth access, deletion, and actual inference were not exercised live during implementation.

## Local verification

The full regression suite passed 132 tests in 47.23 seconds. Mocked Drive tests verified owner-only workspace checks, concurrent duplicate intake, lost upload and move responses, one model call for duplicate bytes, protected download and trace access, idempotent expiry, and late batch result cleanup. An intermediate test caught an expired journal entry missing its upload field. The expired download path was corrected before the final run. Compose parsed locally. Real folder creation, OAuth scope, retention and permission behavior still require approved live verification.

## Reviewer storage acceptance preflight

The current adapter requires a separate reviewer root and a distinct OAuth token path. An administrator token copied to a different filename would still carry administrator-account authority. The integration requests the full Drive scope, so use a separate operator-controlled Google account containing only reviewer test data. The adapter enforces folder ancestry and owner-only permissions. Google account separation supplies the credential boundary. Reviewer portal users authenticate through the application and receive authorized PDF bytes through the proxy. The server retains Google credentials and Drive references. [Google Drive OAuth scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

The local preflight found no reviewer root, Desktop client JSON or refresh-token JSON. Both anticipated JSON paths are ignored by Git. Reviewer Drive, live reviewer inference, worker startup and scheduling were disabled in the local environment.

The regression coverage includes portal login and session checks, per-workspace SQLite and deduplication, owner-only Drive guards with a provider double, lost upload and move responses, protected original and trace access, reviewer expenditure visibility, runtime limits, and shared direct/batch document quota reservations. The daily quota is enforced atomically at inference admission. Upload validation applies file count, size and page limits separately. No live reviewer Drive permission, file transfer, quota expenditure or retention deletion was exercised in this preflight.

## Controlled live reviewer verification

1. Use the separate operator-controlled Google account to create an unshared My Drive folder named `Demo Reviewer Workspace` outside the administrator root. Save a distinct Desktop OAuth client JSON to `credentials/reviewer-drive-oauth-client.json`. Set `REVIEWER_DRIVE_ROOT_ID` to that folder ID in the local ignored environment and set `REVIEWER_DRIVE_OAUTH_TOKEN_FILE=credentials/reviewer-drive-oauth-token.json`.
2. After reviewer OAuth consent is approved, run the existing authorization helper from the project root. Select the dedicated storage account.

```powershell
$env:PYTHONPATH = (Resolve-Path '.venv/stage4a').Path
python -m app.drive_oauth --reviewer --approve-full-drive
Test-Path './credentials/reviewer-drive-oauth-token.json'
```

3. After separate live storage approval, use isolated local portal state, two synthetic reviewer accounts and two [synthetic practice PDFs](../evaluation/practice/documents/). Keep `DEMO_LIVE_INFERENCE_ENABLED`, `WORKER_ENABLED`, `SCHEDULER_ENABLED` and all provider submission switches off. Enable reviewer storage only in the isolated process. Sign in, upload, repeat one upload, and invoke the existing storage preparation method directly for the canary originals. This path initializes six folders and stages and verifies the original with zero Bridge requests. Repeat preparation using fresh storage instances to verify reuse of the same recorded folder and file IDs.
4. Compare Drive-download SHA-256 to each fixture. Verify distinct jobs for distinct PDFs, deduplication of identical bytes in the same reviewer workspace and separate workspace identity for identical bytes across reviewers. Confirm owner-only file and folder permissions. Verify the owning reviewer receives PDF bytes and scoped events while another reviewer receives 404 for those resources and 403 for admin controls. Check reports and browser responses for reviewer-level usage only and no Drive credential or private reference leakage.
5. After separate retention approval, expire only a canary original, verify Drive removal, restricted portal access and preserved non-sensitive usage records. Use mocked inference receipts for reviewer expenditure isolation. Live expenditure remains part of the separately approved direct inference gate.

The full preflight regression suite passed 148 tests in 75.61 seconds.

## Live reviewer storage acceptance

On 7 December 2026 the live Drive API confirmed distinct expected administrator and reviewer identities. The dedicated reviewer root was owned by the reviewer account and exposed only an owner grant. The isolated portal used two synthetic reviewer workspaces with six workflow folders each. Three canonical Drive originals were verified against fixture SHA-256 hashes. The same bytes replayed in one workspace reused its job and original, while those bytes in another workspace created an independent job and Drive file. Repeated initialization and storage preparation reused the same IDs. Authenticated owner downloads matched fixture bytes and exposed scoped execution traces. Cross-reviewer and administrator document requests were denied, and reviewers could not open integration settings, scheduler controls or global usage. Inspected reviewer responses excluded private Drive identifiers. The configured upload cap was enforced. All six credential files were byte-identical before and after and remained ignored and untracked. No administrator Drive original was accessed or changed.

The complete regression suite passed 148 tests, including atomic daily document quotas and interrupted-upload and retention behavior with test doubles. The live gate invoked storage preparation through the existing adapter in isolated local application state. It made zero Bridge requests and incurred zero additional expenditure. Live Drive deletion, production-worker processing and hosted isolation remain separate checks.

Next approval gate: permanently delete one specifically approved synthetic reviewer canary original through the existing retention path. Verify Drive absence, denial of owner download and trace access, preserved non-sensitive usage accounting, and a second cleanup pass with no further deletion. Base the test on isolated state and target no other original.

## Live reviewer retention

Live retention acceptance permanently deleted exactly one hash-verified synthetic reviewer original through the application retention task after checking owner-only access, folder ancestry, canonical identity and idle state. The canary advanced its isolated clock and restricted the task to one canonical job. Drive returned 404 after deletion. Authenticated download and trace access returned 404, while the document's staged bytes, filename and synthetic extraction marker were redacted. An artificial zero-cost usage receipt remained intact. Replay issued zero additional delete calls. The other reviewer's two originals and the reviewer workspace folder passed follow-up checks. The canary permitted only the designated reviewer Drive file ID and made no administrator Drive mutations. All six OAuth files matched their pre-test bytes. Zero Bridge requests and zero additional expenditure.

The repository uses a per-workspace journal lock during cleanup. The worker skips claimed jobs, and mocked late native batch settlement preserves usage without restoring an expired original. The retention cutoff and canonical first-received timestamp are compared in UTC. The live check exercised ordinary deletion and replay in isolated state. A regression double simulates a lost successful delete response and concurrent retries, including recovery from a Drive 404. Hosted worker overlap, actual late provider replies and operating-system crash recovery remain separate deployment evidence.

## Next approval gate — one live direct invoice run

Approve one new billable Bridge request for one agreed synthetic PDF through the authenticated portal and existing private worker. Use isolated local state, one workspace and one queued canonical job. Keep scheduled discovery, native batch and unrelated intake disabled. Preview the exact job, workspace, destination and cost basis using verified catalogue pricing. After approval, verify the original hash, staged Drive reference, atomic claim, one request, 16-field schema, Decimal validation, final Drive routing and duplicate replay. Report actual latency, tokens and Bridge-reported charge separately from any estimate. Quarantine an ambiguous submission without resending. A separate approval is required for any second billable test.

Proposed fixture for that preview is practice invoice-016.pdf in a fresh synthetic reviewer workspace. The fixture expects Human Review for multiple taxes. Use the established Gemini 3.5 Flash Lite baseline and verify current pricing before requesting the single paid call.

The retention milestone regression suite passed 149 tests.
