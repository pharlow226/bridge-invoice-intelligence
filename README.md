# Bridge Invoice Intelligence

Bridge Invoice Intelligence is an independent demonstration for processing supplier invoices in inconsistent formats. The design uses Bridge by Wekoya for document inference and classification, then Python for deterministic financial checks and human review routing.

**Planned public website** [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com).

The current implementation includes FastAPI branding pages and health endpoint, a mock-tested Bridge adapter, a Google Drive adapter verified live with a synthetic invoice, a reproducible practice dataset, and a standalone SQLite job repository. Live Bridge PDF inference, native evaluation and optimisation, financial validation, scheduling, and HTTPS verification remain pending. See the [implementation tracker](docs/IMPLEMENTATION_TRACKER.md).

## Architecture

Finance staff can upload invoices directly to the dedicated Google Drive inbox. A planned, optional Gmail module will copy eligible supplier attachments to the same inbox. Direct Drive intake needs no Gmail credentials, and mailbox failures must leave it available. Both channels share one Python and SQLite job queue, one Bridge extraction path, and the same financial checks, human review, routing and reports. [Architecture and decisions](docs/ARCHITECTURE.md)

The shared design preserves Drive revisions and, for future email intake, mailbox, message and attachment identifiers. SHA-256 links identical bytes across channels to one canonical job while retaining each sighting. Different bytes with matching supplier and invoice number require business-duplicate or correction review. Python owns Decimal-based financial checks. This workflow has no payment execution path.

## Implementation status

| Capability | Evidence |
| --- | --- |
| Public pages and health | Implemented and tested locally |
| Direct Google Drive operations | Live-verified with one synthetic PDF |
| SQLite identity, claims and fencing | Implemented and tested locally with mocked inference |
| Bridge PDF/JPEG adapter | Mock-tested. Live PDF inference remains pending |
| Gmail invoice intake | Planned as an optional module after the Drive-first release |
| Financial validation, native evaluation, scheduling and operational reports | Planned. Automated processing stays disabled |

## Verified reliability

**65 tests passed locally.** A controlled test sent 100 duplicate invoice sightings across 10 concurrent threads and produced **one processing job, one mocked inference request, and one stored extraction**. A separate live Drive check refreshed OAuth, verified seven folders across four initialization calls, and uploaded, discovered, downloaded, and moved one synthetic PDF. No Bridge inference was called. [Live Drive verification](docs/DRIVE_INTEGRATION_VERIFICATION_REPORT.md#stage-4b-live-drive-results)

The SQLite repository deduplicates identical bytes and repeated Drive file revisions. Atomic claims and fencing tokens prevent stale workers from committing results. Uncertain Bridge submissions enter quarantine for reconciliation, and extraction persistence is separate from Drive routing. Cross-process claims, business duplicate detection across different documents, native batch reconciliation, and end-to-end recovery remain activation gates. Exactly-once external execution is unverified. [Concurrency verification](docs/CONCURRENCY_VERIFICATION_REPORT.md) · [Failure recovery](docs/FAILURE_RECOVERY_REPORT.md)

## Run locally

From a Python 3.11+ environment:

```powershell
python -m pip install -e ".[drive,evaluation,test]"
python -m pytest -q
python -m uvicorn app.main:app
```

`GET http://127.0.0.1:8000/health` returns `{"status":"ok"}`. The local tests require no credentials or external services.

The public Dockerfile serves the branding pages on port `8000` with no integration credentials or scheduler. Keep Bridge keys and OAuth files in ignored local paths or private runtime configuration. [Coolify deployment guide](docs/COOLIFY_DEPLOYMENT_GUIDE.md) · [Credential setup](docs/CREDENTIAL_SETUP_GUIDE.md)

## Evaluation data

The invoices and suppliers are fictional. The public checkout includes 13 practice cases. Seven held-out cases are retained privately for final evaluation, including their source data and expected answers. To regenerate the available fixtures, run `python -m evaluation.generate`. Local integrity checks assess fixtures and software behavior. The first live PDF test is pending approval.

Practice cases are intended for native Bridge evaluation and optimisation after the task schema and multimodal support are confirmed. Held-out cases are reserved for final evaluation without tuning on them. No live accuracy, latency, or cost measurements have been published.

## Technical documentation

- [Project specification](docs/PROJECT_SPEC.md)
- [Bridge integration findings](docs/BRIDGE_INTEGRATION_FINDINGS.md) and [contract verification](docs/BRIDGE_CONTRACT_VERIFICATION.md)
- [Foundation report](docs/FOUNDATION_REPORT.md), [dataset generation](docs/DATASET_GENERATION_REPORT.md), and [dataset verification](docs/DATASET_VERIFICATION_REPORT.md)
- [Console checklist](docs/BRIDGE_CONSOLE_VERIFICATION_CHECKLIST.md) and [planned single-PDF smoke test](docs/SMOKE_TEST_PLAN.md)
- [Bridge adapter report](docs/BRIDGE_API_IMPLEMENTATION_REPORT.md), [Drive integration guide](docs/GOOGLE_DRIVE_INTEGRATION_GUIDE.md), and [credential setup](docs/CREDENTIAL_SETUP_GUIDE.md)
- [Drive OAuth preparation and verification status](docs/DRIVE_INTEGRATION_VERIFICATION_REPORT.md)
- [Public branding and Coolify preparation](docs/GOOGLE_OAUTH_BRANDING_REPORT.md)

Licensed under the [MIT License](LICENSE). This independent project has no affiliation with or endorsement from Bridge by Wekoya.
