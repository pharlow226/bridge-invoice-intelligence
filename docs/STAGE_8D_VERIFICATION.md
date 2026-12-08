# Stage 8D final local acceptance

8 December 2026. Baseline `00cf29a`.

## Verification

- The existing **161 tests** passed after the instrumentation and before adding the new cases. The final full suite passed **164 tests in 113.63 seconds** using `python -m pytest -q` with the existing offline OAuth dependency directory on `PYTHONPATH`.
- Tests exercised scheduled completion and failure, a manual scan with scheduling disabled, zero discoveries, duplicate encounters, skipped and review attachments, repeated IDs, interrupted recovery, concurrent observations, administrator scoping, denial to reviewers and anonymous requests, telemetry expiry, and initialization over an existing operator database. The mock Drive workflows still asserted the existing routed outcome, and the Gmail fixtures asserted the existing transfer and duplicate decisions.
- `node --check` passed on the final extracted portal script. Local Chromium checked administrator and reviewer overviews at 360, 390, 768, 1024, 1280, 1440 and 1920 px. It exercised independent views, scoped analytics and expenditure, authorized PDF preview, historical replay, live local execution events and reconnect, and durable Gmail and Drive scan tabs. Gmail capture includes expanded scan details and redacted skipped attachment observations. Both legacy and durable APIs retain separate coverage. The sanitized ZIP has **79 screenshots** and one index. Browser captures use saved synthetic invoices and mocked scan observations. The local acceptance made zero additional Bridge requests and zero live Gmail or Drive operations.
- The [expenditure audit](STAGE_8D_EXPENDITURE_RECONCILIATION.md) followed exact request IDs privately across saved records. It found different isolated database coverage behind ₦3.19 and ₦3.41. The three distinct historical direct receipts total ₦4.86, with a separate ₦0.87 batch estimate and unavailable actual batch charge. No ledger records or billing calculations changed.

## Migration and backend preservation

The operator database gains `intake_scans`, `intake_attachment_observations` and `intake_scan_scope` through idempotent create statements. Attachment observations cascade on scan deletion. No new database or service is necessary. The migration test preserved the existing legacy operator row and exercised recovery and cascading cleanup. The worker's existing lock serializes recovery. Telemetry writes fail independently and do not cause an operation to retry.

Diff and baseline checks covered identity, workspace resolution, replay and SSE, processing, invoice repository and schema, native batch, validation, authorization, Google client and portal transfer implementation, invoice retention, billing and deployment configuration. Worker changes add observation around the existing callbacks. Gmail and Drive changes observe existing decisions. Scheduler intervals, eligibility, routing and canonical identity are preserved.

## Changed files

- Runtime and presentation — `app/scan_history.py`, `app/operator_requests.py`, `app/background_worker.py`, `app/gmail_intake.py`, `app/demo_worker.py`, `app/portal.py`, `app/portal.html`, `app/public/index.html`, `app/public/privacy.html`.
- Tests — `tests/test_scan_history.py`, `tests/test_autonomous_acceptance.py`, `tests/test_gmail_filtering.py`.
- Public evidence — README, changelog, architecture, API documentation, implementation tracker, release checklist, deployment runbook, scan design, expenditure audit and this report.
- Ignored materials — private expenditure record map, dossier, interview notes, demo script, walkthrough and synthetic screenshots.

## Remaining deployment prerequisites

Complete visual approval, then separately approve publication and deployment. Docker is unavailable on this local host. Rehearse the operator migration on a consistent shared-volume backup and verify restore and runtime access as UID 10001. Confirm the configured administrator account, mounted credentials, HTTPS, worker lock and heartbeat, hosted usage ledger coverage, and scan recovery and retention on the intended volume. Verify hosted scheduling and browser and assistive-technology acceptance only after the applicable approval. Hosted scan history starts when the instrumented worker first records activity against the approved workspace. Historical scan details cannot be backfilled from missing records.

## Stage 8D visual addendum

The accepted design remains. Wekoya Processing Cost refers to actual charges reported in naira. Estimated Processing Cost, Tokens Consumed and Awaiting Cost Confirmation derive from the same fields as before. Missing channel usage displays unavailable, and a zero processed count displays No processed invoices. Reliable dates use a readable shared format and original extracted values remain in technical evidence. The plain-language timeline labels earlier waiting states as historical. The technical events and their delivery remain unchanged. Batch Processing is in the Processing group and the review index lists the dedicated Duplicate Activity view.

The addendum's full regression suite passed 164 tests in 139.73 seconds. The refreshed Chromium review captured 79 screenshots and verified the scoped Wekoya cost label, grouped token count, absent Gmail ledger rows, zero processed reviewer state and historical queue label during local live playback. The final archive contains only screenshots and its updated index.
