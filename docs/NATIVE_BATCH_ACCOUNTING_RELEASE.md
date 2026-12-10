# Native batch accounting and Wekoya account monitoring

9 December 2026. Local release candidate. Production writeback, publication and rollout require approval.

> **Status update (10 December 2026):** This release and the historical ₦0.87 single-item batch charge reconciliation completed hosted production acceptance (deployed in `9398b42` and carried forward in `1e29aa3`: hosted expenditure ₦8.70 across 6 attempts, 6,739 tokens, 0 unpriced items; Wekoya account monitoring operational). The subsequent global expenditure safeguards candidate adds 6 settings (73 -> 79 Coolify assignments) and is locally verified awaiting rollout. See [Capability Matrix](CAPABILITY_MATRIX.md) and [Global Expenditure Safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md).

## Batch settlement

The existing native batch registry binds the provider batch to a workspace, account, role, canonical job and reserved attempt. A result-level reported charge takes precedence. The fallback requires a matching completed provider batch, a single submitted and completed item, a matching result correlation and provider request ID, and an explicit NGN amount in the status response. A batch-level amount is left unallocated when the batch contains multiple items. Invalid extraction preserves available model, request, token, latency and charge metadata without retaining malformed response content. The invoice decision remains independent of whether the response was billed.

The usage database gains an additive `batch_charge_audit` table. A SQLite write transaction takes the write lock, checks the existing attempt and records the amount, batch and request correlation, source and timestamp while upgrading the same row. A repeat with identical evidence is a no-op. Conflicting identifiable charges fail closed. The worker saves the processing outcome before settlement and can resume using that receipt and the existing batch status. Original receipts, request counts and tokens are preserved. There is no invoice or extraction schema change. The usage table is created by the existing ledger constructor on normal startup. Back up the volume before the rollout; no manual DDL is needed.

## Provider account profile

Use the existing approved complete Coolify profile and persistent volume. Rebuild both web and worker from the approved revision. Keep all current authentication, scheduler, model, inference, quota, intake, Drive and Gmail settings at their approved values. The settings relevant to this change are:

| Setting or mount | Requirement |
| --- | --- |
| `WORKER_WEKOYA_ACCOUNT_ENABLED` | New worker-only Compose switch. Default `false`. Set `true` only for the approved account-monitoring rollout. |
| `WORKER_ENABLED` | Existing private worker remains enabled. The monitor can refresh with invoice scheduling disabled. |
| `WEKOYA_API_KEY_FILE` | Existing worker-only read-only credential mount at `/run/credentials/wekoya-api-key`. The key must have `usage` access for the intended wallet. Keep shared `WEKOYA_API_KEY` blank in hosted settings. |
| `WEKOYA_BASE_URL` and `WEKOYA_MODEL` | Preserve the approved HTTPS Wekoya base URL and current worker model. Account calls do not submit a model request. |
| Portal data directory | Web and worker retain their approved shared persistent volume. Only the sanitized cache is read by the web endpoint. |
| Native batch flags | Preserve the approved `WEKOYA_BATCH_ENABLED` and `WORKER_BATCH_PDF_VERIFIED` values. Monitoring and historical reconciliation do not enable new submissions. |

The private worker reads `GET /v1/wallet` and `GET /v1/usage/summary`. It persists the latest successful NGN spendable credit, 30-day UTC charges, request count, window and freshness metadata. It uses bounded payloads and timeouts, a 15-minute success interval, and failure backoff from one to 15 minutes. A 30-minute-old snapshot is stale. Errors leave the last successful figures available with an unavailable status. The application avoids comparing provider totals with ledger totals until equivalent windows and attributable records are established. Provider scope depends on the key grant. Verify the hosted key can see the intended wallet and usage window before treating the snapshot as account-wide. Account readers never receive credentials, funding details or raw provider responses.

## Proposed production writeback

1. Obtain release authorization. Back up the portal and canonical administrator job databases and batch registry. Rehearse the command against copies of those databases first and preserve the originals.
2. Prepare a private JSON file available to the worker. It contains `workspace`, numeric canonical `job`, `batch_id`, `request_id` and integer `expected_minor` from the approved evidence. The approved historical amount is 87 kobo. Keep identifiers and the file private.
3. In the approved worker runtime, use `python -m app.background_worker --root <portal-data-directory> --reconcile-batch <private-json-path>` for the checks. This uses the worker lock and one read-only provider status request. It verifies the original unpriced receipt and existing usage row. A dry run does not write back a charge. Normal database initialization may create the additive audit table if absent.
4. After approval of the matching dry run, run the same command with `--apply-batch-charge`. Repeat it once to verify idempotency. Verify one audit entry, one updated inference attempt, and unchanged tokens and attempts.
5. Compare the expected ledger snapshot below and test authorization in both dashboards. If new inference has occurred since the operator's baseline, compare the affected historical row and the 87-kobo increase in the same bounded cohort.

| Scope | Reported expenditure | Tokens | Attempts |
| --- | ---: | ---: | ---: |
| Platform | NGN 8.70 | 6,739 | 6 |
| Administrator | NGN 5.50 | 4,490 | 4 |
| Reviewer | NGN 3.20 | 2,249 | 2 |

Expected all six historical attempts priced. The hosted writeback and hosted verification are pending. Global spending and cross-role concurrency changes remain separate.

## Local canary rehearsal

Read-only backups of the saved local canary registry, jobs and ledger were copied into an isolated directory. Three read-only provider status calls covered the dry run, apply and replay. The isolated ledger increased by 87 kobo and priced one existing attempt. Its attempt count, token count and original receipt were unchanged. No hosted databases were accessed.

## Coolify preparation and hosted acceptance

The full private production import has 73 assignments. Its sole assignment change is `WORKER_WEKOYA_ACCOUNT_ENABLED=true`. The nonbillable profile and the local environment use `false`. All Coolify assignments retain their runtime-only directives. The four shared password, session and API key variables remain empty in both imports. Use the same credential mounts and named data volume. The deployed `eb96405` Compose file neither maps nor uses the new setting. Saving the profile does not activate monitoring in that release.

1. After the operator confirms the complete profile is saved and explicitly authorizes release, record the running Git revision, image references, existing volume name and prior import profile. Before rollout, use SQLite's online backup API to copy the usage ledger, native batch registry and canonical administrator job database to secured storage outside the application volume. Take the related backups while processing is quiescent so the databases represent the same point in time. Run `PRAGMA integrity_check` on the copies and rehearse restoration into an isolated directory. Preserve the original volume.
2. Publish the approved revision and rebuild both Coolify services against that revision and the existing volume. Inspect actual container image revisions, healthy web and worker processes, stable worker heartbeat, and named mounts. Check that all credential mounts are read-only. Within the worker, check that the mounted Wekoya file is readable under the configured UID. Within the web container, verify that the worker credential directory is absent, the key-file variable is absent, and any shared key variable is blank. Check web-only authentication mount isolation in the worker. Return only pass or fail for credential checks.
3. Confirm the additive `batch_charge_audit` table exists and the ledger passes integrity checks before writeback. Verify that the worker refreshes the wallet and usage summary using its mounted key and that the administrator snapshot contains a fresh UTC reporting window. Check reviewer denial of the account endpoint and scoped reviewer usage. Inspect the ledger totals before the historical operation.
4. Follow the historical dry run, apply and replay procedure above. Confirm that the original receipt and token and attempt counts are preserved. Verify canonical inventory, deduplication, status and health using existing records. Acceptance should trigger no billable inference.
5. If the release fails, roll back to the previously recorded image revision and prior complete profile on the same named volume. The prior revision ignores the additive audit table. Keep any successfully verified writeback. If the ledger itself needs recovery, stop writes, preserve the post-release database files, compare intervening activity and rehearse the repair on copies before using a verified backup. Check health and ledger totals again after recovery.

Provider amounts refresh independently. The recorded 30-day account total of NGN 27.73 and historical non-hosted amount of NGN 19.03 are reconciliation evidence. The dashboard should derive comparisons only from equivalent windows and supported attribution. Historical development charges stay outside the hosted invoice ledger.
