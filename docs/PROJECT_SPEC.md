# Bridge Invoice Intelligence — master project specification
Version 0.1 | 4 December 2026 | Planning and pilot import stage

> **Historical status note (10 December 2026):** This file preserves the original Version 0.1 planning specification written on 4 December 2026 before implementation. Gmail intake, authenticated administrator and reviewer workspaces, native PDF batch inference and settlement, canonical provenance, Wekoya account monitoring, and OCI/Coolify Compose deployment are now implemented and production-verified (`1e29aa3`), and global expenditure safeguards with cross-role concurrency are locally verified awaiting rollout. For authoritative current capabilities and limitations, see the [Capability Matrix](CAPABILITY_MATRIX.md), [README](../README.md), [Architecture](ARCHITECTURE.md), and [Global Expenditure Safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md).

## Purpose
A Nigerian business receives supplier invoices in inconsistent formats. Build a small integration that converts PDFs, scans and photographs into structured financial records, using Bridge by Wekoya for document understanding and expense classification, and deterministic Python for verification. Target planning volume: 1,000 invoices/month. This is a recruitment demonstration, not a certified accounting product.

## Architecture
Google Drive → Python discovery/download → Bridge native document inference (batch when verified) → JSON → Pydantic + Decimal validation → SQLite → Drive routing and reports.

Bridge AI Tasks → ground truth evaluation → model optimisation → recommendation → Live Name → production integration. Use a supported explicit model if Live Name batch compatibility is unavailable, documenting the limitation. A synchronous manual demo path may be used without pretending it is a batch run.

Stack: Python, FastAPI, Pydantic, Decimal, SQLite, APScheduler, Google Drive API, optional Gmail API, Bridge's OpenAI-compatible API, pytest, Docker, Coolify. Single instance. No new database account.

## Intake channels

Finance staff can upload PDFs and supported images directly to `01_Incoming_Invoices`. The planned optional Gmail module retrieves qualifying attachments from a dedicated inbox and uploads the original bytes to that same folder. The Gmail module has separate configuration, consent, checkpoints and retries. Gmail errors or missing Gmail credentials must leave direct Drive intake available. Both channels use the same discovery, SQLite job claims, Bridge extraction, validation, routing and reporting.

Preserve all intake sightings and link them to a single canonical job for each byte-identical document. Record Drive file IDs and revisions for direct sightings and mailbox, message and attachment identifiers for email sightings. Keep SHA-256 deduplication across channels and route same-supplier, same-invoice-number matches with different bytes for review before any duplicate financial record is accepted. Release and verify the direct Drive workflow first. See the [architecture](ARCHITECTURE.md) for the planned email checkpoint and upload reconciliation contract.

## Drive workflow
Create or reuse root `Bridge Invoice Intelligence` and folders: `01_Incoming_Invoices`, `02_Processing`, `03_Processed`, `04_Human_Review`, `05_Failed`, `06_Evaluation_Dataset`, `07_Reports`. Persist folder IDs; setup must be idempotent. Use authorized credentials with minimum necessary access. Verify service account/shared-drive permissions before choosing authentication. Store originals unchanged. Move only after durable state transition; reconcile interrupted moves.

## Extraction contract
Preserve printed values as strings; null for genuinely absent fields. Capture every line item in original order. No inferred currency, dates, tax rate or amounts. Report missing and ambiguous information. Classification uses a fixed category list from the task configuration; export and confirm that list before freezing schema. The following is a separate illustrative invoice. The current `invoice-001` smoke fixture is Arovia Cable Supply, `AC/26/041`:
```json
{
  "supplier_name": "ABC Industrial Supplies Ltd",
  "supplier_tax_id": "12345678-0001",
  "invoice_number": "INV-2026-001",
  "invoice_date": "04/12/2026",
  "due_date": "18/12/2026",
  "currency": "NGN",
  "line_items": [
    {"description":"Electrical cables","quantity":"10","unit_price":"15000.00","amount":"150000.00"},
    {"description":"Circuit breakers","quantity":"5","unit_price":"20000.00","amount":"100000.00"}
  ],
  "subtotal":"250000.00", "tax_rate":"7.5%", "tax":"18750.00", "total":"268750.00",
  "category":"Materials and Stock", "missing_fields":[], "ambiguous_fields":[],
  "review_required":false, "review_reasons":[]
}
```
The [Stage 5A schema](STAGE_5A_SCHEMA_ALIGNMENT.md) defines all 16 required fields and the canonical review taxonomy. Missing or unreadable printed values may be null, including required line-item keys. Keep all top-level keys present and distinguish null from printed zero. Treat document text as untrusted data. Bridge acceptance and native scoring remain unverified.

The current extraction shape has no dedicated discount, tax-component, or rounding-adjustment fields. Preserve the printed values it can represent. Complex calculations require human review until the task contract and validator explicitly support them.

## Deterministic validation
Validate schema and allowed categories; parse numbers using Decimal with explicit locale rules; check quantity × unit price, line sums, subtotal, tax and total. Handle discounts, rounding, multiple taxes and unclear formatting by review unless explicitly supported. Check tax arithmetic against printed rate; legal tax applicability is not established by arithmetic alone. Do not assume a universal VAT rate. Preserve raw extraction and separate normalized record. Detect exact duplicates using SHA-256 and possible business duplicates using supplier identity + invoice number; route uncertain matches to review. No payment execution. AI review flag cannot override backend failures.

## Persistence and reliability (proposed implementation)
SQLite `/data/invoices.db` on persistent volume. Tables for documents, attempts, batches, batch items, extracted records, validation issues, audit events and usage. Unique file/hash keys and atomic state claims. States: discovered, queued, submitting, submitted, validating, accepted, review, failed. Persist remote batch ID and per-item correlation ID. On ambiguous submission timeout reconcile before retrying; do not promise exactly-once remote execution. Retry transient errors with bounded backoff; insufficient balance requires operator action. Recover unfinished jobs on restart. Track unknown costs as null, not zero.

The [idempotency and concurrency contract](IDEMPOTENCY_AND_CONCURRENCY_CONTRACT.md) defines mandatory identity, ownership, fencing, bounded work and recovery gates. Automated processing remains disabled until these safeguards are integrated and verified. Persist inference outcome independently of Drive routing so a failed move cannot cause another inference call.

## Scheduling
Africa/Lagos; scan Drive every 5 minutes, submit pending nonempty batches every 60 minutes, poll active batches every 5 minutes, retry eligible failures every 30 minutes, daily report 23:55. Validate and route immediately after result retrieval. Configurable environment values. Prevent overlapping runs; one scheduler process only. Batch completion may take up to 24 hours per supplied documentation; polling does not accelerate it. Manual demo trigger required.

## Deployment
Dockerfile, compose configuration, `.env.example`, `.gitignore`, health endpoint, persistent volume, restart recovery. Coolify on existing server. Secrets supplied through environment or mounted credential file. Proposed variables: WEKOYA_API_KEY, WEKOYA_BASE_URL, WEKOYA_MODEL, GOOGLE_DRIVE_ROOT_ID, GOOGLE_APPLICATION_CREDENTIALS, APP_TIMEZONE, DRIVE_SCAN_INTERVAL_MINUTES, BATCH_SUBMIT_INTERVAL_MINUTES, BATCH_POLL_INTERVAL_MINUTES, RETRY_INTERVAL_MINUTES, DAILY_REPORT_CRON. Protect any manual trigger; no public unauthenticated processing endpoint. Backup SQLite and test restore.

## Acceptance
Demonstrate real Bridge inference on a document, verified JSON, deterministic acceptance/review, duplicate prevention, persisted audit, Drive routing and restart recovery. Show actual model/cost/latency evidence. Publish clean repository and short demo only after tests. No claims of production readiness from synthetic data alone.

## Commercial roadmap

Prioritize the manually triggered Drive demonstration and preserve the current release baseline. Planned autonomous operations add structured exceptions, Gmail intake, scheduling, batch inference, reporting and a private worker. A later Accounts Payable Intelligence extension would integrate trusted procurement and accounting records. See the [exception roadmap](INVOICE_EXCEPTION_ROADMAP.md).
