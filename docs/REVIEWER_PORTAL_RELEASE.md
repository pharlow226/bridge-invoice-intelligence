# Reviewer portal and release controls

## Stage 9B.9B hosted visual acceptance — closed 13 December 2026

Authenticated Reviewer screenshots were captured locally at 390, 768 and 1440 px. The overview, empty active-invoice state, scoped expenditure, analytics and Under the Hood views rendered without sampled page-level horizontal overflow. The overview/expenditure panels show zero active invoices and two expired invoices, with historical expenditure preserved. A targeted 390 px follow-up verified authenticated `GET /portal/executions/history` returned 200 and settled to “No matching records are available,” the expected empty state. The 401 was the protected `/portal/state` bootstrap before sign-in. The 404 was Chromium's automatic `/favicon.ico` request; the missing tab icon is cosmetic and does not affect portal functionality, authentication, retention or financial behavior. No post-authentication 401, other 404, or page-level JavaScript exception was observed. Sanitized screenshots and the redacted response report remain in ignored private evidence at `data/interview/stage9b9b-visual/`. The visual gate is closed with the favicon omission recorded as nonblocking; no app code changed.

> **Historical stage note (10 December 2026):** This document preserves Stage 6B local verification (102 tests) and initial reviewer scope freeze. Authenticated administrator and reviewer portals, isolated reviewer Drive storage, protected downloads, and continuous inference are now deployed and production-verified (`1e29aa3`), and per-workspace reviewer expenditure limits (`₦35`/`₦350`/`₦7` reserve) plus global safeguards are locally verified awaiting rollout. See [Capability Matrix](CAPABILITY_MATRIX.md), [Portal Runtime and Billing](PORTAL_RUNTIME_AND_BILLING.md), and [Global Expenditure Safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md).

## Stage 6B local verification

The separate portal process adds a **Try Live Demo** link to the homepage it serves. The existing production entry point remains unchanged. The local portal supports provisioned administrators and reviewers, scrypt password hashes, opaque server-side sessions, eight-hour default expiration, login throttling, same-origin writes and CSRF checks. Each account provisions a separate local workspace directory and SQLite database. The session selects the workspace for uploads, invoice data, original PDF downloads and reports. There is no self-registration.

The portal accepts up to three PDFs of up to 5 MB and five pages each. It bounds the request body, checks the actual PDF content in a time-limited subprocess, and uses generated identifiers. PDF downloads are attachments. The synthetic sample and uploads enter the Stage 6A queue and retain provenance. The dashboard displays persisted queue counts, filtered and paginated invoices, stored details when available and CSV reports. Reviewer accounts cannot open the administrator operations page.

The portal queues work. The separate worker has locally tested integration, heartbeat and cleanup paths awaiting external verification. The current settings screen reports the local runtime's unavailable integrations instead of inventing healthy indicators.

The full suite reported **102 passed in 22.54 seconds**. Portal tests exercised wrong-origin and CSRF rejection, throttling, session expiry, Secure cookies over HTTPS, cross-workspace document and CSV isolation, duplicate upload, and PDF limits. Headless Chromium passed login, synthetic sample intake, queue display, and logout at 390, 768, and 1440 CSS pixels.

## Start locally

```powershell
Set-Location 'C:\Users\hp\Desktop\bridge-invoice-intelligence'
python -m pip install -e '.[portal]'
python -m app.portal --provision reviewer --email demo@faloyesamuel.com
python -m app.portal
```

Enter a securely generated local password at the private prompt. Open http://127.0.0.1:8766 and choose **Try Live Demo**. To provision a separate local administrator, use the same provision command with `--provision admin` and a different email. No application or demo account was provisioned on Coolify.

## Approved scope and document limits

| Reviewer limit | Initial value |
| --- | --- |
| Documents per upload | 3 |
| Documents per account per day | 5 |
| Maximum PDF size and pages | 5 MB and 5 pages |
| Concurrent reviewer inference | 1 |
| Reviewer document retention | 24 hours |


The administrator owns integration configuration and operational controls. The reviewer sees only their workspace, including its allowable uploads, reports and eventual batch progress. The future admin-only operations page must derive connection and scheduler statuses, worker heartbeat, discovery, execution history, queue depth, batch progress, recovery and expenditure from actual runtime evidence. Credentials stay outside the UI for both roles. Verify reviewer isolation and cleanup safety before deployment approval.

The [runtime and billing contract](PORTAL_RUNTIME_AND_BILLING.md) records the current implementation of daily document and active-job reservations, the kill switch and expenditure views.

See [release integration verification](RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.
