# Architecture

FastAPI serves the website and authenticated workspaces. The private Python worker handles intake scans, inference, routing and recovery. Both services share the persistent SQLite state mounted at `/data` in the Compose deployment. The public `GET /health` endpoint checks the web process without calling external providers.

## Hosting infrastructure

```mermaid
flowchart TD
    GitHub["GitHub source and releases"] --> Coolify["Coolify builds and deploys from GitHub"]
    DNS["Namecheap domain and DNS"] --> Domain["bridge.faloyesamuel.com"]
    Domain --> Proxy
    subgraph OCI["Oracle Cloud Infrastructure virtual machine"]
        Proxy["Traefik HTTPS reverse proxy"] --> Web["Public FastAPI web service on port 8000"]
        subgraph Compose["Docker Compose services"]
            Web
            Worker["Private Python background worker"]
            State[("Docker named volume mounted at /data")]
            Web --> State
            Worker --> State
        end
    end
    Coolify --> Compose
    Worker --> Drive["Google Drive"]
    Worker --> Gmail["Gmail read-only OAuth"]
    Worker --> Bridge["Wekoya Bridge"]
```

Coolify builds both images with `Dockerfile.portal` and runs one web service and one private worker. Traefik sends HTTPS traffic to the web service. Both services mount the same persistent Docker volume at `/data`. It contains the portal databases, the usage ledger at `/data/portal/usage.sqlite`, the shared Drive state, and worker status.

The worker starts after the web health check passes. Its own health check reads the persisted heartbeat. Both containers use `restart: unless-stopped`. The web service receives the session secret and account passwords at runtime. The worker receives the Bridge key and mounts separate administrator Drive and Gmail token files read-only. The reviewer Drive token mount is shared where needed for authorized PDF access. See [deployment configuration and hosted verification](STAGE_9A_RELEASE_PREPARATION.md).

## Invoice ingestion and processing architecture

```mermaid
flowchart TD
    DriveUpload["Google Drive direct file upload"] --> Inbox["Google Drive incoming folder"]
    Inbox --> Discovery["Worker discovers and verifies the original"]
    Gmail["Gmail PDF attachment intake"] --> Screen["Worker screens PDF attachments"]
    Portal["Authenticated dashboard file upload"] --> Stage["Portal validates the PDF and stages it in SQLite"]
    Discovery --> Identity["Canonical job and source provenance in SQLite"]
    Screen --> Identity
    Stage --> Identity
    Identity --> Existing["SHA-256 match reuses the existing job"]
    Identity --> Queue["New document registers one queued job"]
    Queue --> Ready["Use the Drive reference or complete the configured handoff"]
    Queue -->|Portal queue without shared Drive| Claim["Atomic SQLite claim and fenced submission"]
    Ready --> Claim
    Claim --> Bridge["Wekoya Bridge extraction and classification"]
    Bridge --> Verify["Python schema and Decimal validation"]
    Verify --> Save["Persist extraction, decision and audit events"]
    Save --> Route["Route the original when Drive storage is configured"]
    Save --> Dashboard["Authorized dashboard and reporting"]
    Existing --> Dashboard
    Route --> Outcomes["Processed, Human Review, or Failed"]
```

- **Google Drive direct upload.** Finance staff place an original in `01_Incoming_Invoices`. The worker discovers it, verifies the bytes, and associates its Drive file ID and revision with the canonical job.
- **Gmail intake.** The read-only adapter screens PDF attachments locally, registers eligible bytes against the canonical job, and transfers the original to the administrator Drive inbox when needed. It reuses the reserved Drive reference, then the worker queues the Drive-backed job. Direct Drive intake requires no Gmail credentials.
- **Authenticated dashboard upload.** The portal accepts an authorized PDF, records its canonical job and stages the original in SQLite. With `ADMIN_SHARED_DRIVE_QUEUE=true`, the private worker later creates or reuses the Drive reference before processing in the shared administrator Drive queue. With that flag off, the administrator portal queue can process its SQLite-staged original directly. Reviewer uploads stay in their own workspace and use their separate Drive storage when configured.
- **Processing.** SHA-256 deduplicates unchanged bytes within the authorized workspace. A matching sighting links to the existing job and does not create a second inference submission. The private worker uses an atomic claim and a fenced submission for direct inference or an eligible native batch. Wekoya Bridge supplies the extraction and classification. Python validates the response, checks financial arithmetic with Decimal and records the backend decision. Drive routing follows persistence. The dashboard uses saved decisions and audit events. Payment authorization and execution remain outside scope.
See the [project specification](PROJECT_SPEC.md) for design requirements and the [release verification checklist](RELEASE_ACCEPTANCE.md) for observed results and deployment acceptance. Practice cases remain separate from held-out evaluation evidence.

## Gmail intake and provenance

Gmail uses a separate read-only OAuth grant, a bounded Inbox query and durable checkpoints. It screens attachments independently and retains separate Gmail and Drive sightings when the original is handed off. Message bodies and unrelated inbox contents stay out of Bridge requests.

The adapter persists the reserved Drive reference before transfer and reconciles uncertain responses against that reference. The shared engine retains the original channel when another sighting references the same canonical job. Possible business duplicates with different bytes go to review under the configured policy. Routing can resume from a saved result without another inference submission.

## Fixture asset licensing

The checked-in practice documents were generated for this project. The generator draws text and vector elements using PDF standard Helvetica font references and generates raster effects from those pages. It bundles no font files, external logos, stock photography or third-party sample invoices. Python dependencies are installed separately through the package manifest and keep their own licenses.

### Single-invoice receipt replay

Stage 5C reuses the observed Bridge receipt. In one SQLite transaction it imports the extraction and review decision for the hash-matched job. The Drive journal lock serializes routing on the pilot host. A Drive metadata read reconciles a failed move response before any later attempt. See [Stage 5C verification](STAGE_5C_VERIFICATION.md).

### Manual demonstration mode

A separate loopback FastAPI process reads the existing SQLite history and prepares a single-use, two-minute plan for one allowlisted PDF. A journal lock spans revalidation and workflow transitions on the pilot host. Durable binding of the first sighting and a fenced submission intent separate claiming, inference, results and routing. An extracted job with a routing outcome resumes from Drive reconciliation. Expired or uncertain submissions require operator reconciliation. The public website starts its own app and exposes no operational endpoints. See [Stage 5E verification](STAGE_5E_VERIFICATION.md).

### Invoice exception decisions

Bridge supplies extracted fields and semantic observations. Python owns deterministic checks, routing and audit evidence. A Processed document passed the configured validation. Payment authorization and execution are outside the project scope. The [exception roadmap](INVOICE_EXCEPTION_ROADMAP.md) defines proposed reason codes, evidence dependencies and the migration gates for a later schema.

### Interactive product core

Drive discovery, Gmail intake and authenticated dashboard uploads use the shared processing engine with source-specific identities. Direct and native batch processing use fenced claims within the authorized workspace. SQLite records one job per content hash per workspace database, retains source sightings, and commits normalized invoice identity and the versioned decision before Drive routing. [Stages 6A–6H](INTERACTIVE_PRODUCT_PLAN.md)

### Reviewer workspace

The separate portal uses opaque sessions and maps the authenticated account to one isolated SQLite workspace for portal bytes, jobs and provenance. The administrator and reviewer roles share intake code. Only administrators can open settings. Reviewer upload never targets the private Drive root. The web process queues documents and stays disconnected from inference until the reviewer release gates are satisfied. [Portal release controls](REVIEWER_PORTAL_RELEASE.md)

### Portal billing admission

One global reviewer ledger serializes account-level quotas, concurrent requests and shared direct and batch document admission. A fenced processing result stores its billing-attempt reference before ledger settlement. Unresolved submissions retain their active slots. Administrator expenditure views aggregate persisted responses by date, role, mode, model and intake channel. Expenditure is observational. [Runtime and billing](PORTAL_RUNTIME_AND_BILLING.md)

See [release integration verification](RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.

### Execution observability

Workspace-local SQLite events connect ingestion observations, fenced attempts and outcomes. The portal streams authorized events after the last cursor and can replay them after restart. Use only allowlisted event metadata and measured timings. [Execution inspector](EXECUTION_INSPECTOR.md)

### Dual execution triggers

Web requests enqueue durable administrator operations on the shared volume. The single private worker lock governs manual and scheduled dispatch. Reviewer uploads enter the direct queue without administrator command access. Fenced job and native batch state remain authoritative for deduplication and recovery. [Execution triggers](EXECUTION_TRIGGERS.md)

### Gmail filtering and centralized intake

Gmail filters and checks each attachment locally. Eligible administrator uploads and email attachments share a canonical job and reserved Drive handoff. Immutable source provenance remains available after Drive discovery and routing. See [Gmail intake verification](GMAIL_INTAKE_VERIFICATION.md).

### Reviewer Drive originals

The optional reviewer backend uses a dedicated owner-only Drive container with one private child per workspace. Authenticated portal uploads are staged in SQLite until verified transfer. The private worker uses the shared fenced engine and confines routing to that child's folder set. The web portal serves originals through the existing authorization boundary. [Storage and retention](REVIEWER_DRIVE_STORAGE.md)

### Browser-independent operation

The private worker runs on OCI independently of the workstation and browser. The demonstration profile scans Google Drive and Gmail every five minutes and polls the processing queue every five seconds. The portal reads durable queue and outcome state. Administrator Drive and Gmail discovery share fenced jobs with manual operations. Direct upload polling and recovery continue independently of automatic discovery. [Scheduler acceptance](SCHEDULER_ACCEPTANCE.md)

## Discovery and processing cadence

Gmail and Drive scan independently within one private worker. Gmail activates the canonical Drive job during the same task that transfers the attachment. Drive discovery binds all eligible originals to persistent jobs. Both paths reuse SHA-256 sightings. The direct queue drains on its own polling interval even when scheduled discovery is disabled. Portal jobs retain their selected processing mode, while first admission for Drive and Gmail uses `ADMIN_DRIVE_PROCESSING_MODE`. Batch submission claims only batch jobs. Result reconciliation persists the extraction and usage before moving the original into its configured Drive destination. Missing results and uncertain submissions require reconciliation before replay.

Production Gmail discovery defaults to `in:inbox has:attachment filename:pdf -in:spam -in:trash` for the business mailbox. Labels and sender allowlists are optional. The adapter screens PDF attachments locally before Drive handoff and records uncertain PDFs for intake review. Discovery defaults to a seven-day window and up to 50 messages and 50 attachments per pass. An interrupted scan retains its date bounds and cursor. A subsequent scan can extend the lower bound to cover time since the last completed scan. Messages must satisfy the current Inbox policy.

Transport failures allow sibling attachments to proceed and retain a retry checkpoint. An explicit encrypted PDF or multiple distinct printed invoice references is recorded for intake review before transfer. The reference check is heuristic, with bounded PDF text extraction. It cannot reliably detect separate invoices without distinctive printed references or with image-only text. An attached .eml is screened only if Gmail exposes nested MIME parts.

The existing portal presentation translates internal states into business language. Reviewer activity defaults to a business overview derived from persisted events, with a technical view available. Administrator controls remain server-authorized.

Bridge extraction and deterministic validation produce persisted evidence. The portal translates that evidence into an invoice summary, findings and next actions using deterministic templates. The interpretation adds no provider call and leaves the existing extraction and routing contracts intact.

The Drive worker verifies original bytes against the canonical SHA-256 before recording one protected administrative copy in SQLite. The web process serves that copy only to authenticated administrators in the shared workspace and does not receive the administrator Drive token. CSV uses the same dashboard records and emits one row per canonical administrator job. Previously stored Drive originals without verified cached bytes need an authorized worker-side verification before the portal can serve them.


Invoice interpretation is a read-time projection of the authorized persisted outcome. It uses no inference, and reports Decimal comparisons separately from the provider's observations and the saved routing decision.


The Compose deployment separates the public web service from the private worker. Both use the same persistent /data volume in the integrated Compose app. Scheduled work defaults to disabled.

## Read-only portal analytics

Stage 8C adds scoped SQLite reporting alongside the portal, with SQL grouping by canonical job and exact decimal sums by currency. Execution discovery and paginated history use existing persisted events, while SSE and replay still use the established trace endpoints. Scheduled scan history is limited to persisted observations and the most recent runtime snapshot. See the [Stage 8C API and authorization contract](STAGE_8C_ANALYTICS_API.md).

## Durable intake observations

Stage 8D writes scoped scan summaries and redacted Gmail attachment observations to the existing operator SQLite database. The single-worker lock guards recovery of interrupted activity, and retention applies only to these new observations. The observer follows existing decisions and never invokes a connector or changes processing. See the [scan recording design](STAGE_8D_SCAN_DESIGN.md).

On a fresh volume, administrator Drive and Gmail discovery can initialize the Drive journal by validating and binding existing workflow folders. The worker checks the dedicated root, requires one match per folder, and saves the complete binding atomically. Missing or ambiguous folders fail discovery. The separate folder setup command handles folder creation.

## Continuous administrator admission and expenditure

In authorized mode, the Drive worker accepts PDFs in the verified administrator workflow, including Gmail and authenticated portal originals handed off to Drive. It checks length, format, readability, encryption and page limits. Gmail keeps local relevance filtering and uncertain attachments in intake review. Demo mode retains the Drive hash allowlist. Both policies retain workspace-scoped canonical jobs and verify exact bytes before inference and routing.

Direct and native batch admission reserve expected expenditure, one daily submission slot and one active slot per administrator job using a shared SQLite write transaction. The worker records a fenced submission intent before contacting Wekoya. Uncertain attempts retain their reservation and block the corresponding job from resubmission. An unpriced completion releases the active slot and holds its reservation toward the period budget. An actual matching receipt replaces that hold. The dashboard reports actual charges separately.

The administrator batch path binds the canonical Drive file and saves its original before creating a durable batch intent. Polling correlates the saved remote batch and item IDs. Routing can resume from the saved result after a Drive failure or restart. A connect-only transport retry is bounded to one retry. Read timeouts, ambiguous HTTP responses and lost replies are reconciled without another submission.

## On-demand queue processing and secret scoping

Process Now stores a workspace-scoped operation for the existing scheduler. The administrator action invokes the same shared Drive drain as the automatic poll. The reviewer action selects only that reviewer's direct jobs and uses the same reviewer storage, atomic claims, quotas and ledger reservations. Neither request performs inference in the web process. Pending requests are reused and active jobs can open their existing execution trace. Scheduled batch jobs keep their batch mode.

Coolify can add the resource environment file to every service. On the hosted resource, explicit environment overrides did not remove the shared values. The Coolify profile leaves the Wekoya key empty and the worker reads its value from the existing worker-only read-only credential mount. The worker fails closed if a configured key file is missing or unreadable. The local environment fallback remains available outside hosted Compose. Google OAuth token mounts remain service-scoped. Reviewer storage OAuth is intentionally available in both services for staging and protected downloads.

The deployed portal starts with a web-only authentication file. Startup validates both passwords and the session secret, then uses the account repository's normal rotation path, which updates hashes without changing workspace bindings and invalidates existing sessions. The worker mounts only its own key and Google administrator credentials plus the intentionally shared reviewer OAuth credentials.

## Canonical inventory and same-source scan rechecks

Overview, invoice inventory and CSV share the workspace-scoped canonical projection. Source attribution uses the first registered sighting. Search, status and source filters run before pagination on canonical rows. Original protected document references and retention checks remain in their respective authorization paths. Administrators see platform expenditure, while reviewer invoice and usage visibility stays workspace-scoped.

A new duplicate encounter matches an existing job by SHA-256. A routine scan recheck records another observation of a known source revision. Historical rechecks can be identified by the scan-specific execution ID and the unchanged original document ID. Both remain in execution history. Overview counts and Duplicate Activity filters show them separately. Portal upload history includes the original upload and later duplicates, including portal submissions whose job originated elsewhere.
## Wekoya account and batch evidence

The private worker can read account-level wallet and usage summaries using the mounted Bridge key. The web service reads the sanitized latest snapshot for administrators through the shared volume. The inference ledger remains authoritative for application expenditure. Batch status settlement records a verified one-item charge in a single ledger transaction alongside the audit evidence. [Runtime and production reconciliation](NATIVE_BATCH_ACCOUNTING_RELEASE.md)

## Global expenditure safeguards and cross-role concurrency

All direct and native batch inference across administrator and reviewer workspaces serialize through one authoritative SQLite ledger (`usage.sqlite`) using atomic `BEGIN IMMEDIATE` transactions (`timeout=30`, `PRAGMA busy_timeout=30000`, WAL mode). Each admission atomically enforces daily submission/upload quotas, per-role and global per-item concurrency (`GLOBAL_MAX_CONCURRENT_JOBS=1`), and workspace plus global daily/monthly WAT expenditure limits (`₦100`/`₦1,000` global, `₦50`/`₦500` administrator, `₦35`/`₦350` reviewer, `₦7` per-item initial reservation). Outstanding reservations and unresolved (`uncertain`/`unpriced`) commitments count across WAT day and month rollovers while settled charges retain their original submission WAT day (`settled_at` records settlement time). Reservations are released only when deterministic local evidence proves no HTTP request was dispatched (pre-dispatch `unsupported_or_empty_document` or pre-intent crashes); all post-dispatch HTTP `400, 401, 402, 403, 422, 429, 5xx` errors lacking explicit confirmed `cost_ngn` and all transport timeouts fail closed to `uncertain` (retaining both financial holds and execution slots until reconciled). Under `GLOBAL_MAX_CONCURRENT_JOBS=1`, an unresolved `uncertain` inference deliberately occupies the single global execution slot across both roles until safely reconciled — prioritizing financial safety over throughput while keeping discovery, duplicates, PDF access, and routing of already-extracted jobs available. Blocked jobs stay `queued` in `job_deferrals` without failing or causing worker/Drive churn, and resume automatically when capacity or allowance returns. Reviewer APIs remain strictly workspace-scoped and sanitize global blockers to `PLATFORM_CAPACITY`. These are application-level admission limits, not provider-side hard spending caps, and additive SQLite schema compatibility is distinct from behavioral and financial rollback safety. [Global expenditure safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md) · [Capability matrix](CAPABILITY_MATRIX.md)

## Reusable enterprise pattern and proposed future Bridge native capabilities

The core pipeline — decoupled multi-channel intake (Drive, multi-attachment Gmail fan-out keyed by `(mailbox, message_id, attachment_id)` + SHA-256, and authenticated uploads), workspace-scoped deduplication, atomic SQLite budget/concurrency admission, deterministic `Decimal` validation, human-review escalation, and real-time execution observability — is structured as a reusable reference architecture for enterprise document processing on Bridge. With domain-specific schemas, validation rules, and evaluations, the same pattern could support purchase order extraction, expense reconciliation, insurance claims intake, or compliance document review (none of these adjacent products are implemented here).

The current production and release-candidate architecture invokes Bridge's Chat Completions API and native asynchronous Batch API directly with explicit `gemini-3.5-flash-lite` model selection. **Proposed future integrations** — verified against Bridge's published documentation (`bridge.wekoya.tech/docs/workloads`, `bridge.wekoya.tech/mcp`) where accessible, and intentionally deferred as future work rather than release blockers — include:

- **Native Workloads / AI Tasks & Output Contracts (`/v1/workloads`):** Formalize the 16-field schema and critical fields natively alongside NDJSON evaluation cases (`/v1/workloads/{id}/cases`) and versioned baseline configurations (`/v1/workloads/{id}/configs`).
- **Evaluation & Adaptation Runs (`/v1/workloads/{id}/runs/estimate`, `/runs`):** Run provider-estimated baseline evaluations and `adapt` runs against lower-cost candidate models (`switch`, `switch_with_fallback`, `keep_current`, `need_more_cases`) before promoting model changes.
- **Live Names (`cfg:<name>` via `/v1/workloads/{id}/deployments`) & Model Fallback:** Decouple application code from hardcoded model identifiers and evaluate contract-triggered fallback models. Key open questions requiring verification before adoption include whether primary + fallback attempts are both billed, how fallback costs appear in receipts, how reservations should size for multi-attempt fallback, whether Live Names work with native batch PDF inference (`/v1/batches`), and whether workload case imports preserve original PDF bytes.
- **Bridge MCP Developer Workflows (`https://wekoya-api.wekoya.tech/mcp`):** Optional developer-facing tooling for model comparison, cost estimation, and confirmation-gated configuration management.
