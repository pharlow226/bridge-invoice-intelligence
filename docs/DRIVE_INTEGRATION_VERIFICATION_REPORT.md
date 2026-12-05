# Stage 4A Drive integration verification

The [Stage 4B live results](#stage-4b-live-drive-results) supersede the pending Drive checks from this preparation section.

5 December 2026. OAuth publishing status is user-reported as In production. The local preflight verified the Desktop client file shape, OAuth mode, configured root and token path, and absence of a token. Git rules exclude both OAuth JSON paths and `.env`. Preparation stopped before browser consent and before contacting Drive.

## Scope and local safeguards

The current manual-drop inbox workflow requests the restricted scope `https://www.googleapis.com/auth/drive`. It needs read access to documents independently placed in the inbox and write access to move them. Google grants account-level access under that scope, including access beyond this project's folder. Prefer the dedicated project Google account. `drive.file` would need an app-created or explicitly authorized input path for each applicable file. Publishing status does not establish verification of the restricted scope. [Google Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth), [Restricted-scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)

The adapter now checks the metadata of the file and its parent before downloading original bytes. It checks both applicable folders before moving a file. Workflow folders must be direct children of the configured root with approved names. These are application-side guards. They do not narrow OAuth permissions or make the membership check and subsequent Drive request atomic. Run the live fixture test as a single operator without concurrent folder edits.

## Command after review

```powershell
Set-Location 'C:\Users\hp\Desktop\bridge-invoice-intelligence'
$env:PYTHONPATH = (Resolve-Path '.venv/stage4a').Path
python -m app.drive_oauth --approve-full-drive
```

The helper binds a temporary loopback callback, requests offline access with explicit consent and PKCE, and writes the response only if the required scope and a refresh token are present. It refuses to replace existing token files. The command creates no Drive folders. If using an environment with `.[drive]` installed, the `PYTHONPATH` assignment is unnecessary.

## Evidence and remaining live checks

- `python -m pytest -q` with local Stage 4A and evaluation dependencies returned **64 passed in 4.93s**. Mocked tests check offline consent options, refresh-token presence, refusal to overwrite, and rejection of downloads and moves outside the project workflow. They do not establish live OAuth refresh or concurrency safety.
- Installing the OAuth helper in the default sandbox failed to locate the packages. The escalated PyPI retry installed `google-auth-oauthlib 1.5.0`, `requests-oauthlib 2.0.0`, and `oauthlib 4.0.1` into the ignored `.venv/stage4a` directory. The helper's `--help` loaded without starting consent.
- After consent, use an explicit token refresh and a read-only root lookup. Confirm the root is the active dedicated folder. Initialize twice sequentially, verify one instance of each expected folder and matching IDs, then use only a synthetic practice invoice to verify discovery, download by SHA-256, movement and repeat handling. Keep ambiguous move results for reconciliation. Folder creation is sequentially idempotent in the current implementation. Concurrent first-run folder creation and simultaneous external file moves are still unverified.

## Stage 4B live Drive results

The operator had already generated the OAuth token. The live check refreshed it and read the configured root metadata without another consent flow. It initialized the seven approved folders through two concurrent calls on the same host and two subsequent sequential calls. All four returned the same seven distinct IDs. The private journal at `data/drive-stage4b.json` stores the verified IDs and pending reservations without OAuth secrets.

The live test uploaded one synthetic practice PDF, read its metadata, discovered it once in each of two inbox scans, and downloaded bytes matching the fixture SHA-256. The repeated sightings resolved to one local SQLite job. A move outside the workflow was rejected using the project root itself as the test destination. The actual move into `02_Processing` succeeded. The test then simulated losing that successful response, and the repeated move confirmed the destination without sending another update. The synthetic file was left in `02_Processing` for review.

Commands and results:

- `python -m app.drive_verify --approve-synthetic-drive-test` completed successfully against the authorized Google Drive folder. It exercised real Drive operations and a simulated client-side loss of the successful move response.
- `python -m pytest -q` with the local OAuth and fixture dependencies returned **65 passed in 3.36s**. A mocked interrupted folder creation reused the original reserved ID, handled a 409, and recovered the same folder rather than allocating a duplicate.
- Git ignored the local authorization files and runtime journal. No credential values, private IDs, or document bytes were printed. There is no dashboard screenshot in this evidence.

The folder lock and journal coordinate processes on one host that share the same file path. Google permits same-name folders, so external writers and separate hosts with separate journals are outside this guarantee. Scope remains account-wide at Google even though the application checks workflow parents. Revoked-token behavior has a sanitized CLI error path and was not tested by revoking the live token. HTTPS, Bridge inference, batch processing, and scheduler recovery remain separate gates. [Drive pre-generated IDs](https://developers.google.com/workspace/drive/api/guides/create-file)
