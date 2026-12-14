# Changelog

## 2026-12-14 — Under the Hood live execution inspector (local candidate)

- Fixed the empty default inspector view: opening Under the Hood now follows the latest persisted operation or active job and preserves completed activity. Removed the execution-view and execution selectors.
- Extended operation event reads from each `trigger_id` sighting through the linked job's recorded terminal event. SSE and polling stay active after discovery until all linked jobs finish. Added visible recorded scan, financial-admission, expenditure, and operation lifecycle stages; no fabricated progress or estimated charge is added.
- Focused regression: **22 passed in 25.22s** across repository, portal presentation, inspector and operator triggers. Authenticated local Chromium with mocked events showed two correlated Drive job timelines, a completed scan with two jobs still processing, and ledger-backed mock totals (1 attempt, 1,159 tokens, ₦1.74); 390/768/1440 px checks had no horizontal overflow. No Bridge request was made; hosted verification is pending.

## 2026-12-14 — Final rehearsal evidence and local release review

- Operator-provided hosted results for release `791ddea6fb6d108b177258f96911be57cc31da56`: production health and both Bridge containers were reported healthy on the exact release; the corrected CSV was reported consistent against 10 Administrator invoices. The correction's hosted status comes from supplied operator evidence, not a new query in this local review.
- Operator-provided invoice rehearsal: Gmail 3 unique documents (3,967 tokens, ₦5.71); Drive Cendrix/Solberg/Orvellan 3 unique extractions (4,093 tokens, ₦6.21); three matching manual uploads were duplicates with zero additional inference, tokens or charge. Cendrix passed four checks, Solberg passed five with PDF-verified ₦2,000 post-tax discount, and Orvellan retained the ₦2,000 total discrepancy; all three synthetic documents routed to Human Review.
- Operator-provided final ledger and Wekoya screenshots: platform 15 attempts / 18,144 tokens / ₦25.31 (Admin ₦22.11; Reviewer ₦3.20), all priced with no active reservations or uncertain holds; Wekoya ₦1,955.66 credit, ₦44.34 30-day expenditure and 21 requests. Duplicate uploads left these figures unchanged. The provider snapshot refreshed at 08:15:11 WAT after a prior 07:59:32 snapshot; evidence supports delayed refresh, not a persistent refresh defect.
- Full local regression rerun with `.venv/stage4a`, `PYTHONPATH=.venv/stage4a`, and test-only `SOURCE_COMMIT=791ddea6fb6d108b177258f96911be57cc31da56`: **344 passed in 162.86s**. No provider calls or hosted mutations. Changes remain a local candidate; no push or deployment was performed.

## 2026-12-14 — CSV recommended action correction (local candidate)

- Corrected the Administrator and Reviewer CSV `Required next action` field to use the same persisted invoice interpretation and merged evidence supplements as the dashboard detail view, rather than repeating `Reason for review`.
- Replayed the candidate export against a copy of the ignored isolated six-database production snapshot: all 10 CSV records matched the Administrator state inventory, all 10 review reasons matched, and all 10 recommended actions matched their dashboard details; the columns remained distinct for 10/10 records. Local endpoint response was HTTP 200 with `text/csv` and the attachment header. The snapshot checkpoint says it predates the later historical correction; this check did not repeat or alter that correction.
- Full regression with the existing ignored `.venv/stage4a` dependency directory and test-only `SOURCE_COMMIT=9f72908a20afc9f3ba958d745bb8f4f36d5b27dc`: **342 passed in 171.93s**. Python compilation and `git diff --check` passed. No provider requests or production writes occurred. Hosted endpoint verification remains pending; the candidate is not deployed.

## 2026-12-13 — Channel policy notices and responsive acceptance follow-up

- Added Gmail and Google Drive scan-control safety notices, shown only when the authenticated Administrator operations response reports the active synthetic policy as `review`. The notice explains that verified synthetic documents route to Human Review despite passing financial checks and that validation does not authorize payment. The API exposes only the policy enum, no allowlist values or credentials.
- Added regression coverage for `review` and `allow_demo` policy reporting and notice gating. Full combined suite after this change passed **342 tests in 168.08s** with test-only `SOURCE_COMMIT` set to the accepted base revision.
- Authenticated isolated Chromium verified 44 views at 390/768/1440 px, including manual upload, Gmail and Drive notices. The nested channel links were navigated with keyboard Tab/Enter. No horizontal document overflow or unexpected browser errors; CSV consistency passed; zero provider calls. This is local verification, not hosted production browser evidence.
- The production snapshot audit, expenditure baseline and isolated Kestrel 10% pre-tax discount plan remain unchanged. The plan was not applied. No production write, paid request, push, deployment or Coolify change occurred.

## 2026-12-13 — Combined candidate release gates

- Updated the historical dry-run planner to propose a SHA-256-bound verified PDF discount supplement for a version 2 extraction only when its existing discount check is uncheckable and the extracted discount amount, type, application and rate agree with the original PDF. Financial discrepancies and conflicts remain uncorrected. Regression coverage verifies the explicit 10% pre-tax sample; the original extraction remains unchanged.
- Fresh production evidence was read through the authorized scoped SSH path. The isolated six-database snapshot passed integrity and foreign-key checks; the recorded baseline was 12 inference attempts, 14,051 tokens and ₦19.10. The hash-bound 12-record dry-run plan proposes no routing changes, makes zero Bridge requests, preserves two expired Reviewer tombstones and leaves all live records unchanged. Its detailed plan remains private.
- Earlier combined suite before the channel-notice change: **340 passed in 168.32s**, including the version 2 historical discount-plan regression. The latest suite after the notice change passed 342 tests in 168.08s. The initial run without this test-only identity had 338 passed and one environment-only failure; the targeted test and complete rerun passed after supplying the existing full commit hash.
- Authenticated local Chromium verification completed 35 Administrator, Reviewer and public-home views at 390/768/1440 px: zero horizontal document overflow, no unexpected browser errors, CSV consistency passed and zero provider calls. Gmail and Drive scan controls still lack synthetic-policy notices; release acceptance remains blocked.
- No production revalidation was applied; no live inference, commit, push, deployment or Coolify change occurred.

## 2026-12-13 — Human Review communication follow-up (local candidate)

- Separated processing status, financial validation, document classification, saved review findings, and next actions in invoice interpretation. Verified synthetic invoices can explain passed arithmetic plus policy-required Human Review; mixed cases retain each recorded genuine reason.
- Added a concise synthetic/demo safety note to manual uploads and contextual review reasons in inventory rows, invoice details, Under the Hood summaries, and CSV exports. Administrator and Reviewer explanations derive from persisted workspace-scoped evidence; absent classification remains Unknown.
- Regression verification: `python -m py_compile app/invoice_interpretation.py app/portal_analytics.py app/portal.py tests/test_portal_analytics.py` passed; `python -m pytest tests/test_invoice_interpretation.py tests/test_portal_analytics.py -q` passed (**15 passed in 16.40s**); `python -m pytest tests/test_financial_reliability.py -q` passed (**29 passed in 28.55s**); `git diff --check` found no whitespace errors (only existing line-ending warnings).
- No policy/routing changes, historical revalidation writes, provider calls, deployment, or push. Full regression and updated authenticated responsive screenshots remain pending release approval. No configured local browser harness was found in this checkout; prior screenshots predate this candidate.

## 2026-12-13 — local candidate: live PDF discount evidence and scoped Admin synthetic demo

- Reused the deterministic PDF discount parser in shared direct and native-batch processing. Explicit percentage rates, fixed amounts and pre-/post-tax placement are persisted as separate hash-bound source supplements; original Bridge extraction and receipts are preserved. Ambiguous/conflicting evidence remains uncheckable and reviewable.
- Added a worker-only optional SHA-256 allowlist for exact synthetic fixture bytes in authenticated Administrator processing. Default synthetic policy remains `review`; Not Payable, financial discrepancies, missing/ambiguous fields and conflicting evidence retain Human Review precedence. Synthetic status stays visible, and Processed is explicitly not payment authorization.
- Explicit “Synthetic development fixture” markings are now recognized by the deterministic source classifier. Synthetic fixture expected outcomes were updated to reflect the unchanged safe default policy.
- Updated the public homepage source to state the deployed/local boundary and payment-authorization limitation; local Playwright layout checks at 390, 768 and 1440 px showed no horizontal overflow. No site deployment or push occurred.
- Focused integration/financial/policy/UI tests: **69 passed**; focused fixture/Drive recovery rerun: **8 passed**; final full suite with existing `.venv/stage4a`: **336 passed in 248.60s**. Direct and native batch tests use mocked provider responses only.
- Local only. No provider request, reservation, production write/revalidation, environment update, deployment, GitHub push or Coolify change. Production remains PROMPT_V2; the three Gmail rehearsal records and Kestrel outcome are unchanged pending a separate approved nonbillable revalidation plan.

## 2026-12-13 — Stage 9C.2A guarded direct compatibility runner (local; not deployed)

- Added a private worker CLI command for a single direct V3 call using the hash-allowlisted synthetic Zaveli fixture. The command binds a per-run V3 prompt/model, configures a one-request ₦10 Bridge guest key, checks the returned restriction fields before sending the PDF, and uses a no-retry HTTP transport.
- Added a durable global inference gate in the existing usage ledger. Normal direct and native-batch checks/reservations are blocked atomically while the operator run is active. Existing usage reservation, settlement, validation, audit, quarantine and recovery paths are reused; the test attempt is linked to a compatibility run and uses an isolated job database.
- Added one-shot stage identity, provider request identity, guest-key revocation evidence, safe pre-dispatch recovery, and fail-closed uncertain billing recovery. No native batch dispatch path was added. Normal worker prompt stays `PROMPT_V2`.
- Mocked tests: **74 focused tests passed**. Full regression with the existing `.venv/stage4a` environment: **329 passed in 157.60s**. Initial system-Python run had 326 passed / 2 failed because `google_auth_oauthlib` was unavailable; no dependency was installed. Local-only changes; no key creation, paid inference, reservation, production write, environment modification, push or deployment.
- Limitation: these mocks verify request configuration and application behavior only. They do not verify Bridge guest-key enforcement, single-request overshoot, actual tokenization, or actual charges. Stage 9C.2B must remain blocked until the provider-side ₦10 cap is verified as sufficient for the specific request. The ₦20 total authorization remains unchanged; ₦10 direct allocation is not spent and ₦10 remains unallocated for batch investigation.

## 2026-12-13 — Stage 9B.9B post-correction visual acceptance

- Captured 50 sanitized Administrator and Reviewer Playwright screenshots across 390, 768 and 1440 px. Sampled page-level overflow checks passed.
- Administrator details visually showed the corrected Zaveli components, retained Tavren discrepancy, Revalo discount and Ilavon missing-tax state; Rivermark displayed Needs review. Reviewer overview and expenditure showed zero active and two expired invoices with historical usage preserved.
- A targeted 390 px follow-up waited for the authenticated Reviewer execution-history endpoint, which returned 200 and rendered the expected empty state. The 401 was the protected `/portal/state` pre-authentication probe; the 404 was Chromium's missing `/favicon.ico` request, a cosmetic tab-icon issue with no portal impact. Stage 9B visual acceptance is closed with that nonblocking issue recorded. No application code or production configuration changed; `PROMPT_V2` remains active.
- Prepared, but did not execute, the Stage 9C plan for one direct and one one-item native batch V3 compatibility call on a synthetic multi-tax PDF. Current rate estimate is about ₦9.42 total based on historical token use; it is not a hard ceiling. Explicit spend authorization, reservation/balance preflight, receipt settlement and stop conditions are required before any paid request.

## 2026-12-13 — Stage 9C.1 controlled V3 preflight (blocked before dispatch)

- Verified the one-page synthetic Zaveli fixture hash and expected source evidence; read-only production checks confirmed healthy web/worker, ten healthy scheduled tasks, zero restarts, no queued jobs or open ledger commitments, unchanged ₦13.39 / 9 attempts / 10,084 tokens, and `PROMPT_V2` active. Bridge wallet, usage and model-list GETs succeeded; the model is available and spendable balance was ₦1,967.58.
- Recomputed exposure from published rates and the model's 1,048,576-token context with the current 1,500 output-token cap: approximately ₦500.12 maximum direct plus ₦250.06 maximum one-item batch at half price. This documented-context bound is not controlled by an input-token parameter; the configured ₦7 reservation is not a provider cap, and the ₦100 global daily limit does not cover it. The proposed ₦20 combined ceiling could not be established as safe.
- No inference POST, reservation, production record, application/runtime change, retry, deployment, push or Coolify change occurred. Live V3 compatibility remains unverified; no guarded Stage 9C V3 selector exists while `PROMPT_V2` remains the production prompt. See [Bridge contract verification](docs/BRIDGE_CONTRACT_VERIFICATION.md).

## 2026-12-13 — Stage 9C.1A provider exposure and guarded-path investigation

- Corrected the interpretation of the ₦750.18 full-context calculation: it is a gross model-capacity scenario, not a cost estimate for the 2,247-byte synthetic fixture. The local V3 request body is 5,859 bytes and sends a 2,518-character prompt plus PDF with `max_tokens=1500`; the V3 schema is locally validated and not sent. No official pre-inference PDF token counter or chat cost estimator was found.
- Verified current Bridge docs for provider limits: guest-key `max_spend` can cap direct chat, but the guest-key API refuses batch use. Key/app monthly limits and native batch output-token holds are not documented as a full PDF input-plus-output cap. The ₦20 pair ceiling remains unestablished; no requests or reservations were made.
- Inspected the worker and ledger: normal worker prompt remains `PROMPT_V2`; no operator-only V3 runner exists. Existing ₦7 atomic holds, batch intent, settlement and quarantine are reusable but do not establish a price ceiling or hold a global gate across the direct-to-batch gap. Recommended a worker-only, hash-allowlisted V3 runner with a durable global admission gate and provider-confirmed batch exposure cap. Design only; no code/runtime/environment change, inference, push or deployment. See [Bridge contract verification](docs/BRIDGE_CONTRACT_VERIFICATION.md).

## 2026-12-13 — Stage 9B.9 production historical correction

- Applied the exact digest-approved schema v2 / validation v3 historical plan after live input checks and a fresh restricted WAL-safe backup.
- Updated seven eligible Administrator records and recorded seven V3 history rows and seven verified evidence supplements; preserved all seven V2 history rows and the existing Revalo discount supplement. Two expired Reviewer tombstones remained excluded and unchanged.
- Changed Rivermark's internal route to Human Review. All seven Administrator records now require Human Review; no Google Drive file was moved.
- The exact plan replay returned already_current with no duplicate writes. Six production databases passed integrity and foreign-key checks. Usage remains nine settled attempts, 10,084 tokens and ₦13.39; zero provider requests and ₦0.00 additional inference.
- Financial outcomes are source-supported: Zaveli reconciles with ₦0 discrepancy; Tavren's genuine ₦1,500 tax discrepancy remains; Revalo's ₦6,000 discount and ₦0 discrepancy remain; Ilavon's missing-tax checks remain uncheckable.
- PROMPT_V2 remains active. Authenticated hosted UI checks were not completed in this production-correction pass; Stage 9B.9B subsequently completed post-correction visual acceptance. Live V3 provider compatibility remains unverified.

## 2026-12-13 — Stage 9B.9A closeout

- Reconciled only Rivermark through the existing `DriveClient.move` helper after live identity, route, parent, destination, content hash and permission preflight. Verified unchanged file identity/bytes/size/MD5/permissions, idempotent replay, and persisted routing start/completion events. No processing pipeline or inference ran.
- Authenticated hosted API checks passed for both roles, financial interpretations, seven Human Review invoices, six payment restrictions, CSV consistency, trace history, expenditure, Reviewer isolation and retention. Fresh runtime checks passed for both services, ten scheduled tasks, six database integrity/FK checks, seven V2/V3 histories, nine attempts, 10,084 tokens and ₦13.39. `PROMPT_V2` remains active.
- Responsive authenticated browser screenshots remain open: desktop Chrome was signed out and production containers have no browser runtime. Credentials were not copied into the local browser. No deployment, push, Coolify/environment change, additional inference or other Drive movement occurred; live V3 compatibility remains ahead.

## 2026-12-13 — Stage 9B.8B hosted verification

- Deployed the historical plan-integrity correction and verified both services healthy, the full runtime release identity, ten healthy scheduled tasks, six clean snapshot databases, scoped credential mounts, preserved Reviewer retention and unchanged accounting.
- Reused the accepted **319-test full regression** and **31-test focused suite**; ARM64 web/worker builds, five-minute isolated runtime soak, and isolated dry-run/apply/replay passed before publication.
- The production schema v2 dry-run proposed seven Administrator updates and seven PDF-verified V3 evidence supplements, excluded two expired Reviewer tombstones, and proposed one routing change. It made zero provider requests and incurred ₦0.00 additional inference cost.
- No historical correction was applied. The private approval digest awaits explicit review; `PROMPT_V2` remains active. Live V3 provider compatibility is still unverified.

## 2026-12-12 — Stage 9B production release

- Deployed release `98dcd83815e201dad1d7d9a2999f0e48f0199b7f` to Coolify through the approved GitHub webhook.
- Included source-verifiable synthetic classification and trusted server-designated demo-context enforcement; `PROMPT_V2` remains active.
- Hosted acceptance confirmed healthy web and worker containers, zero restarts/OOM, ten healthy scheduled tasks, six clean SQLite databases, preserved historical accounting and Reviewer expiry records, and no additional paid inference.
- Both authenticated role workspaces and public pages returned successfully. Administrator-only routes remained forbidden to Reviewer sessions. Hosted responsive checks at 390/768/1440 px reported zero horizontal overflow and no unexpected browser errors.
- Scheduled Drive scans naturally exercised the terminal-state short-circuit on an unchanged file; no download was eligible on those observations.
- Historical V3 correction, live V3 provider compatibility and PROMPT_V3 activation remain pending separate authorization.


## Unreleased

### 2026-12-12 · Stage 9B.8A historical plan integrity correction (local candidate; not deployed)

- Corrected historical V3 plan approval binding: schema version 2 includes the complete release commit and a SHA-256 of the exact persisted `extraction_json` UTF-8 representation per workspace/job/document.
- Apply rejects missing, malformed, shortened, changed or incompatible release identities and extraction hashes; it rechecks extraction identity inside each workspace transaction before correction writes. Historical original, current persisted and proposed decisions are represented separately.
- The prior Stage 9B.8 plan remains explicitly rejected; no production correction, provider request, deployment or push occurred. New plan generation for approval must follow candidate deployment and hosted acceptance.
- Verification status: focused tests pass; complete regression, isolated production-snapshot apply/replay, OCI builds/runtime and production readiness remain pending.

### 2026-12-12 · Final corrected candidate runtime acceptance (isolated; not deployed)

- Reproduced with a production-equivalent isolated Compose pair using the exact candidate commands, UID/GID, synthetic read-only auth fixture, Docker healthchecks and worker/web dependency. The previous failed container's logs/state had already been removed, so its specific exit cause is unknown; the earlier harness differed from production by using a read-only root and omitting the auth-file mount. No application defect was established.
- Actual web `/`, `/health`, `/license`, synthetic authentication and authenticated state checks passed. Web and worker remained healthy for **302.3 seconds** with ten advancing worker heartbeat samples, zero restarts, and zero traceback/fatal/critical/exception log markers.
- Isolated snapshot integrity passed **6/6** before and after; nine routed jobs, seven history rows, one discount supplement and nine reported attempts remained unchanged. Internal-only network; external intake/provider operations disabled; no paid requests.
- Final read-only production refresh confirmed `f372530`, healthy web/worker, fresh heartbeat, ten `ok` task statuses, six clean DBs and scoped read-only credential mounts. No deployment, push or production writes.

### 2026-12-12 · Corrected Stage 9B OCI verification refresh (not deployed)

- Re-ran the full regression on exact candidate `f4ace8318d0a18e9837e20d37e10e38b9d31c853`: **308 passed in 162.37s**. The 141 focused tests and 35 responsive views remain previously recorded local evidence for unchanged application/test code.
- Clean Git archive SHA-256 `ac137214eec5c78ebb4a21313f48ab5314434607bcac11fa95be5c73f053de16` matched after transfer. Both OCI image builds passed; isolated network-disabled web root and health returned 200, and worker import/PROMPT_V2 check passed.
- Read-only host inspection found production still on `f372530`, with web and worker healthy at zero restarts. Verified the existing candidate backup manifest and six `ok` SQLite checks; manifest SHA-256 `6f1e9de860df8663009c8b17cb08de02b8010625dcbadfb9a1d3052052d33b7d`.
- Worker heartbeat was fresh, all ten recorded tasks were `ok`, and six live SQLite checks passed. Grouped live state showed nine routed jobs, 12 completed operator requests, one terminal batch, and nine reported attempts. The existing fresh backup's 20 files and three directories were verified root-owned at 0600/0700 with no mismatches. No new backup was required or created. No production changes, paid requests, push, deployment or historical correction occurred. Release approval remains pending.
- Clarification: in-process TestClient web root/health and worker import checks passed, but a separate actual candidate `docker run` health probe did not complete because a test container had exited before probing. Long-running candidate container startup remains unverified; task-created resources were cleaned up.

### 2026-12-12 · Stage 9B safety-critical corrective implementation (local; hosted gates pending)

- Separated verified PDF classification evidence from preserved Bridge observations. Model-only or invalidly bound supplement claims now remain `UNKNOWN`, emit `SYNTHETIC_EVIDENCE_UNVERIFIED`, and route to Human Review.
- `allow_demo` now requires the validated global policy and a server-designated demo reviewer account context. Native batch intent persists that server-derived context for restart-safe settlement; administrator and unrecognized contexts fail closed.
- Updated the isolated historical V3 simulation: Rivermark's verified synthetic PDF is proposed for Human Review in the administrator workspace; original V2 outcome and production correction remain untouched.
- Full regression passed **308 tests in 144.48s** with the existing optional OAuth package path; the focused safety/path group passed **141 tests in 48.65s**. Responsive verification passed 35 views (32 populated portal views plus three public homepage widths) with zero overflow, unexpected browser errors or provider calls. OCI rebuild, refreshed readiness, backup freshness, confidentiality and ten-gate report remain pending for this candidate. No provider requests, push, or deployment.

### 2026-12-11 · OCI Stage 9B pre-push verification (not deployed)

- Built candidate `68911ff` web and worker images from a checksum-verified clean Git archive. Both services passed isolated startup and health checks with no network, production mounts, or production credentials. `/license` content matched the authoritative `LICENSE` after HTML decoding.
- Started both candidate services offline against a task-scoped copy of the verified production snapshot. All six copied databases passed integrity checks; seven V2 revalidation records, one discount supplement, two redacted Reviewer tombstones, and the nine-attempt ledger remained intact.
- Read-only production inspection confirmed healthy web and worker containers on `f372530`, zero restarts, the shared state volume, service-scoped read-only credential mounts, four blank shared sensitive variables, zero pending jobs/batches/operator work or open financial commitments, and healthy scheduled task status. The current ledger reconciled to 10,084 tokens and ₦13.39 (Administrator ₦10.19; Reviewer ₦3.20).
- Created a restricted, WAL-safe production backup with six of six database integrity checks and 13 persistent state files. Exact location and manifest hash are recorded in the private verification dossier. No production configuration, database, container, or service was changed; no push, deployment, historical correction, or paid inference occurred. Live Bridge V3 compatibility remains unverified.

### 2026-12-11 · Populated Stage 9B pre-push verification refresh (local only)

- Captured 29 sanitized populated Administrator/Reviewer Chromium views at 390/768/1440 px from isolated synthetic state. Verified zero horizontal overflow, zero unexpected console/page errors, consistent authenticated CSV job IDs, reviewer expiry and retained expenditure, V3 VAT/levy reconciliation, PO/payment references, and the separate Tavren `+₦1,500.00` extracted-tax discrepancy. Zero provider requests; six expected pre-login state-probe 401 responses.
- Corrected the schema record: `extraction_supplements` and `revalidation_history` predate Stage 9B. Stage 9B adds a lazy `drive_sighting_checksums` table with a composite primary key and the `v3_evidence` kind; no new columns, explicit secondary indexes, or startup migration.
- Verified four local profiles at 80 assignments with `INVOICE_SYNTHETIC_POLICY=review`; the tracked template adds only this assignment. Targeted suites: synthetic policy `15 passed`, V3 supplement extraction `1 passed`, isolated V3 historical snapshot `1 passed` (two fresh runs), branding/licence parity `6 passed`. The previously recorded full regression remains 294 passed; it was not repeated.
- The production Docker, readiness, and backup gates are now completed on OCI as documented above. No live V3 compatibility request, production correction, push, or deployment was performed.

### 2026-12-11 · Final Stage 9B pre-push gate (earlier local checkpoint; superseded by OCI update above)

- Independently reran the full suite: **294 passed in 161.65s**. Fetched and confirmed the expected `origin/main`/`FETCH_HEAD` hash `f3725303`; Stage 9B HEAD is a fast-forward with six commits.
- Aligned all four local environment profiles with `INVOICE_SYNTHETIC_POLICY=review` (80 assignments each; four shared sensitive values remain blank in `.env.coolify.final`). Updated the historical V3 runbook and recorded the safety gate status. No remote environment was changed.
- Mocked repeated-scan measurement for an unchanged terminal duplicate: 50 observations avoid 100 prior-path metadata calls, 50 downloads (112,350 bytes), 50 SHA-256 calculations and 50 duplicate events; optimized observed counts are zero for those operations, with zero Bridge requests and ₦0.00.
- At this earlier local checkpoint, Docker build, populated responsive captures, hosted production inventory, and fresh production backup were still unverified. The later OCI verification entry above completes the outstanding Docker, read-only readiness, and backup gates. No push, deployment, historical correction, Drive move, or paid request occurred.

### 2026-12-11

- **Stage 9B.5 historical V3 revalidation (local candidate, not deployed):** Added verified primary-PDF evidence supplements for explicitly printed multi-tax components, synthetic/sample phrases, sibling-date context, PO and payment references. Supplements bind to canonical document SHA-256 and verification provenance; the existing Revalo discount remains separately stored. Historical plans bind validation version 3, synthetic policy, inventory and proposed evidence/outcomes to a digest; apply preserves original extraction JSON and V2 history and uses per-SQLite atomic CAS with idempotent replay. Reviewer retention redaction remains in force.
- **Verification:** `python -m pytest tests/test_stage9b_historical_v3.py tests/test_financial_reliability.py -q` → **20 passed in 24.39s**, isolated local tests, `0` Bridge calls. PROMPT_V2 remains active. Hosted V3 compatibility and production historical correction remain pending separate authorization.
- **Full-suite check:** `python -m pytest -q` collected **294** tests: **292 passed, 2 failed** in `183.57s`. Both failures are the existing Drive OAuth tests, blocked because the active system Python lacks optional `google_auth_oauthlib`; no Stage 9B test failed. The repository's ignored `.venv` directory contains historical stage environments but no active `Scripts\python.exe`.
- **Final dependency-adjusted acceptance:** With the already available ignored `.venv/stage4a` package directory on `PYTHONPATH` (no install/network), `python -m pytest -q` → **294 passed in 173.89s**. Stage 9B.1–9B.4 focused suite → **36 passed in 8.29s**. Authenticated isolated Admin/Reviewer Chromium renders at `390`, `768`, and `1440 px` → all six authenticated, `0` horizontal overflow, `0` page errors; six screenshots are in ignored `data/interview/stage9b-local-ui/`. Screenshots show empty synthetic workspaces; invoice details and retention behavior were verified through regression/API tests.

### 2026-12-10

- **Reviewer Workspace Expired Document Visibility & Retention UX (local candidate under `Source-Available Evaluation Licence v1.0` — pending deployment authorization):**
  - Exclude retention-expired Reviewer documents at the backend query/API level (`app/portal_analytics.py`, `app/portal.py`) across `/portal/state` (Overview, All Invoices, Processing Queue, Manual Upload, Drive, search, sort, filter, pagination), `/portal/analytics/overview`, `/portal/analytics/invoices`, `/portal/duplicates`, `/portal/uploads/history`, `/portal/executions/active`, `/portal/executions/history`, and `/portal/report` CSV exports for both Drive-backed and non-Drive local reviewer workspaces, while rejecting direct `/portal/documents/{id}`, `/portal/documents/{id}/pdf`, and `/portal/traces/{ref}` requests with `HTTP 404`.
  - Anchor the 24-hour Reviewer retention window to canonical `MIN(portal_documents.created_at)` (`first_received`, UTC), surface exact `expires_at_ms` (`Expires at` in WAT) in Invoice Details while a Reviewer document remains active, expose non-sensitive `active_documents` and `expired_documents` aggregate counts without leaking expired document metadata, and display the clear 24-hour empty state in `app/portal.html` while keeping `usage.sqlite` historical expenditure (`₦3.20`, `2` attempts), daily/monthly allowances, duplicate protection, and Administrator visibility/retention completely intact.
  - Add `tests/test_reviewer_retention_ux.py` (**`256` total passing tests**, `0` live requests) and verify responsive layouts across public `/`, `/privacy`, `/terms`, `/license`, and `/portal` at `390`, `768`, and `1440 px` in local Chromium (`0` console/page errors, `0` horizontal overflow).
- **Source-Available Licensing Transition & Public `/license` Page (local commit `9acb639` directly on top of `bbbc3bc` — pending deployment authorization):**
  - Transition repository licensing after historical MIT boundary `bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733` to `Bridge Invoice Intelligence — Source-Available Evaluation Licence v1.0` (`LICENSE`, `pyproject.toml`) permitting recruiter inspection, technical interviews, portfolio evaluation, and limited non-commercial testing while requiring prior written permission for commercial deployment, internal business operations, redistribution, resale, white-labeling, marketplace/agent-skill distribution, commercial SaaS hosting, and commercial AI training dataset incorporation (draft proprietor licence subject to formal legal review).
  - Preserve the original MIT License verbatim in `LICENSES/LICENSE-MIT-HISTORICAL.txt` (explicitly preserving previously granted MIT rights for commits up through `bbbc3bc`) and document direct/transitive permissive open-source dependencies and assets in `LICENSES/THIRD_PARTY_NOTICES.md`.
  - Add dedicated public `/license` page (`app/public/license.html`, `app/main.py`) verified character-for-character against root `LICENSE`, add homepage `Source-Available Software` notice (`app/public/index.html`), update `/terms` and `/privacy`, add consistent `Software Licence` footer links and copyright notices across all public pages and `/portal` (Login, Administrator, and Reviewer workspaces), and add regression coverage in `tests/test_public_branding.py`.
- **Production Deployment, Hosted Acceptance & Historical Revalidation Apply on `bbbc3bc` (`₦0.00` additional spend):**
  - Deployed `bbbc3bc` cleanly via Coolify webhook (`web` & `worker` healthy, `0` restarts, `6/6` SQLite DBs `ok`, `79` environment assignments and credential mounts unchanged).
  - Executed the explicitly approved production historical revalidation plan (`plan_digest` `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7`, `--actor operator`): updated all `7` eligible administrator invoices (`revalidated_at = 1796908802` / `10 Dec 2026, 02:20 PM WAT`, `1` verified Revalo `₦6,000` PDF discount supplement, `6/6` Revalo checks passing, `₦0.87` Revalo cost, Tavren `+₦1,500` VAT diff, Zaveli `+₦2,140` VAT diff, `0` Drive routing moves), skipped both expired Reviewer records untouched, verified mandatory idempotent replay (`overall_status = "already_current"`, `applied = 0`, `0` duplicate history/supplement rows), confirmed `usage.sqlite` byte-identical (`9` attempts, `10,084` tokens, `₦13.39` total, `₦457,590.00` Gmail Human Review with `0` unavailable, not double-counted), verified live HTTPS APIs, and securely removed `/tmp/reval-plan.json`.
- **Pre-Push Safety Corrections on top of `952c2e0` (deployed as `bbbc3bc`):**
  - Bind historical revalidation `--apply` strictly to a versioned, reviewed dry-run plan artifact (`--plan-file` + `--approve-plan-digest`, `plan_schema_version=1`, `plan_digest` SHA-256) in `app/historical_revalidation.py`, performing full cross-workspace preflight before any write (rejecting missing/tampered plans, stale outcome digests, inventory/hash/workspace/retention-eligibility drift, unreviewed supplements, and unexpected routing changes).
  - Add per-workspace single-transaction atomic plan execution (`InvoiceJobRepository.apply_workspace_revalidation_plan`, one `BEGIN IMMEDIATE` transaction per SQLite database with per-row CAS) and an explicit recoverable cross-workspace protocol (`transaction_boundary = "per_workspace_sqlite_atomic"`, `per_workspace_results`, non-zero exit on `"partially_applied"`/`"failed"`, safe idempotent continuation with the same reviewed plan).
  - Align `docs/HISTORICAL_REVALIDATION_RUNBOOK.md` 100% with actual `app/historical_revalidation.py` CLI flags (`--root`, `--drive-state-file`, `--plan-out`, `--apply`, `--plan-file`, `--approve-plan-digest`, `--actor`) and verify exact CLI execution in tests.
  - Achieve full reviewer retention privacy parity in non-Drive fallback `InvoiceJobRepository.expire_portal_pdfs()` (scrubbing `extraction_supplements`, `revalidation_history`, `extraction_json`, and `processing_outcomes` under `PRAGMA secure_delete=ON`, matching `redact_reviewer_job()`).
  - Preserve minimal hash-bound PDF payment-restriction evidence (`extraction_supplements` `kind='payment_restriction'`, zero full PDF bytes retained) in `app/reviewer_drive_storage.py` and `app/native_batches.py` before staged PDF bytes are cleared, wiring deterministic fallback + fail-closed `require_document_evidence` into `app/invoice_policy.py` and `NativeBatches._settle()`.
  - Expand automated regression suite to **`252` passing tests** (`0` live requests) and verify exact reviewed-plan CLI dry-run, wrong-digest rejection, `--apply`, and idempotent replay on an isolated copy of a fresh retention-compliant production snapshot (`9` canonical records: `7` eligible admin, `2` skipped retention-expired reviewer placeholders, `0` Drive moves, `₦457,590.00` Gmail Review, `₦0.87` Revalo, `usage.sqlite` byte-identical at `₦13.39`, `₦0.00` additional spend).
- **Financial Reliability & Invoice Reconciliation Release (local candidate — pending controlled production deployment & hosted acceptance):**
  - Add shared deterministic financial normalization module (`app/financial_normalization.py`) supporting plain numbers, properly grouped thousands separators, matching currency symbols/codes, explicit percentages, unambiguous ISO/numeric/natural-language dates (preserving ambiguous numeric dates like `04/12/2026` verbatim), observation deduplication, explicit `NOT PAYABLE` PDF evidence detection (excluding negated phrases), and SHA-256-verified PDF discount extraction.
  - Refactor `app/financial_validation.py` into independent `Decimal` (`ROUND_HALF_UP`) reconciliation checks (`lines_match`, `subtotal_matches`, `discount_matches`, `taxable_amount_matches`, `tax_matches`, `total_matches`) with explicit 4-state `check_states` (`passed`, `failed`, `uncheckable`, `not_applicable`) and pre/post-tax + line-level discount rules without double counting.
  - Preserve the frozen 16-field v1 contract (`InvoiceExtraction`) verbatim while adding a backward-compatible versioned v2 contract (`InvoiceExtractionV2`, `bridge_schema_v2()`, `PROMPT_V2`, `validate_extraction()`) in `app/invoice_contract.py` and wiring `PROMPT_V2` across direct and native batch workers (`app/background_worker.py`). Live Bridge API compatibility for v2 discount extraction remains unverified pending a separately authorized live run.
  - Harden `app/invoice_policy.py`, `app/processing_engine.py`, and `app/native_batches.py` with explicit deterministic checks for `supplier_tax_id`, `due_date`, and `NOT_PAYABLE_MARKING` (`payment_restriction="not_payable"`, `review_priority="high"`) across both model observations and verified PDF text.
  - Wire workspace- and role-scoped authoritative `usage.sqlite` per-job cost lookup (`UsageLedger.job_expenditure` / `workspace_job_costs`) into `/portal/state`, `/portal/documents/{id}`, Under the Hood `summary_view`, and `/portal/report` CSV exports so reconciled single-item native batch costs (such as Revalo's `₦0.87`) appear consistently across every surface without workspace ID collisions or new ledger rows.
  - Add persisted WAT (`Africa/Lagos`) lifecycle timestamps (`Received at`, `Processing started at`, `Processed at`, `Last seen`, and separate `Revalidated at`) derived from `execution_events`/`job_transitions` without altering `invoice_jobs`; add sortable `Processed at (WAT)` column across Admin and Reviewer tables and CSV exports; separate scheduled vs manual Gmail scan status counters in `app/background_worker.py` and `app/portal.html`; fix Under the Hood WAT date+time rendering, winning-fence `timing.claim`, and active-list refresh.
  - Add additive migration-safe tables (`extraction_supplements`, `revalidation_history`) with atomic CAS concurrency guards and reviewer retention scrubbing (`app/job_repository.py`) plus operator-only zero-inference CLI (`app/historical_revalidation.py`, dry-run default) and runbook (`docs/HISTORICAL_REVALIDATION_RUNBOOK.md`).
  - Add 6 isolated synthetic reliability development fixtures (`evaluation/reliability_fixtures/`: `Orvellan`, `Cendrix`, `Velmora`, percentage pre-tax discount, post-tax discount, `NOT PAYABLE` synthetic) without touching the frozen 20-case `evaluation/manifest.csv` or 7 private holdouts; expand regression suite to **`248` passing tests** (`+14` in `tests/test_financial_reliability.py`, `0` live requests); verify isolated 9-invoice live production snapshot dry-run/apply/replay (`0` Bridge calls, `₦0.00`, `0` Drive routing moves, Gmail Review value `₦241,090.00` + `3 unavailable` → `₦457,590.00` + `0 unavailable`, Revalo `₦0.87` + all 6 arithmetic checks passing, Reviewer Job #1 expired placeholder untouched, 100% idempotent replay) and local Playwright Chromium layouts at 390/768/1440 px (`0` errors, `0` overflow). Keep `.env.example`, `compose.yaml`, and 79-variable Coolify profiles unchanged.
- Remove redundant Overview `Upload invoices` shortcut button from `app/portal.html` while preserving upload workflows under the dedicated `Ingestions` -> `Manual Upload` navigation for both administrator and reviewer workspaces; update `tests/test_portal_presentation.py` (presentation cleanup only; zero backend, schema, or environment changes).
- Complete zero-charge hosted acceptance of production release `71a80ce` (global expenditure safeguards, cross-role concurrency protection, additive SQLite migrations, strict administrator/reviewer isolation, unchanged `₦8.70` hosted spend and `₦1,972.27` cached Wekoya balance, `0` restarts, live public Engineering Roadmap verified at 390/768/1440 px) and declare formal **feature freeze**.
- Add public **Engineering Roadmap — Beyond Invoice Extraction** section (`Planned Development` badge, 6 responsive feature cards with inline SVG icons, disclaimer, and GitHub link to `docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md`) to `app/public/index.html` and `app/public/assets/site.css`, expand `README.md` with a current-vs-planned capability status table, and add homepage roadmap assertions in `tests/test_public_branding.py` (presentation and documentation only; zero runtime inference or schema changes).
- Document formal post-freeze future engineering milestone **Bridge Native Evaluation, Model Optimisation and Lifecycle Management** (Phases 1–6) in `docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md` and link from `README.md`, `docs/IMPLEMENTATION_TRACKER.md`, and `docs/CAPABILITY_MATRIX.md` (roadmap documentation only; not implemented and not a release blocker).
- Complete final pre-deployment documentation clarifications and reference positioning (documentation-only; zero code or schema changes): clarify modeled dense-PDF cost estimates vs provider ceilings, document the deliberate `GLOBAL_MAX_CONCURRENT_JOBS=1` unresolved-`uncertain` blocking trade-off, separate additive SQLite schema compatibility from behavioral/financial rollback safety, record exact hosted vs local native batch verification boundaries, frame the reusable enterprise reference architecture, and document proposed future Bridge native capabilities (Workloads, Live Names, fallback open questions, MCP).
- Harden post-dispatch HTTP `400, 401, 402, 403, 422, 429` provider rejection handling across direct and native batch inference to fail closed to `uncertain` (releasing reservations only for proven pre-dispatch local rejections or pre-intent crashes); add crash-between-extraction-and-settlement and pre-migration SQLite startup upgrade tests (234 total passing locally, zero live requests). Complete repository-wide documentation freshness audit, add authoritative `docs/CAPABILITY_MATRIX.md`, update `app/public/privacy.html` and `docs/PORTAL_RUNTIME_AND_BILLING.md`, and add historical status pointers on dated planning/stage documents.
- Implement atomic global and per-role expenditure safeguards (`₦100`/`₦1,000` global, `₦50`/`₦500` administrator, `₦35`/`₦350` reviewer, `₦7` per-item reservation) and cross-role concurrency protection (`1` global concurrent invoice inference item) across direct and native batch inference in `usage.sqlite`. Add deferred-job tracking (`job_deferrals`) with anti-spam events, dual-role restart recovery, WAT rollover commitment protection, administrator **Expenditure Protection** UI, strictly workspace-scoped reviewer expenditure allowances with sanitized `PLATFORM_CAPACITY` deferrals, updated Compose and 79-assignment Coolify profiles, and comprehensive regression/concurrency tests (zero live requests).
- Distinguish internal Drive transfers, genuine duplicate submissions and routine rechecks across intake reporting. Show per-file duplicate outcomes and preserve canonical job links in mixed uploads.
- Record hosted acceptance of the expenditure release and the verified 87-kobo reconciliation.

### 2026-12-09

- Prepare the complete Coolify profiles for the worker-only Wekoya account setting and document container verification, the ledger backup and rollback.

- Settle verified single-item native batch charges against the existing attempt and preserve billing metadata when extraction fails. Add a dry-run historical reconciliation command and an optional administrator-only Wekoya account snapshot.

- Break down application-ledger expenditure, tokens and settled inference attempts by platform, administrator and reviewer. Preserve workspace authorization for reviewer reporting and document the Wekoya account reconciliation gap.

- Use one canonical invoice inventory for both dashboards and CSV exports. Report new duplicate sightings separately from routine scan rechecks.

- Load hosted account passwords and session secret from the web-only credential mount and preserve workspace bindings during password rotation.

- Scope Process Now to the administrator shared queue or the signed-in reviewer workspace. Move the hosted Wekoya key to the worker-only credential mount.

- Add authorized-source administrator PDF admission and shared expenditure reservations for direct and native batch work. Verify saved batch bytes at submission and cover restart-safe Drive routing.
- Initialize a fresh Drive journal from verified existing workflow folders before administrator discovery.

### 2026-12-08

- Documented the production intake schedule, credential mounts, and separately gated inference profile.

### 2026-12-08

- Documented the GitHub-to-Coolify infrastructure on Oracle Cloud and the hosted demonstration profile for Drive, Gmail and authenticated portal uploads.

### 2026-12-08

- Updated the README, architecture and public site to describe the implemented ingestion and processing capabilities. Deployment and verification evidence remains in the release documentation.

### 2026-12-08

- Clarified Wekoya cost and token labels, ledger coverage, invoice value availability and earlier execution stages. Standardized reliable invoice dates in the presentation and placed Batch Processing under Processing.

### 2026-12-08

- Added durable administrator scan history for automatic and manual Gmail and Drive scans, plus redacted Gmail attachment observations and interrupted-scan recovery.
- Reconciled the isolated canary expenditure datasets and documented the hosted database and migration prerequisites.

### 2026-12-08

- Added read-only workspace invoice totals and values by currency, original channel analytics, reviewer usage breakdowns, duplicate activity, cross-page execution discovery and paginated recorded history.
- Added Gmail and Drive scan retrieval from existing records with explicit partial historical coverage. Processing, billing writes, retention and event delivery remain at the Stage 8B baseline.

### 2026-12-08

- Separated the authenticated overview, invoice, ingestion and administrator operations views. Added a reviewer allowance card, financial tables, an accessible PDF drop zone, grouped execution stages and structured discrepancy figures.
- Clarified the workspace job cost and filtered ledger expenditure scopes. Recorded the remaining analytics gaps for Stage 8C.

### 2026-12-08

- Added scoped reviewer upload history, processing views, invoice analytics and personal expenditure within the shared portal shell.

### 2026-12-08

- Placed the live execution monitor in the workspace sidebar with active and recent views, acknowledged-upload selection and explicit connection status.

### 2026-12-08

- Moved execution inspection into invoice context and organized available intake history under channel tabs and System logs.

### 2026-12-08

- Added administrator ingestion views and source- and mode-attributed ledger analytics from existing portal responses.

### 2026-12-08

- Refined the sign-in, administrator and reviewer screens with a collapsible workspace shell, a mobile navigation drawer, consistent financial tables and semantic status labels.

### 2026-12-08

- Verified plain-language invoice reports for both portal roles, with technical details collapsed by default and no added inference.

### 2026-12-08

- Clarified tax reconciliation in the invoice interpretation, improved inspector keyboard behavior, and documented the staged release and rollback procedure.

### 2026-12-07

- Refined authenticated invoice workspaces with evidence-based interpretation, protected originals and grouped execution history. Documented the remaining native baseline capability questions.

### 2026-12-07

- Saved and read back a separate capped Bridge baseline configuration. Identified incompatible pilot data and prepared deterministic practice-only scoring.

### 2026-12-07

- Verified the saved Bridge workload schema and synthetic fixture integrity. Prepared the practice-only import and recorded annotation gaps, scoring rules and the paid baseline approval gate.

### 2026-12-06

- Ran one approved Bridge PDF request. All 16 keys validated and Decimal checks passed. Recorded two review-field mismatches, 2.601 seconds latency, 1,159 reported tokens, and NGN 1.74 reply-reported cost. The source invoice stayed in Drive.
- Audited all 20 fixture labels and verified the saved 16-field Bridge schema against Python, including nullable values and the 12-label taxonomy. Saved the Gemini baseline without starting a run. The existing evaluation answers were preserved, and 66 local tests passed.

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

## 2026-12-06 — Stage 5C review

- Added the synthetic receipt replay, durable review decision and Drive reconciliation tests. Live routing verified one move to Human Review and an idempotent replay with one persisted extraction.
- Updated public developer attribution, email and single-invoice Bridge evidence.

## 2026-12-06 — Stage 5E review

- Added the loopback demonstration dashboard and one-request manual pipeline with synthetic byte allowlisting, explicit approval and durable recovery.
- Added a separate clear synthetic invoice and mocked workflow verification. Full suite reported 82 passed. The unified worker awaits live approval.

## 2026-12-06 — Invoice exception roadmap

- Documented proposed exception codes, trusted-record dependencies, payment boundaries and future schema migration requirements.

## 2026-12-06 — Stage 6A engine

- Reused the Drive pilot entry point with a shared intake and direct Bridge engine. Added additive provenance and transition audit storage, versioned exception decisions, and candidate business-duplicate review.
- Verified cross-source byte deduplication and fenced claims with local and mocked tests. Live authorization and release gates remain open.

## 2026-12-06 — Local reviewer portal

- Added local administrator and reviewer sign-in, isolated workspaces, checked PDF uploads, a synthetic sample and persisted invoice views.
- Recorded the revised reviewer limits, global daily and lifetime budgets, retention and kill-switch requirements for the release.

## 2026-12-06 — Portal runtime and billing controls

- Added environment-driven provisioning, credential rotation, and scoped usage views.
- Added shared atomic reviewer reservations, lifetime and daily budget controls and a persistent kill switch. Live reviewer inference and native batch remain gated.
- Simplified expenditure reporting to persisted Bridge responses and labelled catalogue estimates. Removed provider account API integration.

## 2026-12-06 — Release integration review

- Removed monetary restrictions and retained historical Bridge expenditure, atomic document quotas and the operator kill switch. Replaced the monetary-exhaustion test with a regression proving that high spend does not prevent a new eligible submission.
- Added dynamic restriction messaging, separate Gmail attachment intake, native batch transport and reconciliation, private scheduling, retention and non-root Compose preparation.

## 2026-12-06 — Execution inspector

- Added authenticated live and historical execution inspection with workspace-scoped SQLite events, resumable SSE and a responsive drawer.
- Instrumented intake, direct inference, native batch, guardrails, validation, persistence and routing without issuing new inference requests.

## 2026-12-06 — Dual execution triggers

- Added authenticated, durable administrator operations for immediate integration and queue work. Scheduled timers stay independent.
- Recorded trigger provenance and duplicate sightings in the inspector. Reviewer uploads default to the direct queue and retain document-based controls.

## 2026-12-06 — Gmail filtering and Drive provenance

- Added bounded discovery, sender and attachment filters, local PDF relevance screening, checkpointed transfers and Drive provenance traces. Shared administrator portal uploads use the same canonical Drive handoff.

## 2026-12-06 — Isolated reviewer Drive storage

- Added private reviewer workspace provisioning, verified Drive originals, idempotent routing, server-side PDF access and retention cleanup. Kept the existing administrator Drive integration unchanged.

## 2026-12-06 — Autonomous execution acceptance

- Added worker-offline status, background invoice refresh and administrator Drive result visibility. Fixed filtered Gmail checkpoints lacking Drive file IDs. Verified browser-independent task execution and deferred batch submission with mocks.

## 2026-12-06 — Release integration

- Separated administrator Drive and Gmail discovery from direct inference. Eligible documents enter a durable queue and drain independently of discovery intervals.
- Connected the administrator shared Drive workspace to native batch submission and result routing. Persisted mode determines the inference path.
- Added mocked acceptance coverage for queue recovery after a single three-document scan and administrator batch routing after restart.

## 2026-12-06 — Gmail release verification

- Recorded successful live Gmail OAuth token refresh. Added optional sender and label filters for business Inbox discovery and an isolated single-message screening command.

## 2026-12-06 — Gmail MIME attachment screening

- Honor explicit MIME attachment disposition. Show safe reason counts and optional fixture hash verification in the isolated screening command.

## 2026-12-06 — Gmail handoff verification

- Verified one live Gmail-to-Drive transfer and a zero-upload replay. Use stable MIME part identifiers for attachment checkpoints, retry failed attachments independently and hold encrypted or detected multi-invoice PDFs for intake review.

## 2026-12-06 — Live multi-attachment Gmail acceptance

- Verified two eligible PDF transfers, irrelevant brochure exclusion, independent attachment traces, zero-upload replay and provenance-preserving Drive discovery.

## 2026-12-06 — Isolated scheduled Gmail discovery

- Verified normal Inbox discovery, synthetic fixture integrity, persisted scheduler traces and a zero-work local replay.

## 2026-12-07 — Live reviewer storage acceptance

- Verified dedicated owner-only Drive storage, isolated synthetic workspaces, hash-matched downloads and upload replay with no Bridge requests. Synchronized the local public site and private demonstration evidence.

## 2026-12-07 — Live reviewer retention

- Verified controlled single-original deletion, download and trace denial, preserved usage and zero-delete replay. Added regression coverage for concurrent recovery after a lost successful deletion response.

## 2026-12-07 — Reviewer direct-processing preflight

- Verified the practice fixture, prepared one authenticated reviewer job and checked current native-PDF model pricing. The live call awaits approval.

## 2026-12-07 — Live reviewer direct processing

- Recorded the authenticated reviewer inference, persisted Human Review decision, reviewer usage, and comparison against the practice fixture.

## 2026-12-07 — Original tax reconciliation and invoice details plan

- Reconciled the printed VAT and levy in the live reviewer fixture and documented the future tax-component contract and authenticated details page.

## 2026-12-07 — Administrator direct-processing preflight

- Verified the queued Rivermark original, scoped manual operation and current Bridge pricing. Added Drive preparation timing events.

## 2026-12-07 — Portal release acceptance

- Made the reviewer and administrator usability, responsive layout and authorization checks mandatory before release.

## 2026-12-07 — Invoice interpretation acceptance requirements

- Added a pre-release requirement for deterministic invoice explanations and action guidance backed by persisted financial evidence.

## 2026-12-07 — Live administrator direct processing

- Verified one successful Gmail-origin invoice, deterministic arithmetic, Processed routing and replay. Fixed protected administrator downloads and canonical CSV export across intake channels.

## 2026-12-07 — Historical administrator original

- Restored the Arovia protected download by verifying and caching its original PDF. Recorded execution-selector and historical-record presentation requirements.

## 2026-12-07 — Administrator acceptance and native batch preview

- Rechecked live protected PDFs, canonical CSV and cross-channel duplicate evidence. Prepared a hash-verified one-item native PDF batch payload with no provider submission.

## 2026-12-07 — Native batch execution guard

- Prepared the isolated one-item batch run and priced it from the model catalogue and Bridge batch contract. Live submission awaits direct approval.

## 2026-12-07 — Native PDF batch accepted

- Submitted one approved native batch item and verified durable batch identity. Provider state was in_progress at acceptance.

## 2026-12-07 — Native batch reconciliation

- Reconciled the approved batch item, verified Human Review routing and protected download, and replayed reconciliation with zero extra work.

### 2026-12-12 · Stage 9B.8 historical V3 dry-run (isolated snapshot; not applied)

- Restored the established read-only OCI SSH path and confirmed the hosted release. Created a restricted six-database SQLite online-backup snapshot and ran the deployed V3 default dry-run only against that snapshot. All six database integrity checks passed; snapshot database hashes remained unchanged across dry-run. Seven Administrator source PDFs matched their canonical SHA-256 values; two expired Reviewer records remained content-free and excluded.
- The result reconciles nine recorded attempts, 10,084 tokens and ₦13.39 with ₦0.00 additional inference expenditure. Seven Administrator changes were proposed; no production correction, inference, Drive operation or deployment occurred.
- The generated plan is **not approval-ready**: source review found expected-outcome differences, and the plan omits original-extraction hashes while recording only a truncated release commit. See the private Stage 9B.8 review record; the digest and invoice evidence are intentionally not published.

## 2026-12-13 — Combined release preparation verification

- Fresh combined full suite: **339 passed in 251.34s**. Isolated authenticated Chromium acceptance: **35 views** across both roles and the public homepage at 390/768/1440 px; zero overflow, zero unexpected browser errors, CSV consistency passed, zero provider calls.
- Configuration audit confirms `INVOICE_SYNTHETIC_POLICY=review`; `.env.example` has an empty allowlist and `.env.coolify.final` has no allowlist override. Manual upload notice exists; Gmail/Drive scan controls lack explicit policy notices. Repeat browser runs for exact-copy assertions timed out locally; behavior remains covered by API/unit tests.
- Current production inventory and expenditure audit, fresh production snapshot, snapshot-bound Kestrel revalidation plan, and final release approval remain pending. Available snapshots predate the latest Gmail rehearsal. No production changes, paid requests, commit, push, deployment or Coolify operation occurred.
