# Google OAuth branding report

5 December 2026. The branding pages are implemented locally and ready for review. The production hostname is proposed.

| OAuth field | Proposed value |
| --- | --- |
| App name | Bridge Invoice AI |
| Homepage | `https://bridge.faloyesamuel.com/` |
| Privacy policy | `https://bridge.faloyesamuel.com/privacy` |
| Terms of service | `https://bridge.faloyesamuel.com/terms` |
| Authorized domain | `faloyesamuel.com` |
| App logo | Empty |

The existing FastAPI app serves the pages, a local stylesheet and the original JSON health response. Interactive API docs and the OpenAPI endpoint are disabled. The website uses no external assets, tracking scripts, upload forms or processing endpoints. The homepage shows a synthetic invoice and explains which parts of the workflow remain planned or unverified. The navigation, footer and homepage source button point to the verified public GitHub repository.

The policy pages describe the current broad OAuth scope, planned use of Drive documents, transfer of original invoice bytes to Bridge, local credential and smoke receipt locations, and operator deletion controls. There is no fixed retention period in the current implementation. Confirm provider terms, retention and permitted Google-data transfer before using real invoices. The public support address is the one supplied for OAuth branding. [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), [Google Workspace developer policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy)

## Verification

- `python -m pytest -q` reported **55 passed in 3.06s** with the local evaluation dependency path. New tests cover the three pages, stylesheet, health, and the absence of public API docs or a processing route.
- A local headless Chromium check used the ASGI test client to supply responses. All three pages loaded at 1440, 768, and 390 pixels without horizontal overflow. Nine screenshots are stored in the ignored `data/branding-review/` directory.
- Git confirmed the existing commits and the ignore rules for `.env` and both OAuth JSON paths. The four Drive settings were verified locally without displaying values. The Desktop OAuth client file is present. OAuth authorization and live Drive verification remain pending.
- Docker is unavailable in the workspace, so the container image and runtime port have not been validated in Docker.

## Coolify deployment after approval

1. Use the root Dockerfile as the build pack for the existing FastAPI app. Configure the container's internal port as `8000` and use `/health` as the HTTP health endpoint. The branding deployment requires no Google or Bridge credentials.
2. At the DNS provider, point the `bridge` subdomain to the approved Coolify server with an A record and an AAAA record only if IPv6 is configured. In Coolify, assign `https://bridge.faloyesamuel.com:8000` to the resource so the proxy terminates public HTTPS and targets the internal port. After deployment, verify valid TLS and successful responses for the homepage, legal pages, stylesheet and health. [Coolify domains](https://coolify.io/docs/core/networking/domains)
3. The branding pages are stateless. If the private processing workload is deployed later, mount persistent storage at `/data` for SQLite and any required runtime records. Restrict filesystem permissions for the runtime user. Store OAuth files and secrets in protected mounts or Coolify secret configuration. Keep processing triggers private and authenticated and test backup and restore. [Coolify storage](https://coolify.io/docs/core/persistent-storage/storage-mounts/overview)

## OAuth publishing gate

Verify that the three branding URLs are public over HTTPS, and confirm domain ownership in Google Search Console if required. Review the final Drive scope and the disclosed transfers with the operator before granting consent. Google classifies full Drive access as restricted. Determine whether an exception applies before assuming production verification or a security assessment can be skipped. Moving out of Testing and completing verification are separate actions. External apps in Testing normally receive seven-day refresh tokens for Drive scopes. [OAuth production readiness](https://developers.google.com/identity/protocols/oauth2/production-readiness/policy-compliance), [Restricted-scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification), [OAuth token lifetime](https://developers.google.com/identity/protocols/oauth2)

## Final policy and scope review

The public policy distinguishes the current public site from the planned operator-run workflow. It covers Drive metadata and original bytes, folder creation and movement, transfer of invoices to Bridge for extraction, local receipts and credentials, operator-managed deletion, and Google Account revocation. Revocation addresses future access. Deleting a local receipt, a Drive original, or a provider-held copy is a separate operation. The review is a disclosure and implementation check. Google approval and production compliance have not been verified. Before real use, confirm provider handling and any onward transfer, verify the consent disclosures, and define and test operating retention and deletion procedures. [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), [Google Workspace developer policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy)

Automatic intake needs to list children of the configured inbox, read original PDF/JPEG bytes, and write the parent change when routing. The full `drive` scope can support these actions for files manually dropped into the inbox, subject to account and file permissions. It is broader than the folder. A read-only scope cannot move files. `drive.file` supports moves for files created by or explicitly opened or shared with the app. The current adapter has no per-file selection or app-managed upload path, so granting access to the root does not establish access to all independently uploaded invoices. Confirm the final scope using a dedicated project Drive before authorizing. [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth), [Drive file parent changes](https://developers.google.com/workspace/drive/api/reference/rest/v3/files)

## Final local review

- `python -m pytest -q` with the local evaluation dependency path reported **55 passed in 2.32s**.
- The existing listener at `127.0.0.1:8000` served all four review routes and both branding image assets with HTTP 200. Chromium checked all three pages at 1440, 768, and 390 CSS pixels, verified their canonical and Open Graph URLs and local navigation, and clicked through the workflow anchor at each width.
- The ignored `data/BRIDGE_STAGE_3B_BRANDING_REVIEW.zip` contains nine screenshots, 870,781 bytes, with SHA-256 `d6ea1eb36b8008a0857bba1d6492d2e13d7974aa3d73ace748265a36bdde113e`. A ZIP integrity check passed.

## Dual-intake site revision

The homepage now separates live-verified Google Drive operations, mock-tested Bridge extraction, and planned Gmail intake and automation. The privacy and terms pages describe separate Gmail consent and the proposed handling of invoice attachments and provenance. `python -m pytest -q` reported **65 passed in 3.69s**. Local headless Chromium loaded all three pages at 390, 768 and 1440 CSS pixels without horizontal overflow and verified the workflow link scroll and implementation status heading. Deployment of this revision remains pending.

## Public TLS verification before redeployment

DNS resolved the approved hostname to the configured IPv4 address. A direct connection to that address preserved the hostname for SNI, certificate validation, and HTTP routing. The server presented a valid Let's Encrypt certificate for the hostname, expiring 4 March 2027 UTC. HTTP returned a permanent 308 redirect to HTTPS. HTTPS GET returned 200 for the homepage, privacy policy, terms, health, favicon, and social card. The public homepage still served the previous content. These checks did not change DNS or proxy settings. A Coolify build log, container runtime verification, and deployment of the revised pages still require the deployment gate.

## Release checklist

1. After publication approval, create an empty **public** GitHub repository named `bridge-invoice-intelligence`. Leave the README, license and ignore templates unselected because this repository has its own. From the repository root, use the exact HTTPS URL returned by GitHub:

   ```powershell
   $repoUrl = 'https://github.com/pharlow226/bridge-invoice-intelligence.git'
   git remote add origin $repoUrl
   git push -u origin main
   ```

   GitHub's public API confirmed the repository exists and is public. After approval and push, verify that the README, MIT license, and docs are visible there. [GitHub publication guide](https://docs.github.com/en/repositories/creating-and-managing-repositories/adding-locally-hosted-code-to-github)
2. After deployment approval, in Coolify choose **New Resource → Public Repository**, supply the verified GitHub URL and branch `main`, select the **Dockerfile** build pack, and set base directory `/` and Dockerfile location `/Dockerfile`. Build and verify the image. Use container port `8000` and an HTTP health check on port `8000`, path `/health`, expected status `200`. The public resource needs no credential variables or mounts.
3. After DNS approval, add the `bridge` A record for the Coolify proxy's public IPv4 address. Add AAAA only if the server serves IPv6. Confirm DNS with `Resolve-DnsName bridge.faloyesamuel.com`. Allow inbound 80 and 443 on the proxy. In Coolify Domains, choose **HTTPS**, enter hostname `bridge.faloyesamuel.com` and target port `8000`. Older single-field interfaces can express that with `https://bridge.faloyesamuel.com:8000`. Public URLs use HTTPS without the internal port. [Coolify domains](https://coolify.io/docs/core/networking/domains)
4. Deploy and verify public TLS plus HTTP 200 for `/`, `/privacy`, `/terms`, `/health` and `/assets/social-card.png`. Confirm the health body is `{"status":"ok"}`. Use the HTTPS branding URLs in the Google review only after they resolve.
5. When the private processor exists, mount a named volume at `/data` and use `SQLITE_PATH=/data/invoices.db`. Make the volume writable by UID/GID `10001:10001`. Use separate protected secret storage for private OAuth material and keep it outside the public branding build. Test token refresh and reauthorization, backups and restore before unattended use. [Coolify storage](https://coolify.io/docs/core/persistent-storage/storage-mounts/overview)
