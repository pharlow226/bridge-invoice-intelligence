# Changelog

## Unreleased

### 2026-12-05

- Documented the shared Drive intake boundary for direct uploads and planned Gmail attachments. Updated the public site, data disclosures, and implementation status without enabling Gmail or scheduled jobs.
- Verified live Drive token refresh, stable IDs for seven workflow folders, and a synthetic PDF upload, download, and move. Added a local locked folder journal with recoverable reserved Drive IDs. The full local suite passed 65 tests.
- Prepared a local Google Drive offline OAuth helper and added mock-tested checks before downloading or moving files outside the configured project workflow. Consent and live verification remain pending.

- Added SQLite invoice identity, atomic claims, stale-worker fencing, submission quarantine, and separate extraction and routing states.
- Verified 61 local tests, including 100 duplicate sightings across 10 threads with one mocked inference request and one stored extraction.
- Prepared the public Coolify configuration and non-root `/data` directory. Verified credential-free startup from the packaged wheel. The Docker build and live deployment remain pending.

- Added a FastAPI health route and a mocked document handoff that preserves original bytes.
- Generated and locally verified 20 synthetic invoice cases, with 13 practice cases available for release and seven reserved for final evaluation.
- Documented Bridge contract findings, local verification evidence, and the planned single-PDF smoke test.
- Added the MIT license and organised the public technical documentation.
- Added synchronous Bridge and Google Drive adapters with mocked integration tests and a single-PDF smoke command gated by explicit approval.
