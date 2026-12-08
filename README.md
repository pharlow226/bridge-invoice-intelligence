# Bridge Invoice Intelligence

Bridge Invoice Intelligence is an independent demonstration for processing supplier invoices in inconsistent formats. The design uses Bridge by Wekoya for document inference and classification, then Python for deterministic financial checks and human review routing.

**Project website** [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com).

## Architecture

Administrator invoices arrive through Google Drive, Gmail or the authenticated portal. Reviewers upload through the portal into isolated Drive workspaces. All three intake channels use the same Python and SQLite job engine, Bridge extraction, Decimal validation, routing and audit history. The optional Gmail module keeps its own authorization and discovery checkpoint. [Architecture](docs/ARCHITECTURE.md)

SHA-256 links identical bytes to one canonical job within an authorized workspace while preserving each sighting. Matching supplier and invoice identifiers across different bytes trigger business-duplicate review. Atomic claims and lease fencing protect state updates. Uncertain submissions require reconciliation, and a Drive routing retry can reuse the saved extraction. Exactly-once provider execution is unverified. [Processing contract](docs/IDEMPOTENCY_AND_CONCURRENCY_CONTRACT.md)

## Implementation status

| Capability | Evidence |
| --- | --- |
| Drive and Gmail intake | Controlled live OAuth, discovery, transfer and replay verified locally |
| Authenticated portal | Controlled live administrator and reviewer workflows, isolated reviewer Drive storage and retention |
| Direct Bridge inference | Three controlled live PDF requests covering processed and human review outcomes |
| Native Bridge batch | One live PDF item submitted, reconciled and routed with protected download and reporting |
| Native workload evaluation | Saved schema checked remotely and practice import prepared offline. Baseline and optimisation pending |
| Hosting | Public site available. Hosted worker, continuous scheduling and restart recovery await acceptance |

## Verified reliability

**150 tests passed locally.** Controlled live direct runs reported **NGN 4.86** in total. The native batch returned usage but did not report a charge. Its catalog-based estimate is **NGN 0.87**, with the actual ledger amount still unavailable. Across four live items Bridge reported **4,548 tokens**. [Direct inference evidence](docs/BRIDGE_LIVE_INFERENCE_REPORT.md) · [Native batch verification](docs/NATIVE_BATCH_VERIFICATION.md) · [Implementation tracker](docs/IMPLEMENTATION_TRACKER.md)

## Run locally

From a Python 3.11+ environment:

```powershell
python -m pip install -e ".[drive,evaluation,test]"
python -m pytest -q
python -m uvicorn app.main:app
```

`GET http://127.0.0.1:8000/health` returns `{"status":"ok"}`. The local tests require no credentials or external services.

The public Dockerfile serves the branding pages on port `8000`. Leave Coolify build and runtime environment variables empty for this release. Run the first approved Bridge inference locally. The future private worker has a separate runtime template for Bridge and Drive, a SQLite volume at `/data`, and a protected token mount. The current public process starts no scheduler or Gmail intake. [Coolify deployment guide](docs/COOLIFY_DEPLOYMENT_GUIDE.md) · [Credential setup](docs/CREDENTIAL_SETUP_GUIDE.md)

## Evaluation data

The invoices and suppliers are fictional. The public checkout includes 13 practice cases. Seven held-out cases are retained privately for final evaluation, including their source data and expected answers. To regenerate the available fixtures, run `python -m evaluation.generate`. Local integrity checks assess fixtures and software behavior.

The Stage 7A preflight verified all 20 fixture hashes, matched the saved Bridge AI Task schema to the Python contract, and prepared an offline import of 13 practice cases. The seven held-out cases remain private. A capped baseline configuration is saved. Pilot correction and confirmation of Bridge's baseline-only execution controls remain open. See [baseline readiness](docs/BRIDGE_BASELINE_READINESS.md). The 95% field-agreement target and classification accuracy remain unmeasured. See the [workload preflight and scoring methodology](docs/BRIDGE_WORKLOAD_PREFLIGHT.md).

The Stage 5A contract preserves printed strings, accepts null for missing printed values, and validates the 12-label category taxonomy in Python. The saved Bridge schema was reopened and matched the Python export. The `gemini-3.5-flash-lite` baseline is saved. Classification accuracy remains unmeasured because the fixture category answers are unannotated. [Stage 5A schema review](docs/STAGE_5A_SCHEMA_ALIGNMENT.md)

## Technical documentation

- [Project specification](docs/PROJECT_SPEC.md)
- [Bridge integration findings](docs/BRIDGE_INTEGRATION_FINDINGS.md) and [contract verification](docs/BRIDGE_CONTRACT_VERIFICATION.md)
- [Foundation report](docs/FOUNDATION_REPORT.md), [dataset generation](docs/DATASET_GENERATION_REPORT.md), and [dataset verification](docs/DATASET_VERIFICATION_REPORT.md)
- [Console checklist](docs/BRIDGE_CONSOLE_VERIFICATION_CHECKLIST.md) and [planned single-PDF smoke test](docs/SMOKE_TEST_PLAN.md)
- [Bridge adapter report](docs/BRIDGE_API_IMPLEMENTATION_REPORT.md), [Drive integration guide](docs/GOOGLE_DRIVE_INTEGRATION_GUIDE.md), and [credential setup](docs/CREDENTIAL_SETUP_GUIDE.md)
- [Drive OAuth preparation and verification status](docs/DRIVE_INTEGRATION_VERIFICATION_REPORT.md)
- [Public branding and Coolify preparation](docs/GOOGLE_OAUTH_BRANDING_REPORT.md)

Licensed under the [MIT License](LICENSE). This independent project has no affiliation with or endorsement from Bridge by Wekoya.

Developed by [Samuel Faloye](https://faloyesamuel.com). Contact [samuel@faloyesamuel.com](mailto:samuel@faloyesamuel.com).

Stage 5C adds a local, single-invoice receipt import and Human Review routing command. The test suite passed 69 tests. Mocked tests cover concurrent attempts and response loss before and after a Drive update. Live routing moved the hash-verified synthetic Arovia Cable Supply invoice to Human Review after committing its extraction and review decision. Replay confirmed the PDF hash, one stored extraction and zero additional move calls. The routing process sent no Bridge requests. [Stage 5C verification](docs/STAGE_5C_VERIFICATION.md)

## Local demonstration mode

The separate loopback dashboard connects Drive discovery, SQLite claims, bounded Bridge inference, Decimal validation and routing in one manual run. The same SQLite history shows earlier pilot evidence. Preview and approve a maximum of one new request per run. The unified worker passed mocked end-to-end and recovery tests; the single-invoice controlled pilot remains the live evidence. [Startup and demonstration scenarios](docs/STAGE_5E_VERIFICATION.md)

The [invoice exception roadmap](docs/INVOICE_EXCEPTION_ROADMAP.md) describes proposed reason codes, checks that depend on trusted records, and the path from the current invoice pilot to autonomous operations and later accounts payable intelligence. Processed means the configured checks passed. Payment decisions remain outside the project.

## Interactive product roadmap

Stage 6A shares the intake and direct inference engine with the manual Drive worker. It persists source IDs, a versioned backend exception decision, transition history and candidate business duplicates. The 16-field Bridge contract stays unchanged. The local regression suite passed 98 tests. Gmail and portal provenance are exercised with mocked inputs. Login, uploads, native batch, scheduler and reviewer deployment remain on the [interactive product plan](docs/INTERACTIVE_PRODUCT_PLAN.md).

### Local reviewer portal

The loopback portal supports provisioned accounts, workspace-scoped PDF uploads, a synthetic sample, persisted queue views, protected downloads and CSV export. It queues records without calling Bridge. See [startup, verification and reviewer limits](docs/REVIEWER_PORTAL_RELEASE.md).

The portal now supports runtime account provisioning and configurable limits. A shared SQLite admission ledger tracks reservations and application-level Bridge-reported expenditure. Verified-price estimates appear separately. Reviewer uploads enter an isolated queue. The private worker and native batch path are implemented for local integration tests. [Portal runtime and billing](docs/PORTAL_RUNTIME_AND_BILLING.md)

See [release integration verification](docs/RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.

The current local regression suite passed **115 tests**. Reviewer admission uses daily document and concurrency limits. Gmail, native batches, private scheduling and retention have local or mock evidence. The original Drive and Bridge pilot remains the live evidence.

The authenticated portal includes an **Under the Hood** inspector backed by persisted, workspace-scoped execution events. It shows observed intake and processing stages with live SSE, polling fallback and historical replay. [Execution inspector](docs/EXECUTION_INSPECTOR.md)

Administrator manual operations and scheduled execution use the same private worker, queue and claims. Reviewer uploads default to immediate direct queueing. The execution inspector distinguishes the trigger from the inference mode. [Execution triggers](docs/EXECUTION_TRIGGERS.md)

Gmail intake uses bounded read-only discovery, local attachment screening and a resumable Drive handoff. The administrator portal shares the Drive queue when configured. Reviewer uploads remain workspace-isolated. See [Gmail intake verification](docs/GMAIL_INTAKE_VERIFICATION.md).

The optional [reviewer Drive storage](docs/REVIEWER_DRIVE_STORAGE.md) keeps originals in private per-reviewer Drive workspaces. The portal authorizes and proxies originals, and SQLite retains the queue, results and usage evidence. Live reviewer activation remains gated.

The daemon discovers configured Drive and Gmail intake without a browser session. The portal reports worker availability and refreshes persisted invoice states in the background. [Scheduler acceptance and live gates](docs/SCHEDULER_ACCEPTANCE.md)

### Release candidate queue and batch routing

One administrator Drive scan durably queues every eligible PDF. The private worker checks the direct queue every five seconds by default. Gmail handoffs enter that queue during the Gmail task, and a disabled Gmail task leaves direct Drive intake available. Administrator batch jobs wait for native submission and route their original Drive files after result persistence. The loopback smoke workflow still permits one new request per approved run.

The full local suite passed 140 tests. The earlier Bridge and Drive pilot remains the live evidence. Current release evidence, credential gates and Compose settings are in the [release acceptance report](docs/RELEASE_ACCEPTANCE.md).

Production Gmail discovery defaults to `in:inbox has:attachment filename:pdf -in:spam -in:trash` for the business mailbox. Labels and sender allowlists are optional. The adapter screens PDF attachments locally before Drive handoff and records uncertain PDFs for intake review. Discovery defaults to a seven-day window and up to 50 messages and 50 attachments per pass. An interrupted scan retains its date bounds and cursor. A subsequent scan can extend the lower bound to cover time since the last completed scan. Messages must satisfy the current Inbox policy.

See the [Gmail verification guide](docs/GMAIL_INTAKE_VERIFICATION.md).

Live Gmail screening verified one synthetic PDF against its fixture hash. Inbox-wide discovery and Drive transfer are pending. [Gmail verification guide](docs/GMAIL_INTAKE_VERIFICATION.md)

On 6 December 2026 a scoped live Gmail transfer found one synthetic message and one eligible PDF and created one Drive original. A download matched the approved SHA-256. SQLite retained Gmail as the original source and the canonical job stayed queued. The Drive journal identifies the administrator root and records the attachment and transfer reference. The administrator SQLite database links Gmail message and MIME part provenance to the canonical job and Drive file. Persisted inspector events covered download, validation, fingerprinting and handoff. Scoped Drive discovery rediscovered only that original and preserved its provenance. The first replay reached content deduplication with zero uploads. After switching the attachment checkpoint to the stable MIME part identity, a repeat hit the checkpoint with zero attachment inspections and zero uploads. No additional extraction or Bridge expenditure occurred.

[Verification evidence](docs/GMAIL_INTAKE_VERIFICATION.md)

Live multi-attachment Gmail intake verified two independent invoice jobs and two hash-matched Drive originals from one email. The brochure was excluded and replay created nothing new. [Gmail verification evidence](docs/GMAIL_INTAKE_VERIFICATION.md)

The isolated scheduled-discovery harness is prepared and its mock dry run passed. It uses the application Scheduler tick and production Gmail Inbox PDF query with a fixed window. The guarded read-only callback verifies a sole candidate's Message-ID after discovery and then checks the PDF hash. The replay uses the saved checkpoint and cached Gmail responses. The full suite passed 148 tests. The subsequent live result is recorded below.

The isolated live Gmail scheduler canary for the 6 December 2026 synthetic delivery query found one candidate using the normal Inbox PDF policy within the fixed test window. The supplied Message-ID matched only after discovery. The scheduled tick inspected one attachment and classified one invoice as eligible. The PDF matched the recorded practice fixture invoice-018 SHA-256. SQLite recorded the scheduled trigger, Gmail discovery and download, validation, fingerprinting and relevance events. A restarted scheduler replay used cached Gmail responses and the persistent checkpoint, recorded previous=1 and inspected=0, and created no jobs. The check ran without a dashboard. It made zero Drive uploads and zero Bridge requests. The canary used the production scheduler and Gmail intake with a guarded read-only callback. Continuous scheduling and the hosted production worker remain pending.

Reviewer storage has passed local authentication, workspace authorization, quota and mocked Drive recovery checks. A separate reviewer storage OAuth grant and live owner-only Drive verification passed. [Reviewer storage verification](docs/REVIEWER_DRIVE_STORAGE.md)

On 7 December 2026 the live Drive API confirmed distinct expected administrator and reviewer identities. The dedicated reviewer root was owned by the reviewer account and exposed only an owner grant. The isolated portal used two synthetic reviewer workspaces with six workflow folders each. Three canonical Drive originals were verified against fixture SHA-256 hashes. The same bytes replayed in one workspace reused its job and original, while those bytes in another workspace created an independent job and Drive file. Repeated initialization and storage preparation reused the same IDs. Authenticated owner downloads matched fixture bytes and exposed scoped execution traces. Cross-reviewer and administrator document requests were denied, and reviewers could not open integration settings, scheduler controls or global usage. Inspected reviewer responses excluded private Drive identifiers. The configured upload cap was enforced. All six credential files were byte-identical before and after and remained ignored and untracked. No administrator Drive original was accessed or changed.

The complete regression suite passed 148 tests, including atomic daily document quotas and interrupted-upload and retention behavior with test doubles. The live gate invoked storage preparation through the existing adapter in isolated local application state. It made zero Bridge requests and incurred zero additional expenditure. Live Drive deletion, production-worker processing and hosted isolation remain separate checks.

[Reviewer storage evidence](docs/REVIEWER_DRIVE_STORAGE.md)

A controlled live retention run removed one synthetic reviewer original and preserved non-sensitive usage. [Reviewer Drive verification](docs/REVIEWER_DRIVE_STORAGE.md)

The retention milestone regression suite passed 149 tests.

The live reviewer direct-processing preflight queued one verified synthetic invoice through the authenticated local portal. Worker inference and end-to-end routing are pending paid approval. [Release acceptance](docs/RELEASE_ACCEPTANCE.md)

On 7 December 2026 the operator ran the approved single direct Bridge request through the authenticated reviewer portal and guarded private worker. Practice invoice-016 returned all 16 fields and routed to Human Review. Bridge reported NGN 1.67, 817 input tokens, 326 output tokens, 1,143 total tokens and 2,814 ms latency. The earlier smoke test reported NGN 1.74, for NGN 3.41 across two requests. These are provider-reported canary measurements. The controlled administrator direct workflow, native batch canary and hosted worker remain pending. [Reviewer verification](docs/REVIEWER_DIRECT_VERIFICATION.md)

The original hash-verified invoice prints VAT at 7.5% (NGN 8,025.00) and a levy at 2% (NGN 2,140.00), both calculated on the NGN 107,000.00 subtotal. The components sum to NGN 10,165.00 and reconcile to the printed total of NGN 117,165.00. Bridge combined the tax amounts correctly but supplied the VAT component rate as the sole tax rate and omitted the ambiguity and review flags. The NGN 2,140.00 apparent mismatch is exactly the levy. The Decimal validator correctly rejected the single-rate representation, and Human Review was the expected destination. The original invoice reconciles. The generic reason communicates an inconsistency in the extracted representation and leaves the underlying multiple-tax cause implicit. [Reviewer verification report](docs/REVIEWER_DIRECT_VERIFICATION.md)

The Rivermark administrator Gmail-origin invoice is verified and queued for a controlled direct run. Its expected destination is Processed, subject to actual extraction and validation. [Administrator preflight](docs/ADMIN_DIRECT_VERIFICATION.md)

Customer-facing portal refinement is a mandatory pre-release gate. The existing API, authorization and processing contracts are preserved. [Portal acceptance criteria](docs/RELEASE_ACCEPTANCE.md#mandatory-portal-usability-acceptance-before-release)

The pre-release portal gate requires deterministic invoice summaries, financial findings and next actions derived from verified application evidence. Interpretation is planned and will require no additional inference. [Acceptance criteria](docs/RELEASE_ACCEPTANCE.md#mandatory-evidence-based-invoice-interpretation)

On 7 December 2026 the approved Rivermark administrator queue submitted one native-PDF direct request. The Gmail-origin job reached 03_Processed. All 16 fields passed schema validation and all 11 source-verifiable top-level fields matched the original, including line items and the printed tax. The four review and completeness signals agreed with the clean fixture. Office Supplies was the extracted category and has no annotated category for scoring. All four Decimal arithmetic checks passed. Bridge reported NGN 1.45, 817 input tokens, 270 output tokens, 1,087 total tokens and 2,399 ms inference latency. Claim to completion was 16,007 ms. The three separately verified canaries total NGN 4.86 in provider-reported expenditure. The private report retains the provider request ID.

One routed job and one Gmail-origin usage entry persisted. The final Drive parent and SHA-256 matched. Administrator details and the execution trace remained available. The protected PDF response matched the fixture, and CSV contained the canonical job once. Uploading the same bytes through the portal reused the job, original Drive reference, Gmail provenance and charge. Reopening the local application on the same data preserved the result. No additional inference was made during verification.

[Administrator direct verification](docs/ADMIN_DIRECT_VERIFICATION.md)

Live administrator acceptance confirmed one Gmail-origin job across Gmail, Drive and portal sightings, with five recorded duplicate-content events and one reported charge. Across three synthetic direct runs, Bridge reported NGN 4.86. [Administrator verification](docs/ADMIN_DIRECT_VERIFICATION.md)

Bridge completed the single native batch on 7 December 2026. The result matched the original canonical Gmail-origin practice invoice and returned an item HTTP 200. The shared validator accepted all 16 fields and routed the original to 04_Human_Review with ARITHMETIC_MISMATCH and MODEL_REVIEW_REQUIRED. The Drive SHA-256 matched the fixture. One extraction and one batch ledger entry persisted. A fresh reconciliation process reopened the saved batch state and performed zero additional settlements or moves. The running administrator portal served the verified PDF, included the job once in CSV and displayed persisted batch stages. Batch cost and model inference latency were unavailable in the provider result. [Batch verification](docs/NATIVE_BATCH_VERIFICATION.md)


## Invoice details and evaluation readiness

The authenticated portal presents saved supplier and invoice information, extracted amounts, arithmetic findings, routing and next steps. Its interpretation is deterministic and works without another Bridge request. Bridge native evaluation remains gated on the provider controls and case reconciliation in the [workload decision](docs/BRIDGE_WORKLOAD_DECISION.md).

The Stage 8A suite passed 155 tests. [Local portal acceptance](docs/PORTAL_LOCAL_ACCEPTANCE.md)


The Stage 8A release candidate explains tax-rate discrepancies separately from invoice-total reconciliation. See the [publication and Coolify runbook](docs/STAGE_8A_RELEASE_RUNBOOK.md).


[Invoice report acceptance](docs/INVOICE_REPORT_ACCEPTANCE.md) covers saved direct and batch results, queued documents and a controlled uncertain-submission case. Both roles see the business report first, with optional sanitized technical details.


## Portal presentation

The local portal uses a responsive workspace shell and a readable saved invoice report. The [UI acceptance report](docs/STAGE_8B_UI_ACCEPTANCE.md) records browser evidence. Authenticated captures are kept with private review materials.

![Bridge Invoice Intelligence sign-in screen](docs/images/portal-sign-in.png)


Administrator ingestion views show authorized history and Bridge ledger usage by channel. See the [dashboard metric availability matrix](docs/DASHBOARD_METRIC_AVAILABILITY.md) for current-page and all-time scope distinctions.


[Ingestion history and execution inspector](docs/INGESTION_HISTORY_UI.md) describes the channel tabs, contextual drawer and authorized recent execution index.


[Under the Hood live monitoring](docs/LIVE_EXECUTION_MONITOR_UI.md) describes the sidebar monitor, acknowledged-upload selection, live and historical states, and active-list scope.


The [reviewer workspace UI report](docs/REVIEWER_WORKSPACE_UI.md) covers personal processing views, protected reports and expenditure. Before and after authenticated screenshots remain in the private review bundle.

The Stage 8B visual corrections give administrator and reviewer users independent portal views. The Overview shows scoped counts, processing outcomes and recent activity. Reviewers see their daily allowance and reset, and Under the Hood groups recorded events into business stages with an expandable technical timeline. Invoice details show extracted and calculated financial values side by side. The [Stage 8B acceptance report](docs/STAGE_8B_UI_ACCEPTANCE.md#final-visual-review-corrections) records local evidence and the Stage 8C data gaps. Visual approval and hosted verification remain pending.

Stage 8C adds workspace-wide invoice outcomes and currency-grouped values, canonical channel analytics, duplicate sightings, personal usage by model and mode, and cross-page execution discovery. Scan history shows recorded observations and identifies partial coverage. The [analytics API contract](docs/STAGE_8C_ANALYTICS_API.md) describes metric and permission boundaries. Local results and remaining release checks are in the [Stage 8C verification report](docs/STAGE_8C_VERIFICATION.md).

Stage 8D adds administrator scan history for future Gmail and Drive activity, including empty, failed and interrupted scans. Gmail attachment observations preserve existing decision codes and use anonymous labels. The [scan design](docs/STAGE_8D_SCAN_DESIGN.md), [local acceptance](docs/STAGE_8D_VERIFICATION.md) and [expenditure reconciliation](docs/STAGE_8D_EXPENDITURE_RECONCILIATION.md) describe the verified scope and remaining hosted checks.

The portal labels provider-reported AI charges as **Wekoya Processing Cost**. Estimated processing cost and charges awaiting confirmation remain separate. Administrator overview costs cover recorded usage across authorized roles, and reviewer costs cover their workspace. Invoice values describe supplier documents rather than inference expenditure.

The final local candidate passed **164 regression tests**. Feature development is frozen while visual approval, Docker runtime verification, and the hosted migration rehearsal are pending. The [Stage 9A release preparation](docs/STAGE_9A_RELEASE_PREPARATION.md) includes publication commands, Coolify configuration, volume backup and rollback, and separate hosted acceptance gates.
