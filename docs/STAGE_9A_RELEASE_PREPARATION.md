# Stage 9A release preparation

8 December 2026. Frozen application baseline `de21be0ee07ff84316934963acf96480416bad0a` on `codex/stage-8b-enterprise-ui`. The preparation commit updates the public status copy and release documentation. Product code and deployment definitions remain at the frozen baseline.

## Local evidence and publication gates

| Check | Observed result |
| --- | --- |
| Git ancestry | Read-only `git ls-remote` returned GitHub main `7b2133bd1bfc51ab3436285fa9508713beb502ad`. It is an ancestor of the baseline. The baseline is 41 commits ahead and 0 behind. Recheck immediately before publication. |
| Worktree | No tracked changes at the start. Existing untracked Office files and a diagnostic log were left outside Git and the build context. |
| Security | Gitleaks 8.30.1 with full redaction scanned 50 reachable baseline commits and reported zero leaks. A restricted-path audit covered 166 unique historical paths and found none outside the example environment and held-out README exceptions. Exact-value comparison found zero matches for 12 locally configured identifiers. The audit covers available values and reachable objects. |
| Build context and service definitions | Static audit identified 45 allowlisted files and no untracked payload under app. Parsed Compose and inspected the Dockerfile, build context, runtime mounts, service environments, UID/GID, checks, dependencies, and restart policy. Docker CLI/runtime unavailable on this workstation. |
| SQLite rehearsal | On local synthetic state, copied a pre-8D operator database with the SQLite backup API, restored it into a separate file and initialized the new schema twice. The legacy operation and new scan both remained readable. Integrity and foreign-key checks passed. The untouched backup retained the old schema. A first Windows cleanup attempt hit an open SQLite file handle. Explicit connection closure resolved the rehearsal and cleanup on retry. |
| Regression and archive | `python -m pytest -q` with the existing local OAuth dependency returned 164 passed in 86.91 seconds. The desktop ZIP passed CRC checks and contains 79 screenshots and the index for `de21be0`. Public release-status copy passed local Chromium width checks at 390, 768 and 1440 px. |

The operator approved the representative Stage 8 visual design on 8 December 2026. Docker image build and restored-volume rehearsal are open. GitHub publication, Coolify changes, production data changes and any billable request require their own approval.

## Operator actions and Git publication

After separate publication approval, verify the expected repository and disable **Auto Deploy** and **Preview Deployments** on the existing Coolify resource and any candidate Application that tracks this repo. Check other deployment webhooks. Save the current deployment SHA, image ID, host routing and named volume identity. Keep the old route serving while the candidate is prepared. [Coolify automatic deployments](https://coolify.io/docs/applications/deployments/automatic-deployments)

Run from the approved local checkout in PowerShell. Use the full SHA approved at publication, which may include this release-preparation commit.

```powershell
$candidate = '<approved full commit SHA>'
git remote get-url origin
git fetch origin refs/heads/main:refs/remotes/origin/main
if ($LASTEXITCODE -ne 0) { throw 'Remote fetch failed.' }
git show -s --format='%H %s' $candidate
if ($LASTEXITCODE -ne 0) { throw 'Candidate SHA is unavailable.' }
git merge-base --is-ancestor origin/main $candidate
if ($LASTEXITCODE -ne 0) { throw 'Publication would not be a fast-forward.' }
git diff --check "origin/main..${candidate}"
if ($LASTEXITCODE -ne 0) { throw 'Candidate diff check failed.' }
git log --oneline "origin/main..${candidate}"
git status --short
# Execute the approved update only after verifying the SHA and disabled auto-deploy.
git push origin "${candidate}:refs/heads/main"
if ($LASTEXITCODE -ne 0) { throw 'Publication failed.' }
$published = (git ls-remote --exit-code origin refs/heads/main) -split '\s+'
if ($LASTEXITCODE -ne 0 -or $published[0] -ne $candidate) { throw 'Remote SHA differs from the approved release.' }
```

Use the sanctioned GitHub path if branch protection rejects a direct fast-forward. Stop for review if remote history moved. Do not stage local review files or force-update main.

## Coolify configuration after deployment approval

1. Use a Git-based Application on the existing server. Select the repository above and branch `main`. Set build strategy **Docker Compose**, base directory `/` and Compose location `/compose.yaml`. Inspect parsed content and the resolved persistent volume. Keep automatic deployments and previews disabled. [Coolify Docker Compose](https://coolify.io/docs/applications/builds/docker-compose)
2. Assign the domain to **web only**, using `https://bridge.faloyesamuel.com:8000` when entering the service target. Public HTTPS uses port 443. The worker has no domain or published port. Keep the production origin configured in Compose. Preserve the old route until cutover approval, then place it on the new web service.
3. Both containers run as UID/GID `10001:10001` and mount the same named volume at `/data`. Preserve the actual volume name across release and rollback. Set **runtime-only** web session secret and admin password. Keep the existing session secret stable on redeploy. Set reviewer credentials when opening the reviewer gate. Admin Drive and Gmail OAuth files are mounted read-only on the worker only. The reviewer OAuth file is available to both services for authorized protected PDF access and processing when enabled. Bridge key and model are worker-only. Mount prepared host credential directories with root:10001 ownership, directories 0750 and token files 0440. Compose expects the bind directories to exist even with integrations disabled.
4. Set `WORKER_ENABLED=true` for the heartbeat check on the **rehearsal volume**. Keep `SCHEDULER_ENABLED`, `MANUAL_TRIGGER_ENABLED`, `DRIVE_DISCOVERY_ENABLED`, `GMAIL_ENABLED`, `GMAIL_DISCOVERY_ENABLED`, `WORKER_DIRECT_ENABLED`, `WORKER_DRIVE_INFERENCE_ENABLED`, `WEKOYA_BATCH_ENABLED`, `WORKER_BATCH_PDF_VERIFIED`, `DEMO_ENABLED`, `DEMO_LIVE_INFERENCE_ENABLED` and `REVIEWER_DRIVE_ENABLED` false initially. Leave Bridge and Google runtime credentials unset until integration approval. The worker still runs local recovery and retention tasks with scheduling disabled. Rehearse it against a restored copy before connecting it to persistent hosted data.
5. Build and test the approved SHA on the Docker host before cutover. Use `docker compose config --quiet` with restricted runtime environment injection and `docker compose build web worker` on an approved isolated checkout. Verify effective runtime variables by key name and mount destinations only. Web probes `/health` locally with the production Host header every 30 seconds. Worker waits for healthy web, then reports a persisted heartbeat checked every 30 seconds with a 300-second freshness threshold. Both use `unless-stopped`. Worker has a three-minute stop grace period.
6. Confirm the restored rehearsal and baseline state. After approval, take a fresh volume backup, manually deploy the verified SHA and wait for both service checks. Confirm the assigned domain, TLS and persistence before configuring any live integration.

## Backup, migration and rollback

On the approved Docker host, record the running web and worker container IDs and installed image ID. Inspect their actual shared mount with `docker inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' "$WEB_CONTAINER"` and compare both services. Stop worker first, allow its grace period, then stop web. Confirm no writers share the volume, including the previous release.

Store an encrypted or access-restricted backup outside the repository. The following Bash example assumes `STATE_VOL`, `IMAGE_ID`, `BACKUP_DIR` and the new empty `REHEARSAL_VOL` were verified by the operator.

```bash
umask 077
docker volume inspect "$STATE_VOL" >/dev/null
docker run --rm --network none --user 0:0 --entrypoint sh \
  --mount "type=volume,src=$STATE_VOL,dst=/copy,readonly" \
  --mount "type=bind,src=$BACKUP_DIR,dst=/backup" \
  "$IMAGE_ID" -ec 'tar -cpf /backup/state.tar -C /copy .'
sha256sum "$BACKUP_DIR/state.tar" > "$BACKUP_DIR/state.tar.sha256"
sha256sum -c "$BACKUP_DIR/state.tar.sha256"
docker volume create "$REHEARSAL_VOL"
docker run --rm --network none --user 0:0 --entrypoint sh \
  --mount "type=volume,src=$REHEARSAL_VOL,dst=/restore" \
  --mount "type=bind,src=$BACKUP_DIR,dst=/backup,readonly" \
  "$IMAGE_ID" -ec 'test -z "$(ls -A /restore)"; tar -xpf /backup/state.tar -C /restore'
```

Copy the full state volume together so SQLite WAL and sidecars, Drive state, and reviewer workspaces stay consistent. Run SQLite `PRAGMA integrity_check` and `PRAGMA foreign_key_check` against databases in the restored copy. Require `ok` and no foreign-key rows. Confirm permissions with the nonroot candidate image. Initialize `OperatorRequests(Path("/data/portal/operator.sqlite"))` twice on the rehearsal volume and verify legacy operation counts, the two Stage 8D tables, the scan scope index and authorized routes. Run both services only against that restored rehearsal copy. Check sensitive state references without printing values. [Docker volume backup and restore](https://docs.docker.com/engine/storage/volumes/#back-up-restore-or-migrate-data-volumes)

The intended hosted ledger is `/data/portal/usage.sqlite`. Other state includes `/data/portal/accounts.sqlite`, `operator.sqlite`, `native-batches.sqlite`, reviewer workspace job databases and worker status. With the shared administrator queue enabled, the administrator job database is `/data/drive-state.sqlite` and the Drive journal is `/data/drive-state.json`. The image contains no local canary databases or pinned receipt. Review hosted ledger coverage separately before reporting hosted spend.

For rollback, stop the candidate worker and web, preserve the candidate volume and migration evidence, and restore the previous approved image and hostname mapping. If the previous image cannot read the candidate state, restore the pre-change archive into a **new** volume and bind the previous image to it. Verify archive hash, integrity, permissions and role isolation. Keep processing disabled until uncertain submissions, saved outcomes and post-backup ledger entries have been reconciled. Restoring application state does not reverse a provider submission. Leave both volumes available for investigation.

## Hosted acceptance order

### Nonbillable foundation

1. Verify HTTPS, redirect behavior, homepage, privacy, terms, `/health`, and no worker ingress. Check the expected running release SHA.
2. Verify the initialized shared database, operator migration, intended ledger, role-scoped login and logout, secure cookies and cross-workspace denials for invoices, PDF access, analytics and execution history. Enable reviewer sign-in only for the approved controlled check.
3. Observe worker heartbeat and scheduler/inference switches. Test a controlled worker stop and restart. Confirm heartbeat staleness, volume continuity, retained state and authorized replay. Use mocked or seeded synthetic events for SSE reconnect and retention checks on the rehearsal volume.
4. Submit an approved synthetic upload with inference disabled. Check queued state, replay and duplicate reuse, quota and limits from authenticated runtime settings, cross-workspace denial, and protected PDF access or explicit unavailability. Verify natural-language reports and expenditure labels against seeded or already recorded evidence. Check dashboard, tables, inspector and upload at desktop and mobile widths with keyboard and assistive-technology coverage.

### Separately approved integrations without Bridge inference

5. Verify administrator Drive authentication and scoped folder access using the dedicated credential. Verify Gmail read-only scope separately. Confirm Drive still works without Gmail credentials. With inference gates closed, verify one controlled authorized manual scan per approved channel, durable scan and skip records, and canonical reuse on replay. Confirm authorized scoped Drive or Gmail activity and capture counts with sanitized evidence.
6. For automatic ingestion testing, enable only the approved discovery adapter and scheduler after confirming inference remains disabled. Verify a scheduled run without a browser, reported scan history and zero extra transfers on replay. Return switches to the approved resting state.

### Explicit expenditure and scheduling approval

7. Obtain separate approval for each controlled direct or native batch request. Preview the exact synthetic bytes, workspace, processing mode and pricing evidence. Enforce the one-new-request limit for each controlled verification. Observe actual ledger reporting, route and protected PDF access. For native batch, retain unpriced actual charges as unavailable when Bridge omits the charge. Verify failure handling and durable reconciliation before considering a retry.
8. Obtain separate approval for continuous automatic scheduling and live inference. Preserve per-reviewer document limits and the shared active-job ceiling. Confirm off-browser intake and queue draining, duplicate replay, restart recovery and held uncertain attempts before opening the hosted demonstration. Record expected versus observed results with date, scope and cost. Keep native workload evaluation outside this release gate.

## Operator handoff after visual approval

1. Provide access to an isolated Docker-capable rehearsal host or run the build and volume rehearsal there. Inspect the candidate's parsed Compose configuration, restore an approved backup into a new named volume, and capture integrity, UID/GID and initialization results before connecting a candidate to hosted state. Keep all live switches off.
2. In Coolify, verify Auto Deploy and Preview Deployments are disabled for resources tracking this repository. Confirm any independent deployment webhook is paused, and record the current application commit, routing and actual volume name. Preserve the running release.
3. Approve publication separately by naming the full candidate SHA and confirming Coolify will not deploy it automatically. Use the guarded Git commands above after approval. Approve deployment and each hosted activation separately.

## Hosted demonstration profile

The initial disabled configuration above remains the rehearsal baseline. The hosted demonstration profile enables `WORKER_ENABLED`, `SCHEDULER_ENABLED`, `MANUAL_TRIGGER_ENABLED`, `DRIVE_DISCOVERY_ENABLED`, `GMAIL_ENABLED` and `GMAIL_DISCOVERY_ENABLED`. Keep `WORKER_DIRECT_ENABLED`, `WORKER_DRIVE_INFERENCE_ENABLED`, `WORKER_BATCH_PDF_VERIFIED`, `WEKOYA_BATCH_ENABLED` and `DEMO_LIVE_INFERENCE_ENABLED` false until separate inference approval. Configured discovery can admit invoices and transfer approved eligible originals even when inference is disabled. Keep the workstation worker and scheduler disabled while the hosted worker owns intake.

Before applying this profile to Coolify, provision the administrator password or confirm an existing account. Confirm the administrator Drive folder and the separate Gmail read-only and Drive OAuth credentials. Install the two authorized-user files as `drive-oauth-token.json` and `gmail-oauth-token.json` in the configured worker host credential directory. The worker sees them under `/run/credentials`. The 8 December 2026 workstation check confirmed the authorized-user fields and recorded scopes in both local files, and both private environment files passed application settings parsing. Hosted token mounts, token refresh, folder access and scheduled Gmail discovery require their own hosted checks.

## Production configuration and credential installation

Use the existing Bridge application in Coolify with GitHub branch `main`, base directory `/` and Compose location `/compose.yaml`. Attach the production hostname to web on port 8000 and let both services use the same named `/data` volume. Apply the nonbillable runtime profile first. Leave the workstation worker and scheduler off. The separate approval-gated profile enables direct and batch processing after hosted checks and explicit expenditure approval. Load account passwords through a secured management connection. Check that the administrator and reviewer accounts can sign in using their own workspaces.

The server mounts the administrator and Gmail files read-only under `/run/credentials` and the reviewer file read-only under `/run/reviewer-credentials`. For a fresh installation, use a private temporary directory on the VM and copy only the three authorized-user token files through SSH/SCP. Use the existing VM login and private key locally. From the project directory in PowerShell, set `$vmLogin` and `$vmKey` to that login and key path, then run:

```powershell
$staging = ssh -o StrictHostKeyChecking=yes -i "$vmKey" "$vmLogin" 'umask 077; mktemp -d'
if ($LASTEXITCODE -ne 0 -or $staging -notmatch '^/tmp/tmp\.[a-zA-Z0-9]+$') { throw 'Could not create private staging' }
scp -o StrictHostKeyChecking=yes -i "$vmKey" credentials/drive-oauth-token.json credentials/gmail-oauth-token.json credentials/reviewer-drive-oauth-token.json "${vmLogin}:${staging}/"
if ($LASTEXITCODE -ne 0) { throw 'Credential transfer failed' }
```

Set `staging` to the returned staging directory in the trusted VM session. Use the installation commands below for a fresh installation. Remove the three staged token copies and the empty staging directory after successful verification.

```bash
sudo install -d -m 0750 -o root -g 10001 /var/lib/bridge-invoice/credentials /var/lib/bridge-invoice/reviewer-credentials
sudo install -m 0440 -o root -g 10001 "$staging/drive-oauth-token.json" /var/lib/bridge-invoice/credentials/drive-oauth-token.json
sudo install -m 0440 -o root -g 10001 "$staging/gmail-oauth-token.json" /var/lib/bridge-invoice/credentials/gmail-oauth-token.json
sudo install -m 0440 -o root -g 10001 "$staging/reviewer-drive-oauth-token.json" /var/lib/bridge-invoice/reviewer-credentials/reviewer-drive-oauth-token.json
sudo setpriv --reuid=10001 --regid=10001 --clear-groups test -r /var/lib/bridge-invoice/credentials/drive-oauth-token.json
sudo setpriv --reuid=10001 --regid=10001 --clear-groups test -r /var/lib/bridge-invoice/credentials/gmail-oauth-token.json
sudo setpriv --reuid=10001 --regid=10001 --clear-groups test -r /var/lib/bridge-invoice/reviewer-credentials/reviewer-drive-oauth-token.json
```

Run the hosted acceptance checklist above on the nonbillable configuration. Use isolated synthetic SQLite state for restoration and migration. Verify OAuth authorization and parentage, bounded Gmail PDF discovery, a browser-independent scheduled tick, duplicate replay, workspace isolation, protected PDF access and persistence across a worker restart before approving inference.

## 9 December 2026 startup incident

The first ARM64 Compose build completed. The runtime web container exited during administrator provisioning because both configured passwords were 13 characters. The application requires 16–256 characters. Docker showed exit code 1, a restart loop and an empty health probe log. The effective web probe matched Compose, and the worker waited for web health as configured.

SSH inspection confirmed both services referenced the same named volume. The volume root had owner and group 10001 with mode 0700. The accounts database existed and passed a read-only SQLite integrity check. Startup stopped before operator and usage database initialization. Both services had read-only reviewer credential mounts, and the worker had the separate read-only administrator credential mount.

The exact previous administrator password, reviewer password and session secret matched metadata in both failed images. Prepare replacement values before any new build. The ignored nonbillable and final profiles now share distinct 48-character passwords and a fresh 64-character session secret. The old session secret is retired when the corrected deployment starts. In Coolify, set Build time to Not available during build and Runtime to Available in the container for these three keys and any API key. Use the web runtime settings for account credentials and the worker runtime settings for provider access as defined in Compose. If Advanced offers Build arguments, choose Managed manually in Dockerfile because the project has no required build arguments. Rebuild without cache after the redeployment gate is lifted. Verify the new images exclude all three secret values and clear the superseded images and build cache through a separately scoped cleanup.

The failed deployment also had batch and reviewer live inference switches enabled and Drive and Gmail discovery disabled. Reconcile Coolify with the nonbillable profile. Keep Gmail, Drive, manual triggers, reviewer access and scheduling enabled. Keep the direct, batch and reviewer live inference switches false. The production volume and mounted OAuth files remain in place.

Local verification reproduced the provisioning failure with a synthetic 13-character password. The corrected profile initialized an isolated database and returned HTTP 200 from both /health and /portal with the production Host header. The focused portal and public branding suite passed 8 tests in 9.32 seconds.

### Fresh administrator Drive journal

Discovery needs the shared Drive journal at `DRIVE_STATE_FILE`. The deployed build on 9 December 2026 expected this file to exist. The hosted journal was initialized under the application UID by verifying and binding the seven existing workflow folders. A second initialization preserved the journal bytes. The updated worker can perform this bootstrap when discovery encounters a fresh volume. It uses the journal lock and rejects missing or ambiguous bindings before writing. See [architecture](ARCHITECTURE.md).

Hosted nonbillable acceptance verified both manual scans, all three intake sources on one canonical synthetic job, and scheduled replay after a worker-only restart. The restart preserved seven bindings, four administrator queued jobs, one reviewer queued job and zero usage rows. Cross-workspace details, PDFs and traces returned 404, and reviewer access to administrator usage returned 403. The reviewer owner PDF remained unavailable while the original was awaiting reviewer Drive staging. Controlled billable inference still requires exact-job approval and review of the current queue.

The fresh-journal change passed 40 targeted tests and the full 167-test suite (106.74 seconds). Coverage includes stable replay and rejection of missing or ambiguous folders without a partial journal or Google Drive writes.

## Continuous administrator processing

The nonbillable profile keeps all inference switches off and retains the Drive demo admission policy. Existing deployments inherit these defaults after release publication. Use the full nonbillable profile for a future settings import. Import the final profile only after separate continuous-inference approval and a queue and spend review. Coolify variables are runtime-only. A changed environment requires a deployment to take effect.

| Variable | Default | Purpose |
| --- | --- | --- |
| ADMIN_INVOICE_ADMISSION | demo | Drive hash allowlist in demo mode. The final profile uses authorized mode with verified sources and bounded PDF validation. |
| ADMIN_DAILY_BUDGET_NGN | 50 | Shared administrator daily admission budget in the application timezone. |
| ADMIN_MONTHLY_BUDGET_NGN | 500 | Shared administrator calendar-month admission budget. |
| ADMIN_DAILY_SUBMISSION_LIMIT | 10 | Maximum admitted administrator documents per day across direct and batch. |
| ADMIN_MAX_CONCURRENT_JOBS | 1 | Shared administrator active job limit, including unresolved submissions. |
| ADMIN_RESERVATION_NGN | 7 | Per-document admission hold, retained for unpriced or uncertain processing. |

The initial limits above are for the synthetic demonstration. A reservation is an admission estimate rather than a provider-enforced charge ceiling. Review the model tariff and supported document sizes before expanding beyond the synthetic corpus. Actual charges can exceed individual holds. A recorded overage stops subsequent admission when the remaining budget is insufficient. Review unresolved reservations, queue eligibility and provider usage before widening the limits. A confirmed connect-only failure permits one retry. Ambiguous provider responses require reconciliation.

The hosted controlled runs used two direct submissions and one native batch item, totaling 3,332 tokens and NGN 2.90 in reported direct charges. The batch charge was unavailable. Each same-byte replay reused its canonical job without another charge. Jobs 2 and 4 remain queued. Their existing scoped originals match synthetic fixtures invoice-018 and invoice-016, pass PDF admission and have completed Gmail checkpoints. Each is a direct-mode candidate after approval. Historical direct observations suggest NGN 1.45–1.74 each. This is a planning estimate.

## 9 December 2026 hosted continuous activation

Coolify ran commit 58a8a8d with both services healthy and zero restarts. A value comparison without logging credentials matched all 73 settings in both containers. This exposes an outstanding service-scoping defect: the web environment also received the Wekoya key. Verify per-service scoping and rotate the key after correcting it. The check did not establish external disclosure.

The normal worker routed administrator jobs 2 and 4 to the verified Drive Human Review folder. Each returned 16 extracted fields. Job 2 lacked due-date and tax detail and its printed arithmetic could not be checked. Job 4 failed the tax comparison. Job 2 used 1,102 tokens and reported NGN 1.51. Job 4 used 1,143 tokens and reported NGN 1.67. Both NGN 7 reservations settled to their reported charges. The ledger contains five attempts and 5,577 tokens, with NGN 6.08 reported and one earlier unpriced native batch. There are no pending reservations.

Durable scheduled Drive and Gmail scans completed approximately five minutes apart. The manual Drive and Gmail scans and the portal Process Now operation completed. The portal operation ran against an empty eligible queue. Code inspection confirms that the portal action skips the shared administrator Drive queue. That queue drains through a separate five-second worker task. Demonstration of a button causing new shared administrator inference remains outstanding. Administrator and reviewer duplicate uploads reused job 1 in their own workspaces. Usage remained unchanged across the administrator manual/replay checks. Reviewer access to administrator operations returned 403 and to the administrator document returned 404.

## Wekoya key rotation after service isolation

Coolify applied the shared resource value to both services despite the attempted Compose overrides. Use the existing worker-only read-only mount instead. Install the current key at `/var/lib/bridge-invoice/credentials/wekoya-api-key` on the OCI host with owner `root:10001` and mode `0440`. Hosted Compose points `WEKOYA_API_KEY_FILE` at `/run/credentials/wekoya-api-key`. The complete updated Coolify profiles leave `WEKOYA_API_KEY` empty. Import the active final profile through secured Developer View, save, verify that the shared key field is empty, and redeploy. Verify both container environments, web mount scope, health and image metadata without logging values.

After service isolation is verified:

1. Create a replacement key in Wekoya and leave the current key active.
2. Atomically replace the worker-only key file over the established SSH connection. Preserve root:10001 ownership and mode 0440. Keep the shared Coolify key entry empty. The worker reads the key at startup, so redeploy after replacing the file.
3. Verify the worker has the replacement and the web service has no key value or mount access. Verify authentication with a separately approved synthetic reviewer run if it has not been established through a supported nonbillable check.
4. Revoke the previous key only after replacement verification. Keep both values out of Git, logs and chat.

The earlier runtime audit also found the portal passwords and session secret in the worker environment. They remain a separate service-scoping issue. The administrator Google OAuth files are already on a worker-only bind mount. The reviewer token is shared intentionally for worker staging and web PDF retrieval.

## Coordinated portal credential cutover

Store the web authentication JSON in /var/lib/bridge-invoice/portal-auth/auth.json with root:10001 ownership and mode 0440. The parent directory is 0750. The web container mounts it read-only and selects it explicitly at startup. The worker does not mount that directory. Leave ADMIN_PASSWORD, DEMO_PASSWORD, SESSION_SECRET and WEKOYA_API_KEY empty in the complete Coolify profiles and retain their runtime-only directives. Local development still loads the populated private .env.

Import and save the final profile through secured Coolify Developer View. Saving updates stored configuration. Keep the current containers running and wait for publication authorization. Do not click Restart or Redeploy on the old code, whose Compose definition still requires a shared session secret. The subsequent GitHub deployment must use the new Compose definition. Startup rotates passwords against the existing SQLite account records and invalidates old sessions. Verify both logins and the credential mount boundaries after the rollout.

Application usage comes from one SQLite ledger. The current hosted snapshot contains 5 attempts, 5,577 tokens and NGN 6.08 in provider-reported charges, with one unpriced batch item. The Wekoya screenshots show NGN 25.98 across 11 account requests in 30 days and NGN 12.68 on the previous key. The periods and request IDs are not matched. Historic local canaries recorded NGN 4.86 and are separate evidence. Administrator budget enforcement and reviewer quota enforcement remain separate. Proposed platform-wide and reviewer monetary controls require implementation and approval.
