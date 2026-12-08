# Coding agent instructions — Bridge Invoice Intelligence
Read `docs/PROJECT_SPEC.md`, `docs/BRIDGE_INTEGRATION_FINDINGS.md` and `docs/IMPLEMENTATION_TRACKER.md` before coding. Keep private preparation, review archives, and held-out evidence out of version control until the final evaluation permits release of held-out material.

Build a small invoice-processing demonstration. Bridge is the sole AI inference provider. Use native Bridge evaluation and optimisation. Python owns deterministic financial validation and orchestration. No automatic payments, standalone frontend service, RAG, external OCR, Redis or additional database service. Refine the existing portal under the release gate below. Report only observed benchmarks and verified capabilities.

Work one stage at a time; inspect existing files before changes. Write tests before marking a stage complete. Record commands, actual outputs, failures and changed files. Never expose API keys, invoice personal data, base64 documents or Google credentials in logs or Git. Use synthetic fixtures by default. Do not run paid evaluations, deploy, or push without approval. Verify current Bridge contracts before implementing uncertain endpoints. Preserve printed values separately from normalized values. Never silently correct financial discrepancies.

Treat idempotency, concurrency and restart recovery as activation gates. Follow the [processing contract](docs/IDEMPOTENCY_AND_CONCURRENCY_CONTRACT.md). Keep automation disabled until its mocked concurrency and failure-injection tests pass. Quarantine uncertain billable submissions and reconcile them before considering a retry.

Treat Drive as the shared intake boundary. The optional Gmail module has separate credentials, checkpoints and failure handling. Direct Drive processing must work without Gmail credentials. Preserve email and Drive provenance, deduplicate unchanged bytes across channels, and use one downstream job, extraction, validation, routing and audit pipeline. Verify and release the Drive workflow first.

## Documentation and GitHub synchronization

For every significant feature, architectural change, security improvement, integration, bug fix, or verification milestone:

1. Update the public README, the dated changelog, the implementation tracker, and the relevant technical evidence.
2. Run the relevant tests. Record actual results and distinguish local, mocked, and live verification.
3. Commit the implementation and its documentation together. Push only changes approved for public release. An approved publication milestone remains open until the approved changes are synchronized with GitHub.

Keep the README current on the business problem, architecture, workflow, stack, Bridge and Drive integration, SQLite safeguards, duplicate prevention, failure recovery, financial validation, credential security, verified tests, measured evaluation and inference metrics, demonstration URL, setup and deployment. Identify pending functionality and limitations. Never publish credentials, OAuth tokens, private interview materials, or held-out answers.

Run the Stage 5E dashboard on loopback only. Keep operational endpoints separate from the public FastAPI app. Allow only approved synthetic bytes in demonstration runs and require a fresh preview and explicit live approval. The strict limit is one new Bridge request per run.

Preserve the 16-field Bridge schema, saved task configuration, evaluation dataset and verified receipts for the application release. Bridge supplies document observations. Python owns validation, structured business decisions and routing. Processed records have passed configured validation. Payment authorization and execution remain outside scope. Never use uncalibrated model confidence to accept invoices automatically. Future schema changes require versioning, migration, regression tests and fresh approved evaluation.

Use the shared Stage 6A processing engine for future Drive, Gmail and portal adapters. Keep workspace scope explicit. Future accounts, model or quota changes require scoped tests and the applicable authorization gate. Do not expose new upload or inference surfaces before reviewer isolation and billing controls are verified.

Preserve the frozen interactive release scope and the reviewer limits documented in docs/REVIEWER_PORTAL_RELEASE.md. Apply daily document quotas per reviewer and the shared active-job limit across inference modes before enabling billable processing. Keep portal sessions and documents workspace-scoped. Derive operational health from runtime evidence and keep credentials out of the UI.

Keep execution traces tied to actual workspace activity and use only approved event metadata. Preserve persisted ordering and cursor resume. Omit unobserved timings and never materialize private credentials, mailbox content, paths or document bytes in the inspector.

Use the same private worker and fenced processing paths for manual and scheduled operations. Keep manual commands durable, administrator-only and distinct from provider inference modes. An interrupted command must never bypass submission reconciliation.

Keep Gmail discovery explicitly scoped and bounded. Filter and screen locally before Bridge. Link administrator Gmail, portal and Drive sightings in their authorized workspace and reuse the canonical reserved Drive ID. Reviewer uploads remain isolated.

Use the separately configured reviewer Drive container only after approval. Verify owner-only permissions and scoped parentage. Keep reviewer Drive IDs and credentials out of browser responses and preserve usage when expiring sensitive originals and results.

Keep portal submission and rendering independent of the scheduler and private worker. Test offline queueing, browser reconnect, manual work with scheduling disabled, and scheduled ingestion without a browser. Distinguish mocked worker restart evidence from a verified Coolify restart.

Keep discovery independent from queue draining. Persist the canonical Drive reference and inference mode before processing. Administrator batch jobs settle through native batch reconciliation and route the persisted original. Preserve the single-request limit for controlled live verification.


## Website and private project evidence

For each significant implementation, integration, defect fix, verification milestone or architecture change, synchronize the public website, README, changelog, implementation tracker and relevant public engineering evidence. Include architecture, runtime settings, security and concurrency contracts, release acceptance and deployment instructions when affected. Publish observed test counts and measured costs, usage and latency. Identify whether evidence is local, mocked, live or hosted. Update privacy and terms when data access, processing or retention changes. Preserve responsive layout, developer attribution and public links. Verify responsive layout when website copy or presentation changes.

Update the ignored private dossier, interview preparation notes, short demo script and technical walkthrough. Preserve historical decisions, evidence and limitations. Use only capabilities that have passed the applicable gates in final recordings. Exclude private materials, Google Drive IDs, credentials, secrets and held-out evidence from public assets and version control. Include a documentation synchronization summary in every stage completion report. Push and deploy only after approval.

## Mandatory portal usability acceptance before release

Finish the currently approved live backend acceptance gates before implementing the dedicated portal refinement. Refine the existing authenticated portal and preserve the public site's green, white and neutral visual language. Verify accessible keyboard interaction and mobile, tablet and desktop layouts.

- Reviewer workspace: use plain financial language, status and next actions, grounded invoice totals, searchable history, drag-and-drop PDF upload, immediate or scheduled processing choices, workspace-scoped expenditure, and clear availability and error states. Read all upload, allowance, reset and retention limits from authenticated runtime settings.
- Administrator workspace: keep operational navigation for invoices, intake, queue, batch, Human Review, expenditure, integration health, scheduling and settings. Enforce administrator permissions on the server.
- Invoice details: use a structured view with supplier, dates, line items, totals, validation, missing and ambiguous fields, independent AI and backend decisions, and authorized PDF preview or download. Offer optional authorized raw JSON. Describe the multiple-tax example as extracted tax information requiring verification.
- Under the Hood: default reviewers to a business overview derived from persisted events. Provide a technical view with timestamps, durations, model, tokens, request ID and expenditure. Distinguish queue wait, worker duration and inference latency. Verify live updates, reconnect, history and independent scrolling.
- Preserve APIs, state machine, role and workspace isolation, credential boundaries, retention, idempotency and quota enforcement. Keep Drive references and internal billing attempt IDs private. Show only measured metrics, recorded events and functioning controls.
- Before release, verify authentication, uploads, filters, details, PDF access, inspector, expenditure, permissions and responsive layouts. Capture screenshots, run the full regression suite and synchronize public and private project materials.

## Mandatory evidence-based invoice interpretation

During the dedicated pre-release portal refinement, make the default administrator and reviewer invoice details explain the invoice and next action in plain language. Derive the interpretation deterministically from the existing structured extraction, validation results and persisted routing outcome. Rendering and regenerating an interpretation must make zero Bridge requests.

- Summarize known supplier, line items, dates, category and totals. Show what was checked, missing or ambiguous information, findings, next actions, authorized PDF access and recorded processing expenditure. Offer expandable, workspace-authorized raw JSON, model, tokens, request ID, validation flags, exception codes and execution history.
- Use the backend decision as the application outcome. Interpret successful, review, duplicate, invalid, uncertain and failed states using the evidence available. Claim reuse or avoided inference cost only when recorded. Use a generic next action where the cause is unknown. Preserve existing API contracts, authorization, retention and the 16-field schema.
- Show supported arithmetic with extracted values, calculated values and the difference. Distinguish extracted-data inconsistencies from verified source-document errors. For the verified multiple-tax sample, explain the NGN 2,140 discrepancy without claiming the application detected a levy. Avoid invented values, legal conclusions, fraud claims or payment authorization.
- Require regression coverage for successful processing, multiple-tax discrepancies, missing and ambiguous fields, duplicates, invalid documents, uncertain submissions and processing failures. Assert consistency with persisted decisions and zero provider requests on rendering or regeneration.

## Execution timing presentation

Separate full document history, individual operations and duplicate sightings. Display manual wait, worker duration, provider latency and routing duration only from recorded intervals. Preserve start and completion semantics and label historical results without stage evidence.


## Frontend design rules

Follow [UI design rules](docs/UI_DESIGN_RULES.md) for presentation changes. These rules preserve all backend safety requirements and release gates.


Keep reviewer presentation at parity with the shared portal design. Use only scoped reviewer data for workload and expenditure. Follow [reviewer workspace UI coverage](docs/REVIEWER_WORKSPACE_UI.md).
