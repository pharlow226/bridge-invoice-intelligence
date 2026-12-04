# Initial foundation

4 December 2026

The local foundation exposes a FastAPI process health endpoint and tests an injected Drive-to-Bridge handoff. The handoff forwards original bytes and returns the extractor's printed fields as received. The HTTP app exposes only health. It requires no credentials or external services for the tests.

## Confirmed requirements

Bridge is the sole inference provider. Evaluation and optimisation belong in Bridge. Python owns financial checks using Decimal, preserves printed strings alongside normalized values, and routes discrepancies for human review. The planned integration uses Google Drive, SQLite, and a single scheduler in Africa/Lagos. Payment execution is outside scope.

## Files created or updated

| File | Purpose |
| --- | --- |
| `app/__init__.py`, `app/main.py` | Application package and health endpoint |
| `app/extraction.py` | Injectable Drive reader and Bridge extractor interfaces and handoff |
| `tests/test_foundation.py` | In-process health test and mock extraction success and failure tests |
| `pyproject.toml` | Runtime and test dependencies |
| `.env.example`, `.gitignore` | Future integration settings and local secret and private artifact exclusions |
| `evaluation/manifest.csv`, `evaluation/GENERATOR_PLAN.md` | Planned fixtures and verification workflow |
| `IMPLEMENTATION_TRACKER.md`, `FOUNDATION_REPORT.md` | Foundation status and evidence |

## Verification

| Command | Actual result |
| --- | --- |
| `git status --short` before setup | Failed with “not a git repository”, which established that local initialization was needed |
| `git init -b main` | Initialized an empty local repository |
| `python -m pytest -q` | 4 passed in 1.42s using Python 3.12.1 and pytest 9.1.1 |
| `Import-Csv evaluation/manifest.csv` with grouping and unique-ID check | 20 unique cases. Slice counts were 5 digital PDFs, 5 simulated scans, 4 simulated photos, 3 complex, and 3 missing-information cases. Split was 13 practice and 7 held out |
| `git check-ignore -v -- INTERVIEW_PREPARATION.md BRIDGE_MASTER_CONTEXT.md Bridge_Project_Documentation.zip "Bridge company.docx" .env credentials/service-account.json data/invoices.db` | Matched an ignore rule for each path |
| `git status --short --untracked-files=all` | Listed the public planning and foundation files. Private material was absent |

Tests ran against the installed local dependencies. A fresh environment can use `python -m pip install -e ".[test]"` followed by `python -m pytest -q`. Start the local app with `python -m uvicorn app.main:app` and check `GET /health`.

## Integration stages and gates

1. **Foundation.** Local health and mocked integration checks passed. Review the dataset plan before generating fixtures.
2. **Verify contracts and prepare fixtures.** Recheck the saved Bridge task settings and category list, verify document support and nullable and nested output behavior, and validate synthetic expected answers against rendered documents. Request approval before any billable smoke call. Record the actual response shape and available cost metadata.
3. **Drive and financial validation.** Test idempotent folder setup and discovery, unchanged originals, strict JSON, Decimal arithmetic, review routing, and duplicate handling. Verify Drive authorization with an approved test folder.
4. **Native Bridge evaluation and optimisation.** Verify import formats and scoring behavior, estimate spend, obtain approval, and record observed held-out metrics. Confirm batch support for PDFs and Live Names, response correlation, partial failures, rate limits, and actual billing metadata before implementing remote batch orchestration.
5. **Persistence and operations.** Test atomic claims, restart recovery, ambiguous timeouts, retries, Drive move reconciliation, overlapping schedules, backup and restore, and the protected manual demo. Deploy on Coolify only after approval.

## Dependencies and credentials

Later integration work needs a Bridge API key, a verified base URL and supported model or approved Live Name, plus an authorized Google Drive identity and root folder. Confirm Drive ownership or shared-drive access before selecting a service account or OAuth. Keep credential files in a private location and supply their path through the environment. A later stage needs the OpenAI-compatible SDK, Google Drive client, APScheduler, a synthetic fixture renderer, and a persistent SQLite volume. Coolify access is required for deployment.

The recommended next stage is to verify the saved Bridge task contract and prepare synthetic fixtures, then request approval for a single PDF smoke call if it is billable. The pilot import recorded in the integration findings establishes import support for that example. Actual inference, model performance, and spend remain unverified.
