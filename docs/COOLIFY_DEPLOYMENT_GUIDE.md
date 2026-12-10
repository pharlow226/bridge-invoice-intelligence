# Stage 3C Coolify deployment guide

> **Historical stage note (10 December 2026):** This guide preserves the original Stage 3C credential-free single-container public website rollout. Production (`1e29aa3`) now runs the two-service Docker Compose stack (`compose.yaml`: `web` + `worker`, `Dockerfile.portal`, service-scoped read-only credential mounts, and persistent `/data` volume) on OCI via Coolify. See [Stage 9A Release Preparation](STAGE_9A_RELEASE_PREPARATION.md), [Native Batch Accounting Release](NATIVE_BATCH_ACCOUNTING_RELEASE.md), [Global Expenditure Safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md), and the [Capability Matrix](CAPABILITY_MATRIX.md) for current deployment configuration.

For the authenticated web and worker Compose deployment, see the [native batch accounting rollout](NATIVE_BATCH_ACCOUNTING_RELEASE.md) for the worker-only provider account switch, access requirements and gated historical writeback.

The public service runs the existing FastAPI app. The image installs the base package using Python 3.12 and starts Uvicorn as UID/GID `10001:10001`. Google Drive, evaluation, and test dependencies are optional and excluded from the public image. Uvicorn serves branding pages, assets, and a process health check. It does not load application credentials, open a database, start jobs, or expose document-processing routes.

## Configure the resource after approval

| Coolify field | Value |
| --- | --- |
| Project/environment | Existing project and approved environment |
| Server | Existing Coolify deployment server |
| Resource source | Public Repository |
| Repository URL | `https://github.com/pharlow226/bridge-invoice-intelligence` |
| Branch | `main` |
| Build pack | Dockerfile |
| Base directory | `/` |
| Dockerfile location | `/Dockerfile` |
| Start command | Use the Dockerfile CMD, `uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| Ports Exposes | `8000`. Leave host port mappings empty |
| Production domain | Hostname `bridge.faloyesamuel.com`, protocol HTTPS, target port `8000` |
| Healthcheck | Enabled, HTTP GET, port `8000`, path `/health`, expected status `200` |
| Health response | `{"status":"ok"}` |
| Persistent storage | Named volume `bridge-invoice-data` mounted at `/data` |
| Public-stage environment variables | None. Leave automatic imports from `.env.example` unselected |
| Auto deploy and scheduled tasks | Disabled for this rollout |

After approval to publish the local Stage 3C changes to `main`, choose **New Resource → Public Repository**, paste the URL, and select **Check Repository**. Confirm `main`, choose the build pack, and save the settings above. In Coolify versions with a single domain input use `https://bridge.faloyesamuel.com:8000` to target the internal port. Visitor URLs omit `:8000`. Under persistent storage, add a named volume with destination `/data`. The Dockerfile prepares that directory for the non-root user. An existing volume or bind mount can mask those permissions, so check ownership before the future processor writes to it. The landing pages remain stateless. [Public repository source](https://coolify.io/docs/applications/sources/public-repositories), [Dockerfile build pack](https://coolify.io/docs/applications/builds/dockerfile), [Health checks](https://coolify.io/docs/applications/configuration/health-checks), [Storage mounts](https://coolify.io/docs/core/persistent-storage/storage-mounts/overview)

## Configure DNS and verify HTTPS after approval

At the DNS provider for `faloyesamuel.com`, set the `bridge` **A** record to the existing Coolify proxy server's public IPv4 address. Confirm the IP in the server configuration. Add an AAAA record only if the proxy serves that hostname on IPv6. The proxy needs inbound TCP 80 and 443. Configure HTTPS in Coolify, then select **Deploy** and inspect the Docker build and application logs. [Coolify domains](https://coolify.io/docs/core/networking/domains)

```powershell
Resolve-DnsName bridge.faloyesamuel.com -Type A
$base = 'https://bridge.faloyesamuel.com'
foreach ($path in '/', '/privacy', '/terms', '/assets/favicon.png', '/assets/social-card.png', '/health') {
    $response = Invoke-WebRequest -Uri "$base$path" -UseBasicParsing -ErrorAction Stop
    if ($response.StatusCode -ne 200) { throw "Unexpected status at $path" }
    if ($path -eq '/health' -and ($response.Content | ConvertFrom-Json).status -ne 'ok') {
        throw 'Unexpected health response'
    }
    "$path $($response.StatusCode)"
}
```

Check the certificate for the public hostname and confirm browser navigation, canonical URLs, Open Graph image, and the GitHub links. Only then use the public URLs in the Google OAuth publishing review.

## Private runtime configuration for the later processor

### Public release

Leave the Coolify runtime and build-time variable lists **empty**. Do not bulk-import `.env.example`. The FastAPI entry point reads neither Bridge nor Drive credentials, and starts no scheduler, Gmail client, or database connection. The Dockerfile sets no integration build arguments. The public image installs the base package without the `drive` extra and omits evaluation fixtures. Run the first Bridge PDF smoke test locally with the approved PDF and category enum. [Smoke-test plan](SMOKE_TEST_PLAN.md)

### Runtime template for a separately approved private processor

The following are the variables the current Bridge and Drive adapters read. Set them only on the future private worker, after its image includes the `drive` extra and its entry point is implemented and tested. Replace placeholders privately before use. Mark values **runtime only**, with build-time and preview injection off.

```dotenv
WEKOYA_API_KEY=<PRIVATE_BRIDGE_API_KEY>
WEKOYA_BASE_URL=https://wekoya-api.wekoya.tech/v1
WEKOYA_MODEL=gemini-3.5-flash-lite
GOOGLE_DRIVE_ROOT_ID=<AUTHORIZED_PROJECT_ROOT_FOLDER_ID>
GOOGLE_DRIVE_AUTH_MODE=oauth
GOOGLE_DRIVE_OAUTH_TOKEN_FILE=/run/credentials/drive-oauth-token.json
```

| Setting | Requirement |
| --- | --- |
| `WEKOYA_API_KEY`, `WEKOYA_MODEL` | Required when calling the Bridge adapter. Confirm account entitlement and model choice first. |
| `WEKOYA_BASE_URL` | Optional. The adapter defaults to the HTTPS Bridge API base shown above. |
| `GOOGLE_DRIVE_ROOT_ID`, `GOOGLE_DRIVE_AUTH_MODE`, `GOOGLE_DRIVE_OAUTH_TOKEN_FILE` | Required for the OAuth Drive adapter. |
| `GOOGLE_APPLICATION_CREDENTIALS` | Leave unset in OAuth mode. The current adapter uses it only in service-account mode. |
| `APP_TIMEZONE=Africa/Lagos` and the interval/cron placeholders | Reserved. No deployed code reads them yet. |
| Scheduler, Gmail and application environment | No supported enable/disable or environment-mode variables exist. The public startup command never starts these components. |

### Storage and credential provisioning

- Mount the named `bridge-invoice-data` volume at `/data` for SQLite in the future private worker. UID/GID `10001:10001` needs read, write and traverse access so SQLite can create the database, WAL and shared-memory files. For a fresh, dedicated host bind directory, use ownership `10001:10001` and mode `0700`. Verify the actual mounted permissions from inside the container.
- After approval, provision the authorized-user JSON through the existing encrypted server administration channel. Store it outside the repository and build context in a private host directory. On a Linux host without user-namespace remapping, the directory can be owned by `root:10001` with mode `0750` and the token file by `root:10001` with mode `0440`. Bind-mount the individual file read-only at `/run/credentials/drive-oauth-token.json`. Verify it is readable from the runtime user and that the mount is read-only. With UID remapping, adapt ownership to the actual host UID/GID mapping.
- The Desktop OAuth client JSON is used by the local browser-consent tool. It has a fixed local path and no environment variable. Keep it on the operator's workstation. The deployed Drive adapter only needs the authorized-user token file. The SDK can refresh an access token in memory. The current code does not write updated credentials back to disk. Handle reauthorization and rotation through the separate local workflow.
- Use the secured administration interface before configuring any secret. Keep processing triggers private and authenticated. Verify the Drive scope, auth failure handling, backups and restore, and the job activation gates before enabling automation.

### Deployment verification

1. Confirm the intended Git SHA in the Coolify build log and verify successful container startup on port `8000`. Check the runtime identity using `id` and confirm UID/GID `10001:10001`.
2. In the public resource, verify the environment list contains no integration credentials, secret files are absent, auto-deploy is off, and no scheduled tasks are configured. Confirm the public command is Uvicorn.
3. Verify HTTPS and the homepage, privacy, terms, health, favicon and sharing card using the checks above. Verify the homepage shows the revised dual-channel workflow and implementation status.
4. Only on the future private worker, check `test -w /data` and `test -r /run/credentials/drive-oauth-token.json` as the runtime user. Check the secret mount is read-only without printing its contents. Test SQLite persistence and restore before using real invoices.

## Review gate

The Dockerfile and settings have been prepared locally. `python -m pytest -q` with the local evaluation dependency path returned **55 passed in 4.11s**. The first `pip wheel --no-deps` attempt could not reach PyPI from the sandbox (WinError 10013). The approved retry built the wheel from a workspace copy containing only `app/` and `pyproject.toml`. A local Uvicorn process started from that wheel on `0.0.0.0` with Bridge and Google environment variables removed. The check confirmed `/health`, the three branding pages, canonical and Open Graph metadata, the image assets, and GitHub link destinations.

Docker is unavailable in this workspace, so no image build, Linux permission test, or container launch was performed here. Coolify configuration, DNS, deployment, OAuth consent, and paid requests remain pending.

## Authenticated portal and reviewer ledger

The public Coolify site remains credential-free. Keep the portal runtime template dormant until the authenticated deployment is reviewed. The administrator and reviewer password variables, session secret, upload limits, unified admission ledger and response-based expenditure reports are detailed in [portal runtime and billing](PORTAL_RUNTIME_AND_BILLING.md). Preserve the account, workspace and usage SQLite files across redeployments. Supply the future worker with the inference key only at runtime.

See [release integration verification](RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.

For scheduler and administrator manual controls, use the supported Compose environment settings in the [execution trigger reference](EXECUTION_TRIGGERS.md). Keep manual triggers off until the private worker and its integrations are reviewed.

Use the [Gmail runtime and provenance reference](GMAIL_INTAKE_VERIFICATION.md) for the dedicated inbox filter, separate token, administrator Drive handoff, and synthetic allowlist. Keep intake off until authorized.

For optional reviewer Drive storage, provision the separate reviewer token mount and owner-only container documented in [reviewer Drive storage](REVIEWER_DRIVE_STORAGE.md). Keep reviewer storage and live inference disabled pending approved verification.

Use the [scheduler acceptance guide](SCHEDULER_ACCEPTANCE.md) to distinguish initial portal availability from active private execution. After approval, verify the running worker, persistent state, scheduled trigger history and restart behavior independently of a browser session.

## Integrated release candidate

Use `compose.yaml` for the authenticated web and private worker services. Keep both on the same Docker host with one worker replica and the shared `state:/data` volume. Only web receives ingress. Set worker feature switches explicitly during each approved gate. See the [release acceptance report and environment reference](RELEASE_ACCEPTANCE.md).


Before hosted acceptance, preserve a timestamped SQLite backup and verify ownership, migrations and rollback with both portal and worker stopped. Bring up the portal and inspect HTTPS, sign-in and scoped document access before starting the private worker. Check its heartbeat before approving scheduler activation. Keep worker-only secrets and OAuth files out of the build and out of the public FastAPI application.


## Stage 8A integrated release

Use the [Stage 8A publication and Coolify runbook](STAGE_8A_RELEASE_RUNBOOK.md) for the authenticated candidate and controlled cutover. The sections above describe earlier public-only deployments.
