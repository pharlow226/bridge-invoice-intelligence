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
- **Invoice reports & processing timestamps.** The portal presents saved line items, totals, tax checks, discrepancies, deferral status, persisted lifecycle timestamps (WAT `Africa/Lagos`), and next actions. Invoice tables support sortable `Processed at (WAT)` timestamps derived strictly from persisted execution/transition history (never substituting supplier invoice dates or current wall-clock time). Reports use persisted extraction and validation evidence without a new inference request. Payment authorization and execution are outside scope.
- **Execution monitoring.** Under the Hood shows queued, deferred, and active jobs and replays authorized events in WAT date/time format. Its technical view exposes recorded timing, model, request, and authoritative usage ledger details where available.
- **Cost, usage, and expenditure protection.** The administrator Overview, Bridge Expenditure page, invoice Details, Under the Hood summary, and CSV exports share one authoritative SQLite ledger (`usage.sqlite`) to enforce atomic global and per-role daily/monthly expenditure safeguards (`₦100`/`₦1,000` global, `₦50`/`₦500` administrator, `₦35`/`₦350` reviewer, `₦7` per-item reservation, `1` global concurrent inference item) across direct and native batch processing. Application admission limits govern requests submitted by this application and are not provider-side hard caps. Reviewers see only their own workspace expenditure allowance and receive generic platform-capacity deferral notices when global safeguards are active. An optional worker-only account monitor supplies an administrator snapshot separate from application reporting. [Global expenditure safeguards](docs/GLOBAL_EXPENDITURE_SAFEGUARDS.md) · [Analytics API](docs/STAGE_8C_ANALYTICS_API.md) · [Provider billing investigation](docs/PROVIDER_BILLING_RECONCILIATION.md) · [Release procedure](docs/NATIVE_BATCH_ACCOUNTING_RELEASE.md)
- **Intake provenance.** Invoice details and analytics distinguish original intake, duplicate submissions, verified internal transfers and scan rechecks. Upload results show each accepted, duplicate or rejected file. [Provenance and release evidence](docs/INTAKE_PROVENANCE_VERIFICATION.md)

## Financial intelligence and validation

Bridge Invoice Intelligence separates probabilistic document understanding from deterministic financial execution:

1. **Probabilistic AI extraction (Bridge by Wekoya):** Extracts printed invoice strings verbatim without silently editing or reconciling amounts. Historical v1 payloads use the frozen 16-field contract; the locally verified candidate adds backward-compatible v2 and v3 contracts while preserving historical extraction payloads untouched.
2. **Deterministic normalization (`app/financial_normalization.py`):** Converts printed monetary strings (plain numbers, thousands commas/spaces, matching currency prefixes/symbols, valid zero and signed discount values), explicit percentages (`"7.5%"`, `"7.5 %"`, `"0%"`), ISO-4217 currency codes, and unambiguous dates into canonical typed values while **preserving original printed strings verbatim**. Malformed, non-finite, conflicting-currency, and ambiguous numeric dates (such as `04/12/2026`) are rejected or preserved without guessing.
3. **Independent `Decimal` validation (`app/financial_validation.py`):** Evaluates line-item arithmetic, gross subtotal reconciliation, documented discount reconciliation (fixed/percentage, pre-tax/post-tax, line-level without double counting), net taxable amount, tax reconciliation, and grand-total reconciliation independently with explicit `passed`, `failed`, `uncheckable`, and `not_applicable` states. One missing or unparseable field never suppresses unrelated checks.
4. **Explicit policy & payment-restriction checks (`app/invoice_policy.py`):** Evaluates mandatory fields (`supplier_tax_id`, `due_date`, core invoice fields) and independently verified `NOT PAYABLE` / synthetic markings separately from arithmetic checks. Model classification claims remain observations until original PDF text or a canonical-hash-bound verified supplement confirms them; unresolved claims route to `04_Human_Review`. `allow_demo` also requires the server-designated `DEMO_EMAIL` reviewer context, including through persisted native batch intent. Arithmetic verification never establishes statutory tax applicability and never authorizes payment.
5. **Authoritative ledger expenditure & zero-inference historical revalidation:** Invoice Details, Under the Hood, and CSV exports resolve per-invoice costs from workspace- and role-scoped `usage.sqlite` rows (closing the reconciled `₦0.87` native batch visibility gap). An operator-only CLI (`app/historical_revalidation.py`, dry-run by default) emits a versioned plan artifact with a cryptographic `plan_digest` and requires explicit `--plan-file` + `--approve-plan-digest` binding on `--apply` (rejecting stale, tampered, or concurrently modified records before any write, committing atomically per workspace SQLite database with recoverable cross-workspace continuation, and making **`0` Bridge calls (`₦0.00`)** while preserving original `extraction_json`, receipts, `Processed at` timestamps, duplicate history, and 24-hour reviewer retention redactions).

**Stage 9B deployed and hosted-accepted (12 December 2026):** Release `98dcd83815e201dad1d7d9a2999f0e48f0199b7f` is on GitHub `main` and both deployed OCI image tags match it. It includes the verified application candidate `f4ace8318d0a18e9837e20d37e10e38b9d31c853` and corrective checkpoint `d63fe496659a55ecd8cfb56b7b7f86c5723ab3cd`. Local evidence: **308 tests passed**, **141 focused tests passed**, and **35 responsive views passed**; both OCI images built and the isolated web/worker runtime stayed healthy for **302.3 seconds** with ten advancing heartbeats and zero restarts. Hosted read-only acceptance found both services healthy with zero restarts/OOM, all ten scheduler tasks `ok`, a fresh worker heartbeat, and **6/6 SQLite integrity plus foreign-key checks clean**. The authenticated Administrator view returns seven invoices; the Reviewer view shows zero active records and two expired-document tombstones, with admin endpoints denied to the Reviewer. Both role layouts were verified at **390, 768 and 1440 px** with no horizontal overflow or unexpected browser errors. The expected 80 application setting names are present in both containers; `INVOICE_SYNTHETIC_POLICY=review`, four shared sensitive values blank, and credential mounts remain scoped and read-only. Historical ledger remains **9 settled attempts, 10,084 tokens and ₦13.39** (Administrator ₦10.19; Reviewer ₦3.20; Gmail ₦8.74; portal ₦4.65), with no open commitments or additional inference cost. Three naturally scheduled Drive scans skipped the unchanged terminal file before download. `PROMPT_V2` remains selected; no historical V3 correction or V3 activation occurred. The earlier removed isolated test container's exact exit cause remains unknown; its production-equivalent reproduction passed without application changes. See [Stage 9B hosted acceptance and progress](docs/STAGE_9B_PROGRESS.md).

| Reference Invoice (Synthetic) | Production Baseline (`f372530`, last supplied release) | Locally Verified Candidate (`294` tests + isolated 9-invoice V3 simulation) | Routing |
| --- | --- | --- | --- |
| **Norvessa** (`BII-20261210-E01-T01`) | `ARITHMETIC_UNCHECKABLE` on `"50,000.00"`; excluded from Gmail value | All 4 arithmetic checks **Pass**; `₦53,750.00` aggregated; missing TIN & `NOT PAYABLE` flagged separately | `04_Human_Review` |
| **Tavren** (`BII-20261210-E02-T01`) | `ARITHMETIC_UNCHECKABLE` masked genuine VAT error; excluded from value | Genuine **`+₦1,500.00`** VAT discrepancy unmasked (`tax_matches = failed`); `₦87,500.00` aggregated | `04_Human_Review` |
| **Meridale** (`BII-20261210-E03-T01`) | `ARITHMETIC_UNCHECKABLE`; dropped `₦`; duplicate observations | All 4 arithmetic checks **Pass**; `₦75,250.00` aggregated; observations deduplicated | `04_Human_Review` |
| **Zaveli** (`ZWS-26-81`) | V2 projection showed an extracted `+₦2,140.00` tax difference while the printed total reconciled | Local V3 evidence records the PDF's printed VAT `₦8,025.00` and component labelled levy `₦2,140.00`; together they match extracted tax `₦10,165.00`, so component, aggregate-tax and total checks pass. The explicit `NOT PAYABLE` marking still requires review. No legal tax treatment is inferred. | `04_Human_Review` |
| **Revalo** (`REH/26/500`, Native Batch) | False `−₦450` tax & `−₦6,000` total discrepancies; Details `Cost: Unavailable` | All 6 checks **Pass (`₦0.00` diff)** via SHA-256-verified PDF discount supplement (`₦6,000`); Details/Under the Hood/CSV show **`₦0.87`**; `NOT_PAYABLE_MARKING` high priority | `04_Human_Review` |

The multi-tax detail above is **local-only** evidence from the isolated V3 simulation; it has not been deployed or verified against a live Bridge V3 extraction. The historically recorded production V2 result and the V3 PDF-backed local result are separate evidence states. Tavren remains a separate genuine extracted-tax discrepancy: `₦7,500.00` extracted versus `₦6,000.00` calculated at the printed `7.5%` rate on `₦80,000.00`, a `+₦1,500.00` difference requiring review.

[Financial validation specification](docs/FINANCIAL_VALIDATION.md) · [Invoice processing examples](docs/INVOICE_PROCESSING_EXAMPLES.md) · [Historical revalidation runbook](docs/HISTORICAL_REVALIDATION_RUNBOOK.md)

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

**Current hosted release:** `98dcd83` is deployed at [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com). The preserved accounting baseline is nine settled attempts, 10,084 tokens, and ₦13.39 (Administrator ₦10.19; Reviewer ₦3.20; Gmail ₦8.74; portal ₦4.65). Production inventory remains seven Administrator invoices and two expired Reviewer tombstones; seven V2 revalidation records and the verified Revalo discount supplement remain preserved. No additional inference cost occurred during deployment or acceptance. Historical V3 correction and live V3 provider compatibility remain separately gated.

Beyond the current release, the next formal engineering milestone is **Bridge Native Evaluation, Model Optimisation and Lifecycle Management** — documented as planned future work in [docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md](docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md). None of the planned capabilities below are operational in the deployed application.

| Capability | Status |
| --- | --- |
| Google Drive, Gmail and manual ingestion | Production-verified (`bbbc3bc`) |
| Direct PDF inference | Production-verified (`bbbc3bc`) |
| Native batch inference & reconciliation | Production-verified for administrator (`bbbc3bc`) |
| Global expenditure protection & cross-role concurrency | Production-verified (`bbbc3bc`) |
| Shared financial normalization, independent `Decimal` checks, v2 discount reconciliation, direct & native batch `NOT_PAYABLE_MARKING` PDF protection, WAT processing timestamps, authoritative Details/CSV cost lookup, retention parity & reviewed-plan-bound historical revalidation | Production-verified (`bbbc3bc`: `7/7` eligible admin historical records revalidated + idempotent replay at `₦0.00`, Revalo `₦6,000` verified discount + `₦0.87`, Tavren `+₦1,500` VAT diff, Gmail Review `₦457,590.00`; live Bridge v2 extraction pending separately authorized test) |
| Source-Available Evaluation Licence v1.0, public `/license` page & Reviewer expired-document workspace hiding (24h empty state, active `Expires at (WAT)` & preserved historical expenditure counts) | Locally verified candidate (`256` pytest + Chromium 390/768/1440 px; pending deployment authorization) |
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

## Software licence

Copyright © 2026 Samuel Faloye. All rights reserved.

Bridge Invoice Intelligence is **source-available software** licensed under the [Bridge Invoice Intelligence — Source-Available Evaluation Licence v1.0](LICENSE) (also published at `/license` on [bridge.faloyesamuel.com/license](https://bridge.faloyesamuel.com/license)). Recruiter inspection, technical interviews, engineering portfolio evaluation, and limited personal non-commercial testing are permitted. Commercial deployment, internal business operational use, redistribution outside GitHub native forking, resale, white-labeling, marketplace distribution, commercial SaaS/managed hosting, and commercial AI training dataset incorporation require prior written permission from [samuel@faloyesamuel.com](mailto:samuel@faloyesamuel.com).

Historical repository revisions up to and including commit `bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733` (10 December 2026) were publicly distributed under the MIT License; previously granted MIT permissions for those historical revisions remain preserved verbatim in [LICENSES/LICENSE-MIT-HISTORICAL.txt](LICENSES/LICENSE-MIT-HISTORICAL.txt), and third-party open-source dependency notices are documented in [LICENSES/THIRD_PARTY_NOTICES.md](LICENSES/THIRD_PARTY_NOTICES.md). This independent project has no affiliation with or endorsement from Bridge by Wekoya.

Developed by [Samuel Faloye](https://faloyesamuel.com). Contact [samuel@faloyesamuel.com](mailto:samuel@faloyesamuel.com).

On a fresh state volume, the worker binds the existing administrator Drive workflow folders before Drive or Gmail discovery. It requires one verified match per folder. [Deployment notes](docs/STAGE_9A_RELEASE_PREPARATION.md#fresh-administrator-drive-journal)

### Continuous processing and expenditure safeguards

The worker supports an authorized-source policy for administrator PDFs alongside the controlled Drive hash allowlist. It validates the original PDF and uses SHA-256 for deduplication and byte verification. Direct and native batch work across administrator and reviewer workspaces share one atomic SQLite ledger enforcing global and per-role daily/monthly expenditure limits, daily submission/upload quotas, and per-item concurrency limits. When safeguards defer inference, discovery, uploads, duplicate detection, PDF access, and routing of already-extracted jobs remain available while deferred items automatically resume when allowance or capacity returns. Cost reporting separates provider-reported charges from unpriced items. Continuous billing, global expenditure safeguards, and the Financial Reliability & Invoice Reconciliation Release were production-verified on `bbbc3bc`; read-only checks confirm the current deployed descendant is `f372530` (`₦13.39` settled application expenditure across `9` canonical invoices, `7/7` eligible Administrator historical records revalidated + idempotent replay, Gmail Human Review `₦457,590.00` with `0` unavailable, Revalo `₦0.87`). See [capability matrix](docs/CAPABILITY_MATRIX.md), [financial validation specification](docs/FINANCIAL_VALIDATION.md), [global expenditure safeguards](docs/GLOBAL_EXPENDITURE_SAFEGUARDS.md) and the [release runbook](docs/STAGE_9A_RELEASE_PREPARATION.md#continuous-administrator-processing).

Administrator and reviewer workspaces have a Process Now control backed by the same private worker as the five-second queue poll. Administrator requests include the shared Drive queue. Reviewer requests are scoped to the signed-in workspace and use the existing quota, expenditure safeguard, and Drive staging checks.

Hosted web loads account bootstrap passwords and the session signing secret from its private read-only credential mount. The worker loads the Wekoya key from a separate mount. The shared Coolify profile leaves all four credential fields empty.

Invoice lists and CSV exports show one canonical job per workspace. The original intake channel controls inventory totals. Upload history preserves repeat submissions, and Duplicate Activity separates new duplicate sightings from routine scans of known source revisions.

## Historical V3 correction status

On 12 December 2026, the deployed zero-inference historical V3 dry-run was executed against a restricted, WAL-safe snapshot. Six database integrity checks passed; the snapshot remained unchanged; and all seven retained Administrator PDFs matched their canonical document hashes. The dry-run cost ₦0.00 in additional inference and proposed seven Administrator record changes while excluding two content-free expired Reviewer tombstones. No production correction was applied. The first plan was rejected because it lacked full release and exact persisted extraction-payload bindings; the historical plan mechanism is being corrected locally under schema version 2. A fresh production plan must be generated from a separately deployed and accepted corrected release. Live V3 provider compatibility and V3 activation remain unverified.
