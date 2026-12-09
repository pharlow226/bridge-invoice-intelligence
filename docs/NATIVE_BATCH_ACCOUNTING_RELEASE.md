# Native batch accounting and Wekoya account monitoring

9 December 2026. Local release candidate. Production writeback, publication and rollout require approval.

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
