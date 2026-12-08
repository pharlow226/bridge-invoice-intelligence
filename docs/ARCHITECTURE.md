# Architecture

FastAPI exposes `GET /health` for a process check. A Python function exercises the document handoff with injected Drive and Bridge interfaces. Local tests verify that the original bytes reach the extractor and that a failed download skips inference. Stage 3 adds concrete adapters tested with mocks and a standalone Bridge smoke command. The health route performs no external calls.

## Planned invoice processing

```mermaid
flowchart TD
    Email[Supplier email] --> Gmail[Optional Gmail attachment intake]
    Gmail --> Drive[Drive: 01_Incoming_Invoices]
    Manual[Finance staff direct upload] --> Drive
    Drive --> Python[Python discovery and SQLite atomic claims]
    Python --> Bridge[Bridge document inference]
    Bridge --> Verify[Python schema and Decimal checks]
    Verify --> Route[Drive: Processed, Human Review, or Failed]
    Route --> Audit[SQLite audit and operational reporting]
```

- **Bridge owns inference and model comparison.** Document understanding, expense classification, native evaluation, and optimisation belong to Bridge. Direct PDF chat and PDF support inside native evaluation have separate test gates.
- **Python owns financial checks.** The planned validator will preserve printed strings alongside normalized values, check arithmetic with Decimal, and send discrepancies and uncertain duplicates to human review.
- **SQLite owns durable processing state.** A single-instance deployment can use atomic claims and a persisted audit trail without a separate database. Recovery must reconcile ambiguous submissions and interrupted Drive moves.
- **Original documents stay in Drive.** The planned workflow routes originals after a durable state transition. It has no payment execution path.
- **Email is a separate intake module.** It uploads qualifying attachments to the same Drive inbox and has no inference or routing path of its own. Direct uploads work without Gmail credentials. Mailbox outages affect email intake only.
- **Evaluation preserves independence.** Practice cases are available for tuning. Held-out inputs and ground truth stay private until a final benchmark is recorded.

The [project specification](PROJECT_SPEC.md) describes the planned workflow. The [contract report](BRIDGE_CONTRACT_VERIFICATION.md) and [implementation tracker](IMPLEMENTATION_TRACKER.md) record what has been verified.

## Planned email intake

Use a dedicated finance mailbox, separate OAuth authorization, and read-only access unless mailbox mutation is separately approved. Poll at a configurable cadence with per-mailbox checkpoints and bounded backoff. Handle each attachment independently, including multiple PDFs or supported images in a single message. Validate type, file signature and size before accepting untrusted uploads. Keep only the sender and message metadata needed for intake and audit. Email bodies and unrelated mailbox contents stay out of Bridge requests. Leave original messages intact.

Key email sightings by account, message ID, and attachment ID. Persist the attachment hash and upload intent before creating the Drive file, use a reserved Drive ID, and reconcile uncertain responses against that ID rather than uploading another copy. Advance checkpoints only after outcomes are durable. Gmail read state and labels are insufficient for deduplication.

Store email and direct Drive sightings separately from the canonical job. Key direct observations by Drive file ID and revision. An email upload also gets a Drive observation, which links back to its email provenance. Compute SHA-256 on the original bytes from either channel so byte-identical uploads share one canonical job. Flag different-byte invoices with matching normalized supplier and invoice number for review, retaining correction and revision evidence. All downstream callers use the same SQLite claims, fences, retry rules and routing. A failed move retries routing without issuing another Bridge request.

## Fixture asset licensing

The checked-in practice documents were generated for this project. The generator draws text and vector elements using PDF standard Helvetica font references and generates raster effects from those pages. It bundles no font files, external logos, stock photography or third-party sample invoices. Python dependencies are installed separately through the package manifest and keep their own licenses.

### Single-invoice receipt replay

Stage 5C reuses the observed Bridge receipt. In one SQLite transaction it imports the extraction and review decision for the hash-matched job. The Drive journal lock serializes routing on the pilot host. A Drive metadata read reconciles a failed move response before any later attempt. See [Stage 5C verification](STAGE_5C_VERIFICATION.md).

### Manual demonstration mode

A separate loopback FastAPI process reads the existing SQLite history and prepares a single-use, two-minute plan for one allowlisted PDF. A journal lock spans revalidation and workflow transitions on the pilot host. Durable binding of the first sighting and a fenced submission intent separate claiming, inference, results and routing. An extracted job with a routing outcome resumes from Drive reconciliation. Expired or uncertain submissions require operator reconciliation. The public website starts its own app and exposes no operational endpoints. See [Stage 5E verification](STAGE_5E_VERIFICATION.md).

### Invoice exception decisions

Bridge supplies extracted fields and semantic observations. Python owns deterministic checks, routing and audit evidence. A Processed document passed the configured validation. Payment authorization and execution are outside the project scope. The [exception roadmap](INVOICE_EXCEPTION_ROADMAP.md) defines proposed reason codes, evidence dependencies and the migration gates for a later schema.

### Interactive product core

Drive discovery now calls the shared ProcessingEngine for PDF intake and direct inference after a fenced claim. Future Gmail and portal adapters will supply equivalent source identities within an authorized workspace. SQLite records one job per content hash per workspace database, retains source sightings, and commits normalized invoice identity and the versioned decision before Drive routing. [Stages 6A–6H](INTERACTIVE_PRODUCT_PLAN.md)

### Local reviewer workspace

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

The optional reviewer backend uses a dedicated owner-only Drive container with one private child per workspace. Web uploads are staged in SQLite until verified transfer. The private worker uses the shared fenced engine and confines routing to that child's folder set. The web portal serves originals through the existing authorization boundary. [Storage and retention](REVIEWER_DRIVE_STORAGE.md)

### Browser-independent operation

The private worker runs on its own cadence and the portal reads durable queue and outcome state. Administrator Drive and Gmail discovery share fenced jobs with manual operations. Direct upload polling and recovery continue independently of automatic discovery. [Scheduler acceptance](SCHEDULER_ACCEPTANCE.md)

## Discovery and processing cadence

Gmail and Drive scan independently within one private worker. Gmail activates the canonical Drive job during the same task that transfers the attachment. Drive discovery binds all eligible originals to persistent jobs. Both paths reuse SHA-256 sightings. The direct queue drains on its own polling interval even when scheduled discovery is disabled. Portal jobs retain their selected processing mode, while first admission for Drive and Gmail uses `ADMIN_DRIVE_PROCESSING_MODE`. Batch submission claims only batch jobs. Result reconciliation persists the extraction and usage before moving the original into its configured Drive destination. Missing results and uncertain submissions require reconciliation before replay.

Production Gmail discovery defaults to `in:inbox has:attachment filename:pdf -in:spam -in:trash` for the business mailbox. Labels and sender allowlists are optional. The adapter screens PDF attachments locally before Drive handoff and records uncertain PDFs for intake review. Discovery defaults to a seven-day window and up to 50 messages and 50 attachments per pass. An interrupted scan retains its date bounds and cursor. A subsequent scan can extend the lower bound to cover time since the last completed scan. Messages must satisfy the current Inbox policy.

Local multi-attachment tests cover distinct and identical bytes across filenames, two and five eligible documents, concurrent workers sharing the same journal, nested MIME parts, corrupt input, lost transfer responses, restart and per-pass limits. Transport failures allow sibling attachments to proceed and retain a retry checkpoint. An explicit encrypted PDF or multiple distinct printed invoice references is recorded for intake review before transfer. The reference check is heuristic, with bounded PDF text extraction. It cannot reliably detect separate invoices without distinctive printed references or with image-only text. An attached .eml is screened only if Gmail exposes nested MIME parts.

The existing portal presentation translates internal states into business language. Reviewer activity defaults to a business overview derived from persisted events, with a technical view available. Administrator controls remain server-authorized. These changes are a pre-release gate and remain pending.

Planned presentation flow: Bridge extraction and deterministic validation produce persisted evidence. The portal will translate that evidence into invoice summary, findings and next actions using deterministic templates. The interpretation adds no provider call and leaves the existing extraction and routing contracts intact.

The Drive worker verifies original bytes against the canonical SHA-256 before recording one protected administrative copy in SQLite. The web process serves that copy only to authenticated administrators in the shared workspace and does not receive the administrator Drive token. CSV uses the same dashboard records and emits one row per canonical administrator job. Previously stored Drive originals without verified cached bytes need an authorized worker-side verification before the portal can serve them. The controlled live canary backfilled only its own original. Hosted access, storage capacity and backup retention remain deployment checks.


Invoice interpretation is a read-time projection of the authorized persisted outcome. It uses no inference, and reports Decimal comparisons separately from the provider's observations and the saved routing decision.


Stage 8A keeps the public-hosted web service distinct from the private worker. Both use the same persistent /data volume in the integrated Compose app. Scheduled work defaults to disabled.

## Read-only portal analytics

Stage 8C adds scoped SQLite reporting alongside the portal, with SQL grouping by canonical job and exact decimal sums by currency. Execution discovery and paginated history use existing persisted events, while SSE and replay still use the established trace endpoints. Scheduled scan history is limited to persisted observations and the most recent runtime snapshot. See the [Stage 8C API and authorization contract](STAGE_8C_ANALYTICS_API.md).

## Durable intake observations

Stage 8D writes scoped scan summaries and redacted Gmail attachment observations to the existing operator SQLite database. The single-worker lock guards recovery of interrupted activity, and retention applies only to these new observations. The observer follows existing decisions and never invokes a connector or changes processing. See the [scan recording design](STAGE_8D_SCAN_DESIGN.md).
