# Stage 8C local verification

8 December 2026. Stage 8B baseline `fb49df9`.

## Pre-implementation audit

Reviewed the project rules and specification, Bridge integration findings, implementation tracker, Stage 8A verification, Stage 8B visual acceptance, reviewer workspace, dashboard metrics and live monitor. Inspected the workspace and operator repositories, SQLite schema and indexes, portal identity, trace authorization and reviewer retention, operator requests, usage ledger, scheduled worker status and Gmail and Drive trace writers. The baseline run passed 156 tests in 71.83 seconds.

| Classification | Evidence |
| --- | --- |
| Existing API | Workspace state counts, scoped invoice-level trace replay and streaming, admin ledger, reviewer allowance, worker snapshot and recent operations. |
| Existing persisted data with limited prior exposure | Canonical destination and extraction, original source, duplicate event provenance, active states, scoped usage rows and stored execution histories. Stage 8C exposes these through authorized queries. |
| Partial recording | Scheduled scan observations, most recent worker scan snapshot and recorded attachment skips. Some internal Drive handoffs appear as duplicate sightings because the original event vocabulary uses the same duplicate reason. |
| Unavailable or requires further approval | Full historical scan completion and counts, unrecorded attachment decisions, indexes or schema changes, hosted production acceptance. New recording requires approval. |

## Verification

- Baseline command and regression command were `python -m pytest -q`, with the existing `.venv/stage4a` local OAuth dependency on `PYTHONPATH`. The final full suite passed **161 tests in 90.98 seconds**. The five added tests cover exact Decimal values, more than one invoice page, final outcomes, Gmail-to-Drive attribution, duplicates, ledger charge and estimate distinctions, scoped history and replay, retention, partial scan coverage, and a concurrent WAL reader during a write.
- The first targeted fixture run returned two failures because two test workspace directories had not been created. Creating those directories in the tests resolved both. The final targeted run passed all five analytics tests in 7.59 seconds.
- `node --check` passed for extracted browser JavaScript. Local Chromium used copied synthetic data and isolated queued, failed and event fixtures. Both overview layouts were checked at 360, 390, 768, 1024, 1280, 1440 and 1920 px. Screenshots cover administrator and reviewer dashboards, intake, duplicates, expenditure, execution history, live monitor and public pages. Browser checks exercised protected PDF retrieval, SSE, replay and reconnect. The synthetic ledger rows used in the isolated reviewer capture are linked to its local test account workspace.
- The saved Stage 8B comparison was reproduced: **₦3.19** is the administrator workspace job sum, and **₦3.41** is the all-role reported ledger total (**₦1.74 administrator** plus **₦1.67 reviewer**). The two recorded job amounts are ₦1.45 and ₦1.74. The ledger comparison contains a separate reviewer amount and uses the copied usage database, so the difference reflects different source records and scope. Neither value comes from current-page pagination, and billing calculations remain unchanged.
- Browser fixtures made zero Bridge inference requests and zero live Google operations. The verified review archive contains 78 PNG screenshots and a Markdown index only.

## Preservation audit

The new analytics reader opens existing databases read-only. New routes use existing authorization. Baseline comparisons checked portal identity and workspace resolution, trace replay and SSE, upload and operator actions, and ledger schema and writes. Extraction, validation, interpretation, canonical identity, deduplication, routing, worker, scheduler, batch, quota, retention and deployment code remain at the baseline. The API contract records query scope and historical limits.

The follow-up full run encountered a pre-existing timing race in the proxy expiry test. The test now anchors its simulated clock to the persisted invoice timestamp before advancing beyond the cutoff. Production retention semantics are unchanged.

Runtime files are `app/portal_analytics.py`, `app/portal.py`, `app/usage_ledger.py`, `app/portal.html` and `app/public/index.html`. Regression coverage is in `tests/test_portal_analytics.py` and `tests/test_reviewer_drive_storage.py`. Public documentation includes README, changelog, architecture, metric availability, implementation tracker, release acceptance, the Stage 8C API contract and this report. The ignored dossier, interview notes, demo script and technical walkthrough were synchronized.

The [API contract](STAGE_8C_ANALYTICS_API.md) defines the remaining coverage limits and the additive proposal for future recording. Stop at consolidated Stage 8C acceptance. Publication, deployment, new recording and hosted verification remain approval-gated.
