# Stage 8A publication and Coolify runbook

## Approval boundary

The core release can proceed independently of native Bridge workload evaluation. Preserve the existing workload, the support inquiry and the guarded application-controlled alternative. Confirmed historical direct expenditure is NGN 4.86. The separate NGN 0.87 native-batch estimate remains unreconciled to provider billing.

## GitHub publication after approval

1. On the **existing** Coolify public resource, verify auto-deploy and preview deployments are disabled before any push. Record its deployment SHA and domain settings. Keep it serving the production hostname during candidate preparation.
2. From the project directory, confirm the remote points to the expected repository, fetch the remote head, verify the release SHA, and confirm that the local history is a fast-forward. Use only the explicit main refspec below. If the ancestor check fails, stop and review the remote change.

```powershell
git remote get-url origin
git fetch origin main
git status --short
git merge-base --is-ancestor origin/main HEAD
if ($LASTEXITCODE -ne 0) { throw 'Remote main is not an ancestor of the candidate.' }
git log --oneline origin/main..HEAD
git diff --check HEAD
git push origin HEAD:refs/heads/main
git ls-remote --exit-code origin refs/heads/main
```

3. Compare the returned SHA with git rev-parse HEAD. Verify public access to the README, MIT licence, release documentation and intended source tree. Do not stage local review attachments.

## Coolify preparation and cutover after approval

1. Use the existing Coolify server and a Git-based Docker Compose Application. Select the public GitHub repository, main, base directory / and Compose location /compose.yaml. Disable auto-deploy and previews before saving. Inspect the parsed file and preserve service names. [Coolify Compose documentation](https://coolify.io/docs/applications/builds/docker-compose)
2. Keep both services on one host. Route only web to internal HTTP port 8000. Give worker no domain or port publishing. Both containers run as UID/GID 10001:10001 and use the same named state volume at /data. Keep the Coolify resource and resulting volume identity stable across redeployments.
3. Prepare the two configured host credential directories because the read-only binds require pre-existing paths. Keep them outside the Git checkout, owned by root:10001 with mode 0750, and place authorized-user JSON files there only after credential-provisioning approval. Use root:10001 and 0440 for those token files. Keep Desktop client files local. Adapt host ownership if Docker remaps user IDs. Both services require reviewer token access when live reviewer Drive is enabled. Admin Drive and Gmail files and the Bridge key belong only to worker.
4. Record the old public resource's deployment SHA, route, SSL settings and restoration procedure. Validate the candidate locally on the server through its private network using the application Host header, since the portal accepts only bridge.faloyesamuel.com in this Compose definition. At the approved cutover, detach the hostname from the old resource and attach https://bridge.faloyesamuel.com to web with internal port 8000. Keep the old resource available for rollback. Preserve DNS if it already points to this server. The worker has no ingress.
5. Deploy the verified SHA manually. Inspect web health, the worker heartbeat and container identity before enabling any feature switch. Verify the health check runs using the production Host header. Use the hosted checklist below to decide when each separate activation is safe.

## Initial runtime variables

Use Coolify runtime variables only. Keep build-time and preview injection off. Do not import the workstation .env.

| Variable | Initial setting and purpose |
| --- | --- |
| SESSION_SECRET | Required for web. Generate a strong private string of at least 32 characters and keep it stable across restarts. |
| ADMIN_EMAIL, ADMIN_PASSWORD | Set the administrator identity and a private password of at least 16 characters. |
| DEMO_EMAIL, DEMO_PASSWORD | Use a distinct reviewer identity. Set its password only at the approved reviewer-access gate. |
| SESSION_EXPIRY_HOURS | 8 unless intentionally changed. |
| APP_TIMEZONE | Africa/Lagos. |
| ADMIN_SHARED_DRIVE_QUEUE | true for the integrated storage layout. |
| WORKER_ENABLED | true for an idle heartbeat. Keep all work switches below false initially. |
| SCHEDULER_ENABLED, MANUAL_TRIGGER_ENABLED | false. |
| DEMO_ENABLED, DEMO_LIVE_INFERENCE_ENABLED, REVIEWER_DRIVE_ENABLED | false. |
| WORKER_DIRECT_ENABLED, WORKER_DRIVE_INFERENCE_ENABLED, WEKOYA_BATCH_ENABLED, WORKER_BATCH_PDF_VERIFIED | false. |
| DRIVE_DISCOVERY_ENABLED, GMAIL_DISCOVERY_ENABLED, GMAIL_ENABLED | false. |
| WEKOYA_API_KEY, WEKOYA_MODEL, GOOGLE_DRIVE_ROOT_ID, REVIEWER_DRIVE_ROOT_ID | Leave unset until approved integration activation. Set the key only for worker. |
| OAUTH_HOST_DIR, REVIEWER_OAUTH_HOST_DIR | Existing private host paths. Defaults are /var/lib/bridge-invoice/credentials and /var/lib/bridge-invoice/reviewer-credentials. |

Compose supplies /data/portal and /data/drive-state.json. For later activation use OAuth mode, keep Gmail and Drive tokens mounted read-only, confirm the base URL and tested model, and explicitly apply the approved fixture allowlist and scan scope. Review the [complete environment reference](RELEASE_ACCEPTANCE.md) for reviewer quotas, retention, batch polling and retry intervals.

## Storage, rollback and hosted verification

Before migrating or changing flags, stop both candidate services, preserve a consistent backup of the full shared /data volume including SQLite sidecars and related application state, and verify a restore into a separate volume. Secure backups like production data. Run the candidate on the restored copy and verify schema initialization, account sign-in, migration idempotency and read/write access as UID 10001. Avoid starting two workers against the same volume.

If cutover fails, disable worker execution first, stop the candidate, and restore the previous public resource's hostname and release. Preserve candidate state for review. Restore a backup before downgrading any runtime that cannot safely read the newer schema. Reconcile uncertain provider submissions and preserve spend records before enabling work on a restored volume.

- Verify HTTPS, redirects, homepage, privacy, terms, branding assets and /health with the intended hostname.
- Confirm the worker has no public endpoint and its heartbeat becomes stale when stopped. Restart without changing the mounted volume.
- Verify secure cookies, role isolation, protected PDF and CSV access, quotas and retention. Complete keyboard and assistive-technology review on the hosted portal.
- Before enabling automatic activity, verify each approved credential and integration in isolation. Scope live tests to approved synthetic inputs. Confirm job, event and usage persistence after a controlled restart and correct handling of uncertain work.
- Obtain separate approval before live inference, native batch submission, continuous scheduling, paid evaluation or Live Name publication.

## Stage 8D database initialization

The operator database initializes `intake_scans`, `intake_attachment_observations` and the scan scope index through idempotent creation. Restore the approved state volume into an isolated rehearsal volume and verify existing requests, old analytics, current scan tables, admin-only access, cleanup and interruption recovery with mocked connectors before hosted activation. The image supplies no fixture ledger. Keep the existing hosted `/data/portal/usage.sqlite` authoritative and leave isolated canary ledgers outside production. See the [expenditure audit](STAGE_8D_EXPENDITURE_RECONCILIATION.md).

## Stage 9A publication gate

Use the [final release preparation](STAGE_9A_RELEASE_PREPARATION.md) for the verified base SHA, exact publication commands, Coolify settings, volume rehearsal and hosted verification order. Recovery and retention may run with the scheduler disabled, so rehearse the worker against a restored copy first.
