# Bridge Invoice Intelligence

Bridge Invoice Intelligence is an independent demonstration for processing supplier invoices in inconsistent formats. The design uses Bridge by Wekoya for document inference and classification, then Python for deterministic financial checks and human review routing.

**Planned public website** [bridge.faloyesamuel.com](https://bridge.faloyesamuel.com).

The current implementation includes local branding pages, a health endpoint, a reproducible synthetic practice dataset, and Bridge and Google Drive adapters exercised with mocked transports. Live PDF inference, live Drive verification, native evaluation and optimisation, financial validation, and deployment remain pending. See the [implementation tracker](docs/IMPLEMENTATION_TRACKER.md).

## Architecture

Finance staff place original invoices in a dedicated Google Drive inbox. The planned Python workflow discovers PDFs and JPEGs, passes unchanged document bytes to Bridge for structured extraction, and checks the returned printed values using Decimal arithmetic before routing exceptions for human review. SQLite is planned for durable processing state and audit records. Bridge is the sole inference provider. This workflow has no payment execution path. [Architecture and decisions](docs/ARCHITECTURE.md)

## Run locally

From a Python 3.11+ environment:

```powershell
python -m pip install -e ".[drive,evaluation,test]"
python -m pytest -q
python -m uvicorn app.main:app
```

`GET http://127.0.0.1:8000/health` returns `{"status":"ok"}`. The local tests require no credentials or external services.

## Evaluation data

The invoices and suppliers are fictional. The public checkout includes 13 practice cases. Seven held-out cases are retained privately for final evaluation, including their source data and expected answers. To regenerate the available fixtures, run `python -m evaluation.generate`. Local integrity checks assess fixtures and software behavior. The first live PDF test is pending approval.

Practice cases are intended for native Bridge evaluation and optimisation after the task schema and multimodal support are confirmed. Held-out cases are reserved for final evaluation without tuning on them. No live accuracy, latency, or cost measurements have been published.

## Technical documentation

- [Project specification](docs/PROJECT_SPEC.md)
- [Bridge integration findings](docs/BRIDGE_INTEGRATION_FINDINGS.md) and [contract verification](docs/BRIDGE_CONTRACT_VERIFICATION.md)
- [Foundation report](docs/FOUNDATION_REPORT.md), [dataset generation](docs/DATASET_GENERATION_REPORT.md), and [dataset verification](docs/DATASET_VERIFICATION_REPORT.md)
- [Console checklist](docs/BRIDGE_CONSOLE_VERIFICATION_CHECKLIST.md) and [planned single-PDF smoke test](docs/SMOKE_TEST_PLAN.md)
- [Bridge adapter report](docs/BRIDGE_API_IMPLEMENTATION_REPORT.md), [Drive integration guide](docs/GOOGLE_DRIVE_INTEGRATION_GUIDE.md), and [credential setup](docs/CREDENTIAL_SETUP_GUIDE.md)
- [Public branding and Coolify preparation](docs/GOOGLE_OAUTH_BRANDING_REPORT.md)

Licensed under the [MIT License](LICENSE). This independent project has no affiliation with or endorsement from Bridge by Wekoya.
