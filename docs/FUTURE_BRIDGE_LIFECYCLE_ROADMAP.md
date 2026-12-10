# Future Engineering Milestone — Bridge Native Evaluation, Model Optimisation and Lifecycle Management

10 December 2026 · **Status: Proposed Future Milestone (Not Implemented)**

> **Release boundary:** This milestone is strictly **future roadmap documentation**. None of Phases 1–6 have been implemented, executed as paid runs, or deployed. This milestone is **not** a blocker for the current production release (`1e29aa3` live; `3310eab` local global-safeguards candidate), final hosted acceptance, demonstration video, or engineering review. Formal held-out accuracy benchmarking (`95%` remains an unachieved target), native model optimisation, and Live Name (`cfg:<name>`) batch verification remain explicitly deferred future work.

## Strategic purpose

The current release establishes **AI workflow engineering**: reliable multi-channel ingestion, workspace-scoped SHA-256 deduplication, deterministic Python `Decimal` validation, RBAC and credential isolation, atomic SQLite expenditure safeguards, and audited direct + native batch inference.

This next milestone extends the system into two complementary disciplines:
- **AI evaluation engineering:** Measuring extraction accuracy, critical-field correctness, schema compliance, latency, token usage, and actual NGN expenditure rigorously against frozen practice and private held-out splits.
- **AI lifecycle engineering:** Using Bridge's native Workloads / AI Tasks, model optimisation (`adapt`), Live Names (`cfg:<name>`), and optional fallback controls to optimize, deploy, monitor, and roll back model configurations without weakening deterministic financial safety.

## Updated project roadmap

| Stage | Capability | Status |
| --- | --- | --- |
| **Current release** | Core invoice intelligence system (16-field schema, Decimal validation, routing, reports) | Production-verified (`1e29aa3`) |
| **Current release** | Multichannel ingestion (Drive, multi-attachment Gmail, manual portal) & deduplication/provenance | Production-verified (`1e29aa3`) |
| **Current release** | Authentication, RBAC & service-scoped credential isolation | Production-verified (`1e29aa3`) |
| **Current release** | Direct & native batch accounting + read-only Wekoya account monitoring | Production-verified (`1e29aa3`; batch verified on admin) |
| **Current release** | Global expenditure safeguards, cross-role concurrency & fail-closed rejection hardening | Locally verified (`234` pytest + Chromium; backed up) |
| **Current release** | Final production deployment & zero-charge hosted acceptance | Pending explicit approval |
| **Post-acceptance** | Feature freeze, demonstration video & technical case study | Next |
| **Next milestone (Phases 1–6)** | Formal extraction accuracy benchmarking (13 practice / 7 private held-out) | Future (Proposed) |
| **Next milestone (Phases 1–6)** | Bridge native AI Tasks / Workloads & output contracts | Future (Proposed) |
| **Next milestone (Phases 1–6)** | Native model optimisation (`adapt` runs & candidate model evaluation) | Future (Proposed) |
| **Next milestone (Phases 1–6)** | Live Names (`cfg:<name>`), configuration versioning & optional fallback | Future (Proposed) |
| **Next milestone (Phases 1–6)** | Financial safety integration & Live Name native batch PDF compatibility | Future (Proposed) |
| **Next milestone (Phases 1–6)** | Developer enablement (Bridge MCP workflows & reusable customer starter kit) | Future (Proposed) |

---

## Phase 1 — Formal Baseline Benchmarking

- **Business objective:** Replace anecdotal single-invoice observations with statistically grounded baseline measurements of extraction quality, financial accuracy, turnaround latency, and NGN unit cost before comparing or switching models.
- **Technical objective:** Audit all 20 existing synthetic cases while strictly preserving the 13 practice / 7 private held-out split; verify expected extraction JSON and original PDF/JPEG attachment integrity; measure field-level accuracy, critical-field accuracy (`supplier_name`, `invoice_number`, `currency`, `subtotal`, `tax`, `total`), complete-invoice exact/normalized accuracy, missing/incorrect/hallucinated fields, and schema compliance; evaluate deterministic financial validation and routing accuracy **separately** from model extraction accuracy; record latency, input/output tokens, and provider-reported NGN cost across both direct and native batch inference.
- **Existing implementation and evidence:** 13 public practice cases and 7 private held-out cases with SHA-256 manifest verification (`docs/DATASET_VERIFICATION_REPORT.md`); offline scorer `evaluation/score_practice.py` separating exact vs normalized metrics, ordered line items, ambiguity fields, and routing (`docs/BRIDGE_BASELINE_READINESS.md`); live single-invoice observations (`₦1.45`–`₦1.75` direct, `₦0.87` native batch on `gemini-3.5-flash-lite`).
- **Remaining implementation gaps:** Live verification of the locally implemented v2 discount-aware extraction contract (`PROMPT_V2` / `InvoiceExtractionV2`) against Bridge's live multimodal API, complex multi-component tax schedules (e.g., VAT + sector levy) and tax-inclusive pricing structures, source-reviewed annotation revision separating document-level restrictions (e.g., synthetic `NOT PAYABLE` stamps) from financial-only labels; category ground-truth labels; automated direct-vs-batch benchmark runner; execution of the paid baseline run on the verified practice set and independent held-out pass.
- **API dependencies:** Bridge Chat Completions (`POST /v1/chat/completions`) and Native Batch (`POST /v1/batches`, `GET /v1/batches/{id}`) with explicit `gemini-3.5-flash-lite` and `max_tokens=1500`.
- **Acceptance criteria:** Zero leakage or contamination of the 7 held-out cases; deterministic offline scoring report publishing explicit denominators for all 16 fields, critical fields, complete invoices, hallucinations, schema compliance, validation/routing outcomes, direct vs batch cost, and latency; **no 95% accuracy claim unless empirically measured and published with exact denominators**.
- **Estimated expenditure:** Local catalog modeling for 13 direct practice cases on `gemini-3.5-flash-lite` is ~₦22.50 (typical tokens) to ~₦81.70 (1,500 output tokens/case), plus ~50% less for native batch; 7 held-out cases add proportional spend. These are modeled estimates requiring explicit budget approval prior to execution (`₦0.00` spent today).
- **Security and financial risks:** Accidental commit or provider upload of private held-out answers; unapproved spend or duplicate retries inflating benchmark cost; conflating model extraction misses with policy-model discrepancies (e.g., multi-tax invoices).
- **Required regression tests:** Scorer unit tests for missing/incorrect/hallucinated fields, exact vs normalized numeric/date matching, strict practice-vs-held-out isolation assertions, and zero-request dry-run cost estimation tests.

---

## Phase 2 — Bridge Native AI Tasks / Workloads

- **Business objective:** Register supplier invoice extraction as a managed, reusable Bridge AI Workload so prompts, output contracts, evaluation datasets, and quality reports live natively inside Bridge rather than solely in ad-hoc scripts.
- **Technical objective:** Verify current official Bridge documentation (`bridge.wekoya.tech/docs/workloads`) and live API contracts for workload registration (`POST /v1/workloads`), output contracts (`schema` + `fields` grading rules), NDJSON evaluation case imports (`POST /v1/workloads/{id}/cases`), baseline configuration registration (`POST /v1/workloads/{id}/configs`), run cost estimation (`POST .../runs/estimate`), evaluation/adaptation runs (`POST .../runs`), saved configurations, and evaluation reports. Reuse the frozen 16-field schema and deterministic grading rules. Resolve Stage 7B findings (legacy `invoice-001` 10-field mismatch and unverified downloadable PDF attachment bytes). Verify minimum dataset thresholds (Bridge recommends 20+ cases and holds out ~30% internally); if more practice cases are needed, generate and independently validate new synthetic practice fixtures without touching or exposing the 7 private held-out cases.
- **Existing implementation and evidence:** Saved AI Task matching the 16-field schema and Stage 7B capped baseline config (`gemini-3.5-flash-lite`, `max_tokens=1500`, repair disabled, no fallback) verified via read-only API reads (`docs/BRIDGE_WORKLOAD_PREFLIGHT.md`, `docs/BRIDGE_BASELINE_READINESS.md`); ignored local 13-case practice NDJSON export verified byte-for-byte; official Bridge workloads docs checked 9 Dec 2026.
- **Remaining implementation gaps:** Provider contract verification for PDF attachment byte persistence during NDJSON case import, baseline-only run payload vs `adapt`, exact `GET .../runs/{run_id}` response schema, replacement/isolation of the stale `invoice-001` pilot, deterministic grading verification on nested arrays/nulls, and optional generation of additional validated synthetic practice cases to meet Bridge's 20-case minimum.
- **API dependencies:** `POST /v1/workloads`, `POST /v1/workloads/{id}/cases` (`application/x-ndjson`), `POST /v1/workloads/{id}/configs`, `POST /v1/workloads/{id}/runs/estimate`, `POST /v1/workloads/{id}/runs`, `GET /v1/workloads/{id}/runs/{run_id}`.
- **Acceptance criteria:** Verified read-back of workload contract, exact practice case count, and original PDF attachment integrity; confirmed zero held-out contamination; validated `/runs/estimate` response before any paid run; reconciled Bridge native grade report alongside independent Python offline scores.
- **Estimated expenditure:** Read-only contract checks and `/runs/estimate` calls incur `₦0.00` inference spend; paid native evaluation runs require provider-returned estimate and explicit operator approval before submission.
- **Security and financial risks:** Accidentally uploading private held-out cases or real PII invoices into a hosted provider workload; temporary balance holds or unexpected multi-pass grader charges if model-judge grading is enabled instead of deterministic rules.
- **Required regression tests:** Mocked contract tests for NDJSON serialization, attachment byte round-trip decoding, held-out exclusion guards, deterministic grading rule validation, and pre-run estimate/approval gating.

---

## Phase 3 — Native Model Optimisation

- **Business objective:** Reduce per-invoice AI inference cost, token consumption, latency, and malformed JSON rates for high-volume customer deployments without compromising financial accuracy.
- **Technical objective:** Execute Bridge native `adapt` optimisation runs comparing lower-cost candidate models (e.g., `gemini-3.1-flash-lite`, `gemini-2.5-flash-lite`, or verified catalog equivalents) and Bridge-adapted prompt configurations against the Phase 1 baseline across NGN cost, tokens, latency, invalid structured responses, and critical-field accuracy. Interpret Bridge recommendations (`switch`, `switch_with_fallback`, `keep_current`, `need_more_cases`) alongside independent Python Decimal validation and private held-out verification.
- **Existing implementation and evidence:** Live Bridge model catalog confirmed multimodal PDF support and lower NGN token rates for `gemini-3.1-flash-lite` (₦393.25 / ₦2,359.50 per 1M tokens) and `gemini-2.5-flash-lite` (₦157.30 / ₦629.20 per 1M tokens) relative to `gemini-3.5-flash-lite` (₦471.90 / ₦3,932.50) (`docs/BRIDGE_WORKLOAD_PREFLIGHT.md`).
- **Remaining implementation gaps:** Completing Phases 1 and 2; defining explicit quantitative critical-field acceptance thresholds; obtaining provider `/runs/estimate` cost ceiling and operator budget approval; executing controlled `adapt` run(s); validating any recommended saved configuration independently on the private 7-case held-out split.
- **API dependencies:** `POST /v1/workloads/{id}/runs/estimate`, `POST /v1/workloads/{id}/runs` (`kind: "adapt"`, `source`, `target_models`, `budget`), `GET /v1/workloads/{id}/runs/{run_id}`.
- **Acceptance criteria:** Candidate model is **never** promoted solely because it is cheaper; critical financial field accuracy, schema validity, and deterministic validation/routing agreement must meet pre-declared acceptance thresholds on both practice and independent held-out evaluation; full cost/latency/accuracy trade-off table published.
- **Estimated expenditure:** Strictly bounded by the explicit `budget` parameter and pre-verified via `/runs/estimate` with operator approval prior to execution (modeled adaptation budgets typically ₦500–₦2,000 depending on case count and candidate models; `₦0.00` spent today).
- **Security and financial risks:** Overfitting adapted prompts to small synthetic practice sets; silent regression on edge cases (multi-tax, discounts, scanned/rotated PDFs, `NOT PAYABLE` stamps); runaway optimisation spend if `budget` caps or holds are unverified.
- **Required regression tests:** Automated comparison harness tests verifying acceptance threshold enforcement, rejection of cheaper candidates that regress critical financial fields, and preservation of 16-field contract compatibility.

---

## Phase 4 — Live Names and Configuration Management

- **Business objective:** Decouple production invoice-processing code from hardcoded model identifiers so evaluated model upgrades, prompt revisions, and emergency rollbacks happen cleanly through versioned configuration management.
- **Technical objective:** Verify official Bridge documentation and admin-scope API behavior for publishing evaluated configurations as Live Names (`POST /v1/workloads/{id}/deployments` → `cfg:invoice-extractor` or verified identifier), configuration versioning, zero-code model switching, provider-side output-contract validation (`wekoya.configuration.valid` or current documented response field), eligible automatic model fallback, one-click/API configuration rollback, **direct PDF inference compatibility**, and **native asynchronous batch PDF inference compatibility** (`/v1/batches`). Keep explicit explicit-model fallback (`gemini-3.5-flash-lite`) configurable as an operational rollback path.
- **Existing implementation and evidence:** `app/bridge_client.py` reads the model identifier from configuration (`WEKOYA_MODEL`); official Bridge docs (`bridge.wekoya.tech/docs/workloads`, checked 9 Dec 2026) document `POST /v1/workloads/{id}/deployments`, `model: "cfg:<name>"` on Chat Completions, automatic JSON repair/backup fallback, and optional traffic-learning controls.
- **Remaining implementation gaps:** Live API verification of admin-scope deployment endpoints, response payload fields (`response_model`, configuration version metadata), direct multimodal PDF execution against `cfg:<name>`, **whether `/v1/batches` accepts `cfg:<name>`**, and disabling provider-side traffic-content storage ("learn from live traffic") where customer privacy/retention policies prohibit storing real invoice payloads.
- **API dependencies:** `POST /v1/workloads/{id}/deployments` (admin API key scope), `POST /v1/chat/completions` (`model: "cfg:<name>"`), `POST /v1/batches` (`model: "cfg:<name>"` — compatibility unverified).
- **Acceptance criteria:** Verified configuration switch and rollback without modifying Python code; confirmed preservation of exact 16-field contract and Python validation; explicit pass/fail verification of native batch PDF compatibility (retaining explicit model configuration for batch if Live Name batch is unsupported); verified privacy setting (no unapproved request-content retention by provider traffic learning).
- **Estimated expenditure:** Deployment registration metadata calls incur `₦0.00` inference spend; single-invoice direct and batch smoke verification runs estimated at ~₦1.50–₦5.00 total upon explicit approval.
- **Security and financial risks:** Admin-scoped deployment API keys require stricter isolation than standard inference keys; enabling provider "learn from live traffic" stores rescued invoice content externally (privacy/PII compliance risk); unverified batch incompatibility could break scheduled batch processing.
- **Required regression tests:** Mocked Live Name response-parsing tests (verifying model/config attribution and rollback config switch), direct vs batch model-routing guard tests, and negative tests ensuring incompatible Live Name batch configs fail closed without silent downgrade or billing leaks.

---

## Phase 5 — Financial Safety Integration

- **Business objective:** Guarantee that model optimisation, Live Names, and automatic model fallback strengthen reliability without weakening the application's deterministic expenditure caps, concurrency protection, or auditability.
- **Technical objective:** Investigate and verify end-to-end financial safety when a single logical invoice job triggers Live Name JSON repair or automatic backup model fallback:
  - Determine whether both primary and fallback model attempts are billed and whether fallback charges appear in a single consolidated receipt or separate provider usage entries.
  - Recalibrate `ADMIN_RESERVATION_NGN` / `DEMO_RESERVATION_NGN` if multi-attempt fallback increases worst-case per-job cost beyond `₦7`.
  - Verify `UsageLedger` (`usage.sqlite`, `BEGIN IMMEDIATE`) global (`₦100`/`₦1,000`) and workspace (`₦50`/`₦500`, `₦35`/`₦350`) limits, cross-role concurrency (`GLOBAL_MAX_CONCURRENT_JOBS=1`), fail-closed `uncertain` quarantine, native batch status charge reconciliation, model/config version attribution (`model`, `response_model`, configuration ID), and accurate token/NGN reporting.
  - Keep Python `Decimal` validation and `Human Review` routing strictly independent of model or Live Name selection.
- **Existing implementation and evidence:** Authoritative single-ledger SQLite safeguards, integer-kobo admission, fail-closed post-dispatch HTTP `400/401/402/403/422/429/5xx` quarantine, and batch-charge audit table verified across 234 local tests (`docs/GLOBAL_EXPENDITURE_SAFEGUARDS.md`).
- **Remaining implementation gaps:** Live provider receipt inspection under fallback execution; ledger schema design if multi-attempt provider receipts expose separate primary/fallback token or cost entries; reservation sizing analysis for primary + fallback worst-case cost; batch reconciliation check under Live Names.
- **API dependencies:** Bridge Chat Completions & Batch response billing/usage metadata (`wekoya.cost`, `usage`, model/config metadata) and account usage endpoints.
- **Acceptance criteria:** Zero bypass of global/workspace daily/monthly budgets or `GLOBAL_MAX_CONCURRENT_JOBS=1`; exact reconciliation of total provider spend (including any fallback charges) against `usage.sqlite`; zero double counting or premature reservation release on uncertain fallback failures; deterministic Python financial validation and Human Review behavior unchanged regardless of active model/Live Name.
- **Estimated expenditure:** Covered by controlled single-request fallback verification canary (estimated ~₦3–₦10 total upon explicit approval; `₦0.00` spent today).
- **Security and financial risks:** Unaccounted fallback second-model charges causing silent budget overruns beyond `₦7` reservations; partial fallback failures leaving ambiguous billing state; misattributed model/config spend in administrator expenditure reports.
- **Required regression tests:** Multi-attempt fallback billing settlement tests, over-reservation overrun cap tests, uncertain fallback fail-closed quarantine tests, cross-role concurrency tests under Live Name configs, and reviewer workspace isolation tests ensuring config/fallback internals never leak across workspaces.

---

## Phase 6 — Developer Enablement

- **Business objective:** Accelerate future customer pilots and enterprise deployments by standardizing repeatable developer workflows, Bridge MCP tooling evaluation, and reusable customer deployment templates.
- **Technical objective:** Evaluate Bridge's official MCP server (`https://wekoya-api.wekoya.tech/mcp`, documented at `bridge.wekoya.tech/mcp`, checked 28 Nov 2026) to determine whether MCP workflows safely simplify model comparison, pre-spend naira cost estimation, workload evaluation, optimisation, and confirmation-gated configuration deployment through coding agents. Package reusable customer implementation patterns (multi-channel intake, SHA-256 deduplication, deterministic validation, SQLite/PostgreSQL budget safeguards, RBAC, Coolify/OCI deployment) and operational runbooks for adjacent document workflows (purchase orders, expense reconciliation, insurance claims, compliance review) without falsely claiming those workflows are pre-built.
- **Existing implementation and evidence:** Official Bridge MCP overview verified (`https://bridge.wekoya.tech/mcp`: bearer-key auth for coding agents, pre-spend pricing, explicit confirmation gates for key/budget/deployment mutations); reusable architecture documented in `README.md` and `docs/ARCHITECTURE.md`.
- **Remaining implementation gaps:** Controlled read-only MCP tool discovery against `https://wekoya-api.wekoya.tech/mcp` (verifying exact live tool names and scopes rather than relying on historical notes); least-privilege scoped key policy for MCP sessions; templated customer starter-kit documentation and operational checklists.
- **API dependencies:** Bridge MCP HTTP server (`https://wekoya-api.wekoya.tech/mcp`) and scoped Bridge API keys.
- **Acceptance criteria:** Verified inventory of supported MCP tools and confirmation boundaries; documented least-privilege key and monthly spend-limit guardrails for developer MCP connections; clear reusable deployment playbook separating verified invoice capabilities from domain-adaptation steps required for new customer document types.
- **Estimated expenditure:** `₦0.00` for read-only MCP capability discovery and documentation authoring; any paid MCP test calls require explicit confirmation and pre-call naira pricing approval.
- **Security and financial risks:** Over-privileged developer MCP keys capable of modifying live deployments or spending balance unintentionally; leaking customer documents or tokens into coding-agent transcripts.
- **Required regression tests:** Documentation consistency and secret-hygiene verification checks ensuring MCP setup instructions mandate scoped keys, spend ceilings, and confirmation gates, with zero credentials committed to version control.
