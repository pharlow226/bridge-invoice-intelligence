# Reviewer Drive storage

The optional reviewer Drive backend keeps the existing administrator root and journal intact. A dedicated private My Drive container named Demo Reviewer Workspace holds one unshared child per reviewer workspace. Each child has Incoming, Processing, Processed, Human Review, Failed and Reports folders. The administrator's Evaluation Dataset remains separate. The backend verifies parentage and owner-only permissions before using reviewer folders or serving originals. Google Drive credentials and file references remain server-side. [Google Drive permission listing](https://developers.google.com/workspace/drive/api/reference/rest/v3/permissions/list)

Reviewer uploads still use the authenticated portal, validated PDF limits and workspace-local fingerprints. SQLite stages the original while the private worker reserves a Drive ID. A retry reuses that ID and validates the uploaded original. After verification, staging bytes are cleared. The worker uses the shared fenced processing engine, rereads the verified PDF, and routes it only within that reviewer's folders. The portal proxies authorized downloads without exposing Drive links. Direct and native batch completion share reviewer routing. Native PDF batch remains behind its existing live compatibility gate.

## Retention

The deadline is based on the canonical job's first upload. Downloads, invoice details and trace access expire at the configured cutoff. The worker deletes the recorded Drive original, clears staged bytes, and removes filenames, extraction data and job events. Local document identity and non-sensitive usage totals remain to prevent duplicate charges and preserve accounting. A late batch reply can settle usage without restoring an expired original or retaining the extraction. Cleanup does not alter Bridge's own storage. SQLite and host backups require independent access and retention controls.

## Setup after approval

1. Use a dedicated Google account for reviewer storage. Create an owner-only My Drive folder named Demo Reviewer Workspace outside the administrator root. Keep administrator storage and OAuth credentials unchanged.
2. Set REVIEWER_DRIVE_ROOT_ID and REVIEWER_DRIVE_OAUTH_TOKEN_FILE in the local ignored environment. The authorization helper expects credentials/reviewer-drive-oauth-client.json and credentials/reviewer-drive-oauth-token.json. After explicit OAuth consent approval, run python -m app.drive_oauth --reviewer --approve-full-drive while signed into the dedicated reviewer storage account.
3. Install the reviewer token as reviewer-drive-oauth-token.json in the protected REVIEWER_OAUTH_HOST_DIR shown by Compose. The web and worker mount only this separate directory for reviewer access. The worker keeps its existing administrator credentials mount. Use a distinct root ID and token. Keep REVIEWER_DRIVE_ENABLED and DEMO_LIVE_INFERENCE_ENABLED false while preparing the host.
4. After review, enable reviewer storage separately. Verify folder creation with two test workspaces using synthetic PDFs and inspect the owner-only grants. Verify that downloads and traces fail across workspaces. Verify deletion with an approved short retention test. Independently approve one direct synthetic inference and, if needed, one native batch canary before inviting reviewers.

The web service uses the reviewer credential only on the server to proxy originals. The worker creates, moves and removes files. This feature adds no storage service. Drive and OAuth access, deletion, and actual inference were not exercised live during implementation.

## Local verification

The full regression suite passed 132 tests in 47.23 seconds. Mocked Drive tests verified owner-only workspace checks, concurrent duplicate intake, lost upload and move responses, one model call for duplicate bytes, protected download and trace access, idempotent expiry, and late batch result cleanup. An intermediate test caught an expired journal entry missing its upload field. The expired download path was corrected before the final run. Compose parsed locally. Real folder creation, OAuth scope, retention and permission behavior still require approved live verification.
