# Stage 3C Coolify deployment guide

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

- Set `SQLITE_PATH=/data/invoices.db` in the private processing runtime. This setting is reserved until the SQLite engine exists. Run the future scheduler in a single explicitly enabled instance. Test backup and restore for the volume before storing important records.
- Supply `WEKOYA_API_KEY`, `WEKOYA_BASE_URL`, and `WEKOYA_MODEL` as runtime-only values. Use the confirmed Bridge base URL and model. Leave build-time injection off.
- For Drive OAuth use `GOOGLE_DRIVE_AUTH_MODE=oauth`, the approved `GOOGLE_DRIVE_ROOT_ID`, and `GOOGLE_DRIVE_OAUTH_TOKEN_FILE=/run/credentials/drive-oauth-token.json`. Mount the token file separately from the public service, with permissions allowing only authorized operators and the runtime UID to read it. The Desktop client JSON is used to generate the token out of band. Leave `GOOGLE_APPLICATION_CREDENTIALS` empty in OAuth mode. If a future refresh implementation persists token updates, give that private process a protected writable location and test token replacement and recovery.
- Keep the private processor off the public HTTP routes. Verify the final Drive scope, credential refresh and reauthorization procedure, and protected processing controls before enabling any scheduler or Drive mutation.

## Review gate

The Dockerfile and settings have been prepared locally. `python -m pytest -q` with the local evaluation dependency path returned **55 passed in 4.11s**. The first `pip wheel --no-deps` attempt could not reach PyPI from the sandbox (WinError 10013). The approved retry built the wheel from a workspace copy containing only `app/` and `pyproject.toml`. A local Uvicorn process started from that wheel on `0.0.0.0` with Bridge and Google environment variables removed. The check confirmed `/health`, the three branding pages, canonical and Open Graph metadata, the image assets, and GitHub link destinations.

Docker is unavailable in this workspace, so no image build, Linux permission test, or container launch was performed here. Coolify configuration, DNS, deployment, OAuth consent, and paid requests remain pending.
