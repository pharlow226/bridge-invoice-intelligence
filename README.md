# Bridge Invoice Intelligence

Finance teams spend considerable time opening supplier emails, downloading multi-attachment PDFs, re-keying invoice figures, checking arithmetic and VAT calculations by hand, and chasing duplicate submissions. **Bridge Invoice Intelligence** is a reusable enterprise document-processing reference implementation built on **Bridge by Wekoya**. It automates supplier invoice intake across Google Drive, Gmail attachments, and authenticated portal uploads, uses Bridge by Wekoya as the sole AI inference provider for structured extraction, applies deterministic Python `Decimal` validation before routing documents to `Processed`, `Human Review`, or `Failed`, and maintains traceable SQLite state, expenditure accounting, and audit history. The same architectural pattern could be adapted to adjacent back-office workflows (such as purchase orders, expense reconciliation, or insurance claims) with workflow-specific schemas, validation rules, and evaluations; those additional workflows are not implemented in this repository.

**Project website** [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com).

## Invoice ingestion and processing

- **Google Drive direct upload.** Finance staff place originals in the incoming Drive folder. The worker discovers and verifies each eligible original.
- **Gmail PDF attachment intake.** The read-only Gmail adapter screens attachments, maintains its own discovery checkpoint, and hands eligible originals to the administrator Drive inbox.
- **Authenticated portal uploads.** The dashboard accepts authorized PDFs and stages them in SQLite. In the shared administrator Drive configuration, the worker creates or reuses a Drive reference before processing. Reviewer uploads stay in their own workspace.

All three administrator intake channels share one processing pipeline. SHA-256 links identical bytes to a canonical job in the authorized workspace while preserving each intake sighting. The private worker uses atomic SQLite claims and lease fencing. It sends eligible jobs to Bridge for direct inference or native batch processing, then Python checks the extraction schema and reconciles printed amounts with Decimal arithmetic. The system saves the decision before routing the original to Processed, Human Review, or Failed. A routing retry can reuse the saved extraction. Uncertain provider submissions require reconciliation before retry. [Architecture](docs/ARCHITECTURE.md) · [Processing contract](docs/IDEMPOTENCY_AND_CONCURRENCY_CONTRACT.md)

## Administrator and reviewer workspaces

- **Administrator.** View outcomes and invoice values by currency, compare intake channels, review duplicate activity, inspect the queue and recorded executions, and access authorized originals and CSV reports. Drive and Gmail scan history shows recorded runs and attachment decisions.
- **Reviewer.** Upload PDFs, track daily upload and workspace expenditure allowances, review invoice findings, and see costs and token usage scoped strictly to the authenticated workspace. Protected originals and results follow the configured retention policy.
- **Invoice reports.** The portal presents saved line items, totals, tax checks, discrepancies, deferral status, and next actions. The report uses persisted extraction and validation evidence without a new inference request. Payment authorization and execution are outside scope.
- **Execution monitoring.** Under the Hood shows queued, deferred, and active jobs and replays authorized events. Its technical view exposes recorded timing, model, request and usage details where available.
- **Cost, usage, and expenditure protection.** The administrator Overview and Bridge Expenditure page use one authoritative SQLite ledger to enforce atomic global and per-role daily/monthly expenditure safeguards (`₦100`/`₦1,000` global, `₦50`/`₦500` administrator, `₦35`/`₦350` reviewer, `₦7` per-item reservation, `1` global concurrent inference item) across direct and native batch processing. Application admission limits govern requests submitted by this application and are not provider-side hard caps. Reviewers see only their own workspace expenditure allowance and receive generic platform-capacity deferral notices when global safeguards are active. An optional worker-only account monitor supplies an administrator snapshot separate from application reporting. [Global expenditure safeguards](docs/GLOBAL_EXPENDITURE_SAFEGUARDS.md) · [Analytics API](docs/STAGE_8C_ANALYTICS_API.md) · [Provider billing investigation](docs/PROVIDER_BILLING_RECONCILIATION.md) · [Release procedure](docs/NATIVE_BATCH_ACCOUNTING_RELEASE.md)
- **Intake provenance.** Invoice details and analytics distinguish original intake, duplicate submissions, verified internal transfers and scan rechecks. Upload results show each accepted, duplicate or rejected file. [Provenance and release evidence](docs/INTAKE_PROVENANCE_VERIFICATION.md)

## Run locally

From a Python 3.11+ environment:

```powershell
python -m pip install -e ".[portal,drive,evaluation,test]"
python -m pytest -q
python -m uvicorn app.main:app
```

The public FastAPI app serves the website and `GET /health`. For the authenticated portal and worker, configure your ignored environment file and use the portal and worker entry points described in the [runtime and billing guide](docs/PORTAL_RUNTIME_AND_BILLING.md).

## Deployment

`compose.yaml` defines the public FastAPI web service, the private worker, and their shared persistent volume at `/data`. Both services use `Dockerfile.portal` and a shared Docker named volume for SQLite databases and application state. GitHub manages the source and releases. Coolify builds and orchestrates the Compose services on an Oracle Cloud Infrastructure (OCI) virtual machine. Namecheap manages the domain and DNS, and Traefik routes HTTPS to the web service at [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com). Runtime secrets stay out of Git and the image build context. Administrator Google credentials are mounted on the worker. Hosted Compose loads the Wekoya key from a worker-only credential mount. See the release runbook for the hosted environment scoping check. The web service serves authorized documents through the portal. The hosted demonstration profile runs the worker continuously on OCI. It scans Drive and Gmail every five minutes, accepts manual dashboard scans, and checks the processing queue every five seconds. Authenticated administrator and reviewer uploads enter durable workspace queues. Discovery and dashboard updates run independently of the browser and workstation. Separate inference switches govern billable processing and automatic outcome routing. [Deployment runbook](docs/STAGE_9A_RELEASE_PREPARATION.md) · [Credential setup](docs/CREDENTIAL_SETUP_GUIDE.md)

## Evaluation and release evidence

The sample suppliers and invoices are fictional. The repository includes 13 practice cases. Seven held-out cases remain private. Bridge evaluation and optimisation follow a separate evaluation workflow. [Evaluation methodology](docs/BRIDGE_WORKLOAD_PREFLIGHT.md) · [Workload decision](docs/BRIDGE_WORKLOAD_DECISION.md)

Test counts, controlled live measurements, technical limitations and deployment acceptance are recorded in the [capability matrix](docs/CAPABILITY_MATRIX.md), [implementation tracker](docs/IMPLEMENTATION_TRACKER.md), [global expenditure safeguards](docs/GLOBAL_EXPENDITURE_SAFEGUARDS.md), [release acceptance checklist](docs/RELEASE_ACCEPTANCE.md) and [release preparation report](docs/STAGE_9A_RELEASE_PREPARATION.md).

## Future improvements

The application is in **feature freeze** following zero-charge hosted acceptance of commit `71a80ce` at [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com). The next formal engineering milestone is **Bridge Native Evaluation, Model Optimisation and Lifecycle Management** — documented as planned future work in [docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md](docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md). None of the planned capabilities below are operational in the deployed application.

| Capability | Status |
| --- | --- |
| Google Drive, Gmail and manual ingestion | Production-verified (`71a80ce`) |
| Direct PDF inference | Production-verified (`71a80ce`) |
| Native batch inference & reconciliation | Production-verified for administrator (`71a80ce`) |
| Deterministic financial validation & routing | Production-verified (`71a80ce`) |
| Global expenditure protection & cross-role concurrency | Production-verified (`71a80ce`) |
| Formal held-out accuracy benchmark | Planned |
| Bridge AI Tasks / Workloads, output contracts & evaluation datasets | Planned |
| Native model optimisation (`adapt` runs) | Planned |
| Live Names (`cfg:<name>`) & configuration management | Planned |
| Automatic model fallback | Planned |
| Live Name native batch PDF compatibility | Planned |
| Financial safety integration for optimised/fallback configs | Planned |
| Bridge MCP developer enablement | Planned |
| Reusable customer deployment templates | Planned |

Planned roadmap phases ([docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md](docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md)):

1. **Formal baseline benchmarking:** Field-level, critical-field, complete-invoice, hallucination, schema, validation/routing, latency, token, and NGN cost benchmarking across the frozen 13 practice and 7 private held-out split (direct vs native batch; `95%` accuracy remains an unachieved target until measured).
2. **Bridge native AI Tasks / Workloads:** Verified registration of the 16-field output contract, NDJSON evaluation datasets (resolving pilot mismatch and PDF byte integrity), versioned baseline configurations, and `/runs/estimate` pre-spend checks.
3. **Native model optimisation:** Controlled `adapt` runs evaluating lower-cost models and prompt configurations against explicit critical-field quality thresholds (never selecting on price alone).
4. **Live Names & configuration management:** Investigating versioned `cfg:<name>` deployments, zero-code model switching, output-contract validation, eligible automatic model fallback, rollback, and native batch PDF compatibility.
5. **Financial safety integration:** Extending existing SQLite expenditure safeguards to optimised configurations, multiple provider attempts, fallback billing, reservation sizing, and direct/batch reconciliation.
6. **Developer enablement:** Exploring Bridge MCP (`https://wekoya-api.wekoya.tech/mcp`) workflows and packaging reusable customer deployment templates.

Licensed under the [MIT License](LICENSE). This independent project has no affiliation with or endorsement from Bridge by Wekoya.

Developed by [Samuel Faloye](https://faloyesamuel.com). Contact [samuel@faloyesamuel.com](mailto:samuel@faloyesamuel.com).

On a fresh state volume, the worker binds the existing administrator Drive workflow folders before Drive or Gmail discovery. It requires one verified match per folder. [Deployment notes](docs/STAGE_9A_RELEASE_PREPARATION.md#fresh-administrator-drive-journal)

### Continuous processing and expenditure safeguards

The worker supports an authorized-source policy for administrator PDFs alongside the controlled Drive hash allowlist. It validates the original PDF and uses SHA-256 for deduplication and byte verification. Direct and native batch work across administrator and reviewer workspaces share one atomic SQLite ledger enforcing global and per-role daily/monthly expenditure limits, daily submission/upload quotas, and per-item concurrency limits. When safeguards defer inference, discovery, uploads, duplicate detection, PDF access, and routing of already-extracted jobs remain available while deferred items automatically resume when allowance or capacity returns. Cost reporting separates provider-reported charges from unpriced items. Continuous billing and global expenditure safeguards have passed zero-charge hosted acceptance on `71a80ce` (`234` passing automated tests locally; `₦8.70` preserved hosted spend, `₦0.00` acceptance charges), and the application is now in **feature freeze**. See [capability matrix](docs/CAPABILITY_MATRIX.md), [global expenditure safeguards](docs/GLOBAL_EXPENDITURE_SAFEGUARDS.md) and the [release runbook](docs/STAGE_9A_RELEASE_PREPARATION.md#continuous-administrator-processing).

Administrator and reviewer workspaces have a Process Now control backed by the same private worker as the five-second queue poll. Administrator requests include the shared Drive queue. Reviewer requests are scoped to the signed-in workspace and use the existing quota, expenditure safeguard, and Drive staging checks.

Hosted web loads account bootstrap passwords and the session signing secret from its private read-only credential mount. The worker loads the Wekoya key from a separate mount. The shared Coolify profile leaves all four credential fields empty.

Invoice lists and CSV exports show one canonical job per workspace. The original intake channel controls inventory totals. Upload history preserves repeat submissions, and Duplicate Activity separates new duplicate sightings from routine scans of known source revisions.
