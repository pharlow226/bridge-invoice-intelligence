# Implementation tracker

### Stage 9B.10 — live execution inspector correction (14 December 2026; local candidate)

- [x] Traced the empty Under the Hood view to active-only default selection and incomplete operation correlation: the operation included scan events but not subsequent job-keyed worker events, and scan completion could end the stream too early.
- [x] Removed both execution selectors and active-list paging controls. The inspector follows the latest persisted operation, keeps completed activity visible, and displays an idle state when needed. Operation history now includes correlated job events through their terminal record; live streaming continues until all linked jobs finish.
- [x] Added multi-job history, pending-job streaming, and selector-free presentation regressions. Focused suite: **22 passed in 25.22s**. Authenticated local Chromium with mocked events rendered two Drive scan and validation sequences, showed the scan complete while both invoices remained in progress, and displayed mocked ledger totals; 390/768/1440 px had zero horizontal overflow. Zero provider calls. No production processing, code push, or deployment.
- [ ] Hosted visual verification and release synchronization remain pending approval.

### Final combined acceptance follow-up (13 December 2026; local candidate)

- [x] Re-established the user-authorized scoped read-only OCI SSH session. Current production baseline verified from `usage.sqlite`: 12 reported attempts, 14,051 tokens, ₦19.10, and no unresolved reserved/uncertain/unpriced commitments. Both web and worker reported `INVOICE_SYNTHETIC_POLICY=review` and an empty synthetic allowlist.
- [x] Created a fresh mode-restricted SQLite Online Backup API snapshot of the six Bridge databases and Drive state, with SHA-256 manifest. All six snapshots passed `integrity_check` and `foreign_key_check`; source and snapshot usage totals agree. Detailed snapshot and invoice material are kept in the ignored private interview folder.
- [x] Candidate dry-run audited 10 Administrator records and two Reviewer tombstones across canonical Gmail, Drive and portal sightings. All 10 Administrator documents have PDF-verified synthetic classification and remain routed to Human Review. Proposed financial outcomes: eight Passed, one Failed for a genuine arithmetic discrepancy, and one Uncheckable for missing/ambiguous financial evidence. Missing required fields and Not Payable restrictions remain separate reasons. Two expired Reviewer tombstones were skipped without reconstruction. No routing change is proposed.
- [x] Corrected the historical planner to include an explicit PDF-verified version 2 discount supplement only when existing extracted discount evidence is uncheckable and matches the PDF amount, type, application and rate. The Kestrel dry-run now verifies the 10% pre-tax discount and all six applicable arithmetic checks while preserving synthetic Human Review. Plan is bound to document/extraction hashes and plan digest; zero provider calls, zero additional expenditure, zero live database writes. The isolated plan has been regenerated after the local candidate commit; its digest and invoice-level material remain private. Regenerate it if the candidate commit changes or before applying against a different runtime release.
- [x] Authenticated local Chromium verified 44 Administrator, Reviewer and public views at 390/768/1440 px; no horizontal document overflow or unexpected browser errors; CSV consistency passed; zero provider calls. Manual, Gmail and Drive policy notices were visible. This is local isolated verification, not a production browser check.
- [x] Added policy-driven synthetic safety notices to the Gmail and Google Drive scan controls; manual upload already showed the same policy. Notice rendering follows the authenticated operations response policy and avoids invoice-specific copy. A 44-view authenticated local browser run confirmed all three notices at 390/768/1440 px without page overflow or unexpected errors; keyboard Tab/Enter navigated through the nested mobile channel links.
- [x] Final full suite after the policy notice/API regression: **342 passed in 168.08s** with a test-only full `SOURCE_COMMIT`. The earlier planner-only suite passed 340; an initial run without the required test identity had one environment-only failure.
- No live revalidation, inference, commit, push, deployment or Coolify operation has occurred. Keep synthetic review policy active and allowlist empty.

### Stage 9C.2A follow-up — live PDF discount evidence and scoped Admin synthetic demo (13 December 2026; local candidate)

### Human Review communication follow-up (13 December 2026; local candidate)

- [x] Added separate processing, financial validation, classification, finding-label, and next-action projections from saved decision evidence. No route decisions, extraction payloads, history, or expenditure are rewritten.
- [x] Added explicit synthetic policy guidance to manual upload; invoice details distinguish policy-only synthetic review from failed/uncheckable financial checks and display all recorded findings. Inventory rows, Under the Hood summaries, and CSV reports include review context and classification/validation labels; reviewer data remains workspace scoped.
- [x] Added regression coverage for synthetic-only passed validation and synthetic invoices with a genuine financial exception. Existing historical records receive the explanation from their persisted findings when read; classification stays Unknown when not recorded. No revalidation or inference is needed for display.
- [x] Final focused `invoice_interpretation` + `portal_analytics` regression: **15 passed in 16.40s**; `financial_reliability`: **29 passed in 28.55s**. Python compilation passed; `git diff --check` found no whitespace errors (line-ending warnings only).
- [ ] Full regression and refreshed authenticated responsive visual checks remain release gates. No configured local browser harness was found; existing screenshots predate this candidate. Documentation synchronization includes README, dated changelog, tracker, financial validation evidence, private interview notes and demo script. No commit, push, deployment, paid evaluation, or live data revalidation in this local stage.

- [x] Integrated the existing exact-line PDF discount parser into the shared direct and native-batch result paths. It records a separate SHA-256-bound `verified_pdf_text` supplement; original Bridge extraction and receipt remain unchanged. Explicit percentage, fixed amount, pre-tax/post-tax wording or structural placement are supported. Missing, multiple, conflicting or ambiguous evidence remains uncheckable/review.
- [x] The parser recognizes the fixture's explicit “Synthetic development fixture” marker, so synthetic classification stays visible. The default `INVOICE_SYNTHETIC_POLICY=review` remains unchanged.
- [x] Added optional worker runtime `ADMIN_DEMO_SYNTHETIC_SHA256_ALLOWLIST` authorization for exact PDF bytes in administrator direct and native-batch flows. Authorization is derived server-side after the PDF is loaded, persisted in native-batch intent, and recorded as a safe audit enum. No portal/client flag or filename authorizes it. Not Payable, financial mismatch, missing/ambiguous data and conflicting evidence still route to Human Review. Processed status explicitly states it is not payment authorization.
- [x] Focused command `python -m pytest tests/test_live_discount_demo_context.py tests/test_invoice_interpretation.py tests/test_financial_reliability.py tests/test_stage9b_synthetic_exemption.py tests/test_stage9b_drive_optimization.py::test_short_circuit_preserves_changed_versions_new_files_routing_recovery_and_concurrency -q`: **69 passed**. Focused fixture/Drive recovery follow-up: **8 passed**. Final full suite using existing `.venv/stage4a`: **336 passed in 248.60s**.
- [x] Isolated temporary SQLite direct and mocked native-batch paths verified Kestrel source evidence persistence, unchanged original extraction, hash binding, idempotent supplement reuse, and allowlisted Admin synthetic processing. The six reliability PDFs remain hash-verified; tests preserve review findings for Not Payable and arithmetic mismatch. Existing historical revalidation and Reviewer retention coverage passed in the full suite. No exact current production database snapshot was present in local workspace evidence; no production data was copied. Verification combines the isolated temporary database tests and the existing synthetic historical/reviewer-retention suites.
- Configuration implication: a later explicitly approved runtime release may supply only reviewed synthetic SHA-256 hashes to the worker. No hashes were added to `.env`, no production environment was changed, and no live record was revalidated in this local stage. The three Gmail Phase A records, including Kestrel, remain at their original persisted outcomes pending a separate nonbillable revalidation plan after release.
- Public homepage source now labels the hosted V2 state and these local-only candidates accurately; local Playwright width checks passed at 390, 768 and 1440 px with no horizontal overflow. This copy is not published.
- Local-only files include `app/source_evidence.py`, `app/synthetic_demo.py`, the shared engine/worker/validation/UI paths, six fixture expectations, and focused tests. README, changelog and technical docs are synchronized below. No paid inference, reservation, production write, deploy, push or Coolify change occurred. `PROMPT_V2` remains active; Stage 9C live direct/native compatibility and activation remain separate and pending.

### Stage 9C.2A — guarded V3 direct compatibility runner (13 December 2026; local candidate)

- [x] Added a single-use worker CLI path with fixed stage identity, synthetic fixture identity and SHA-256 allowlist, explicit `PROMPT_V3`, fixed approved model, output-token cap, unique run/attempt IDs, and no portal action. Ordinary worker inference continues to construct `PROMPT_V2`.
- [x] Added durable global admission gate and compatibility audit record to the existing `usage.sqlite` ledger. The gate is acquired atomically, held through settled usage, blocks normal direct and native-batch admission, and survives process restart. The runner uses the existing usage reservation/settlement and deterministic processing path with a per-run jobs DB; no separate billing database was added.
- [x] Restricted guest-key request is checked against model, chat-only use, one request, ₦10 `max_spend`, and short expiry before the document is sent. HTTP retries are zero; stage replay and duplicate submission are blocked. Guest-key ID/revocation status and settled usage are audited without saving the secret.
- [x] Recovery releases an untouched pre-dispatch reservation and retains the global gate for uncertain/unpriced submissions; recovery never resubmits. Mocked coverage includes direct/batch admission races, prompt isolation, unauthorized portal path, key restriction mismatch, one-shot invocation, no automatic retry, uncertain billing and recovery.
- [x] Focused test command `python -m pytest tests/test_v3_compatibility_runner.py tests/test_global_safeguards.py tests/test_processing_engine.py -q`: **74 passed**. `python -m py_compile` passed for the four changed Python modules.
- [x] Full regression with the repository environment: `$env:PYTHONPATH=(Resolve-Path .venv/stage4a).Path; python -m pytest -q` — **329 passed in 157.60s**. A first system-Python run produced 326 passed / 2 environment-only optional OAuth import failures; no dependency was installed and no environment was changed.
- Implementation files: `app/v3_compatibility.py`, `app/background_worker.py`, `app/usage_ledger.py`, `app/processing_engine.py`, `tests/test_v3_compatibility_runner.py`, `.dockerignore`, and `Dockerfile.portal`. Documentation updated in README, changelog, tracker, Stage 9B progress, Bridge contract verification, master context, dossier, interview preparation, demo script and traceability matrix.
- [ ] Stage 9C.2B remains blocked pending provider-side verification that the guest key's ₦10 maximum is enforced before any single request can exceed it, and approved runtime readiness. No guest key, reservation, provider request or production write has been made. The direct ₦10 allocation remains unspent and the other ₦10 is unallocated to native batch.
- [ ] No native batch dispatch. Stage 9C.3A exposure investigation remains separate and incomplete. Do not activate `PROMPT_V3` globally.
- Local candidate requires a future worker image build and deployment that includes only `evaluation/practice/documents/invoice-016.pdf`; those steps were not run or authorized here. No environment file or production deployment changed.

### Stage 9B.9B — post-correction visual acceptance (13 December 2026)

- [x] Hosted Administrator and Reviewer views captured locally with authenticated Playwright at 390, 768 and 1440 px. Fifty original sanitized screenshots plus one targeted settled-history replacement are retained in ignored private evidence; sampled page-level overflow checks passed.
- [x] Administrator overview, invoice list/Human Review filter, Under the Hood, analytics/expenditure and five corrected invoice details were captured. The visible details show Zaveli VAT ₦8,025 plus levy ₦2,140 with checks passed; Tavren's ₦1,500 discrepancy; Revalo's verified ₦6,000 discount and passing checks; Ilavon's absent tax; and Rivermark's Needs review route.
- [x] Reviewer execution history at 390 px settled after `GET /portal/executions/history` returned 200 to the authenticated Reviewer session; the page showed the normal “No matching records are available” state, consistent with zero active and two expired documents. The replacement capture had no horizontal overflow.
- [x] Classified browser errors: `GET /portal/state` returned 401 during pre-authentication bootstrap, as expected for the protected endpoint; Chromium's automatic `GET /favicon.ico` returned 404. The missing tab icon is cosmetic and did not affect portal functionality, authentication, security, retention, or financial results. No post-authentication 401, other 404, or page-level JavaScript exception was observed.
- [x] Stage 9B visual acceptance closed with the favicon omission recorded as a nonblocking presentation issue. No application code, inference, API acceptance, SSH/database refresh, regression rerun, deployment, push, or Coolify change was performed. PROMPT_V2 remains active; stop before live V3 compatibility.

### Stage 9C.1 — controlled live V3 compatibility preflight (13 December 2026; blocked before dispatch)

- [x] Independently verified `evaluation/practice/documents/invoice-016.pdf`: 2,247 bytes, one page, SHA-256 matches practice metadata. It is the synthetic Zaveli multi-tax case: subtotal ₦107,000, VAT ₦8,025 at 7.5%, levy ₦2,140 at 2%, aggregate tax ₦10,165, total ₦117,165; printed synthetic/demo and Not Payable markings require review. No PO or payment reference is printed.
- [x] Read-only production preflight: worker ready with a 0.4-second heartbeat; all ten scheduled tasks `ok`; web and worker healthy with zero restarts; no active batches or queued/claimed/submitting/processing jobs (7 Administrator and 2 Reviewer jobs all routed). The scheduler and worker direct/Drive inference gates are enabled, so a second request cannot be isolated from future scheduled work using the current runtime controls.
- [x] The nine-attempt, 10,084-token, ₦13.39 application baseline is unchanged, with zero reserved, uncertain or unpriced attempts. Global concurrency is one; configured reservation is ₦7 per item, global budgets are ₦100/day and ₦1,000/month. Read-only Bridge GETs returned HTTP 200 for wallet, usage summary and models; `gemini-3.5-flash-lite` is listed, spendable wallet balance is ₦1,967.58, and trailing 30-day account spend/requests are ₦32.42 / 15.
- [x] Rechecked current official Bridge pricing and limits. The verified request builder creates a 5,859-byte JSON body (2,247-byte PDF, 2,518-character V3 prompt), with 1,500 `max_tokens`; the V3 schema is validated locally and not transmitted. The reported ₦750.18 (rounded published rates; ₦750.02 using internal catalogue rates) is a full-context scenario, not a fixture-specific cost estimate or provider cap. No pre-inference PDF token counter or Chat Completions cost estimator was found. Input bytes/pages do not reliably bound model-token use; reasoning is billed like output.
- [x] Conditional paired-call math: two 1,500-token output maxima cost about ₦8.85 combined at current exact catalogue rates (direct + 50%-priced batch). A ₦20 combined envelope would leave ₦11.15, enough for roughly 15,755 input tokens per path if the same input is billed once direct and once at half rate in batch. This threshold is not a guarantee because the fixture's actual PDF input-token count is not known before dispatch and Bridge does not document a complete batch input-plus-output max-cost hold.
- [x] Corrected the provider-cap inventory: Bridge documents short-lived guest keys with explicit `max_spend`, model allowlist and `max_requests`, but guest keys explicitly cannot call `/batches`. Monthly API-key and app budgets are also documented; neither source establishes full worst-case PDF input-plus-output pre-reservation for native batch. Batch docs state that full `max_tokens` output exposure is held, but do not establish a total PDF request ceiling. Do not apply any of these controls to the shared production key/app without confirmed semantics and an approved isolated identity.
- [x] Inspected existing implementation: worker default is explicitly `PROMPT_V2`; no restricted V3 compatibility runner exists. `UsageLedger` atomically reserves the configured ₦7 per item and checks budgets/concurrency, but can settle above that hold. `NativeBatches` has durable intent, settlement and quarantine; its ordinary invoice pipeline and the scheduler are unsuitable as an unguarded test route. Per-item concurrency does not hold a sequence-wide exclusion lease between direct and batch.
- [ ] **No live dispatch under ₦20.** The two-request ceiling is not established: a documented hard-capped direct guest key is unavailable to native batches, while batch/key/app budget semantics lack proof of one-call full input/output exposure containment. No POST, reservation, production record or retry occurred. Stage 9C compatibility remains unverified; V3 activation is not authorized.
- Recommended design only (not implemented): worker-only operator runner; fixed SHA-256 allowlisted fixture; per-run explicit V3 prompt; durable global gate honored atomically by all normal inference admission; two auditable unique test attempts; existing deterministic validation and batch reconciliation; retain gate through settled receipts; fail closed on uncertain billing; default production prompt V2. Before coding, obtain Bridge confirmation for native-batch maximum cost/hold and a dedicated provider cap that covers it. Required tests and affected files are listed in [Bridge contract verification](BRIDGE_CONTRACT_VERIFICATION.md). No app, runtime, deployment, GitHub or Coolify change was made.

### Stage 9B.9 — approved production historical correction (13 December 2026)

- [x] Applied the exact approved schema v2 / validation v3 plan after a fresh WAL-safe backup and successful live digest/input preflight.
- [x] Seven Administrator updates, seven V3 history rows and seven verified V3 evidence supplements recorded; seven V2 rows and the existing discount supplement preserved; two expired Reviewer tombstones excluded and unchanged.
- [x] One internal route changed: Rivermark to Human Review. All seven Administrator invoices require Human Review; no physical Drive movement occurred.
- [x] Exact-plan replay returned already_current; six database integrity/FK checks passed. Accounting remains nine settled attempts, 10,084 tokens and ₦13.39; zero provider requests or additional inference.
- [x] Read-only Drive metadata showed the linked Rivermark file remains in 03_Processed while its internal route is 04_Human_Review; no movement was performed.
- [ ] Authenticated hosted invoice/details, Human Review, Overview, analytics, Under the Hood, expenditure, CSV and Reviewer isolation views were not reverified because the user stopped Computer Use. Live V3 provider compatibility remains pending.

### Stage 9B.9A — historical correction closeout (13 December 2026)

- [x] Using existing OCI SSH and worker-scoped Drive credentials, verified the canonical Rivermark job/sighting, persisted Human Review decision, current `03_Processed` parent, registered destination folder, original SHA-256, and permission snapshot. Called only `DriveClient.move`; did not invoke invoice processing. Final parent, file identity, original bytes, size/MD5, permissions, route/provenance, idempotent replay, and durable routing start/completion audit events passed.
- [x] Physical Drive reconciliation completed for Rivermark only. The verified physical parent now agrees with persisted `04_Human_Review` routing.
- [x] Authenticated hosted API acceptance passed for overview, all seven invoices, seven Human Review rows, six Not Payable restrictions, seven synthetic classifications, financial details, trace history, analytics, CSV consistency, Bridge Expenditure, and Reviewer isolation/retention.
- [x] Refreshed production evidence: both services healthy with zero restarts; ten tasks `ok`; six databases `integrity_check=ok` and zero foreign-key violations; seven V2 and seven V3 history rows plus seven V3 evidence supplements; nine attempts, 10,084 tokens, ₦13.39, zero open commitments; worker runtime code selects `PROMPT_V2`.
- [x] Responsive authenticated browser captures and the targeted Reviewer-history follow-up completed in Stage 9B.9B; visual closeout is recorded there. The Stage 9A API acceptance remains separate from visual evidence.
- No inference, additional provider spend, deployment, push, Coolify/environment change, or unrelated Drive movement occurred. Live V3 provider compatibility remains pending.

### Stage 9B.8B — deployed plan verification (13 December 2026)

- [x] Publish and deploy the verified plan-integrity correction; both runtime services report the full release identity and healthy status.
- [x] Verify worker heartbeat, ten scheduled tasks, six snapshot database integrity/FK checks, scoped read-only credential mounts, Reviewer retention, V2 prompt selection and unchanged usage accounting.
- [x] Generate a fresh schema v2 / validation v3 production-snapshot dry-run. Seven Administrator records are eligible, two expired Reviewer tombstones are excluded, seven V3 evidence supplements are proposed, and one routing change is proposed. All seven source PDFs and original extraction hashes match.
- [x] Exact private plan digest explicitly approved and applied under Stage 9B.9, with a fresh pre-correction backup and successful live input checks.
- [ ] Live V3 provider compatibility, activation, and channel rehearsals remain pending separate authorization.

### Stage 9B.8A — historical plan integrity correction (local candidate; 12 December 2026)

- [x] Bind historical V3 plan schema version 2 to the full release commit identity (`SOURCE_COMMIT` in deployed containers; full Git resolution locally) and reject abbreviated, malformed, missing or incompatible identities.
- [x] Hash the exact persisted `extraction_json` UTF-8 text per workspace/job/document; bind it into the immutable plan and recheck it during preflight and inside the per-workspace transaction before writes.
- [x] Distinguish preserved historical original, current effective and proposed decisions/routes. Reject legacy schema version 1 plans before writes; preserve V2 history, source payloads and the existing discount supplement.
- [x] Add focused adversarial coverage. Focused files: 31 passed; full regression: 319 passed.
- [x] Isolated production-snapshot dry-run/apply/replay and corrected candidate OCI/web/worker/readiness gates passed before publication. The rejected Stage 9B.8 digest remains rejected and was not applied.

### Stage 9B.7 hosted production acceptance (12 December 2026)

- GitHub `main` and deployed web/worker image tags are exactly `98dcd83815e201dad1d7d9a2999f0e48f0199b7f`; no second push or redeploy was performed.
- Web and worker are healthy, both at zero restarts and no OOM. Recent logs contain no startup traceback, critical, permission, or database-lock markers. Worker heartbeat was 2.6 seconds old at inspection; all ten scheduled task statuses were `ok`.
- The 80 application setting names in `.env.coolify.final` are present in both running containers. The live policy is `review`; the four shared sensitive values remain blank. Existing state volume is shared; web auth/reviewer and worker provider credential mounts remain scoped read-only.
- Six production SQLite databases returned `integrity_check=ok` and zero foreign-key violations. Seven Administrator jobs retain extraction payloads; two Reviewer tombstones have no PDF bytes, extraction, supplements, or revalidation content. Seven V2 history rows and one discount supplement remain.
- Usage ledger: nine settled attempts, 10,084 tokens, ₦13.39 total (Administrator ₦10.19; Reviewer ₦3.20; Gmail ₦8.74; portal ₦4.65); zero reserved, uncertain, unpriced or other open commitments. Active batches and queued/running operator requests are zero.
- Authenticated read-only portal routes passed for both roles, including overview, invoices, expenditure, analytics, history, traces and CSV. Administrator invoice detail returned 200. Reviewer requests to three administrator-only routes returned 403; Reviewer state contained no Administrator records and reported two expired documents.
- Public homepage, `/health`, privacy, terms and licence returned 200 over HTTPS. Both role workspaces were rendered at 390/768/1440 px: zero horizontal overflow and zero unexpected browser errors. Twelve blurred screenshots are stored in an ignored local private evidence directory.
- Three scheduled Drive scans after deployment each naturally recorded one unchanged terminal-state skip and zero eligible downloads. `PROMPT_V2` remains referenced by the worker; there is no V3 selector or automatic historical correction.
- No additional inference attempts, tokens or expenditure occurred. The pre-deployment backup remains intact with its recorded manifest SHA-256; it is retained as the recovery point. The original removed test container's exit cause remains unrecoverable, while the production-equivalent runtime reproduction passed without a code change.
- Source code, local tests, image builds, runtime, and hosted acceptance are separately evidenced; full regression results (308) are local and apply to the deployed source hash. No additional manual migration was run.


## Stage 9B corrective implementation (12 December 2026)

### Final isolated runtime gate

- Exact candidate rebuilt from verified archive; final image manifests recorded in `docs/STAGE_9B_PROGRESS.md`. Real Compose startup used production commands/healthchecks, synthetic auth, copied backup state, UID/GID parity, internal-only network and disabled external/provider operations.
- Web routes and synthetic admin authentication passed. Web/worker health remained healthy for 302.3 seconds with ten distinct worker heartbeats and zero restarts; logs had no traceback/fatal/critical/exception markers. Six copied DBs passed before/after integrity checks; protected routed/history/supplement/usage counts stayed unchanged.
- Earlier failed test container logs were already lost, so its precise exit cause cannot be asserted. Earlier test configuration differed from inspected production (read-only root and no auth-file mount); production-equivalent reproduction passed without source changes.
- Final read-only production check passed: `f372530`, both services healthy/zero restarts/OOM, fresh worker heartbeat, ten `ok` tasks, six clean databases, nine routed jobs, 12 completed operator requests, one terminal batch, nine reported attempts, correctly scoped read-only mounts and blank shared sensitive environment keys. No redundant backup was required.
- Runtime gate passed. The exact candidate was subsequently pushed and hosted-accepted on 12 December 2026; see the Stage 9B.7 section above. Historical correction and live V3 compatibility remain pending separate authorization.

### Corrected OCI verification refresh

- Exact candidate `f4ace8318d0a18e9837e20d37e10e38b9d31c853` confirmed; application and tests match `d63fe496659a55ecd8cfb56b7b7f86c5723ab3cd`; later commits are documentation only. Full regression rerun: **308 passed in 162.37s**.
- Clean candidate archive SHA-256 matched after transfer; OCI web and worker image builds passed. Offline disposable web `/` and `/health` returned 200; worker import/PROMPT_V2 smoke passed. Candidate temporary images/archive were removed.
- Production remains `f372530`, web/worker healthy with zero restarts. Worker heartbeat was fresh, all ten task statuses were `ok`, and all six live SQLite checks passed. Existing candidate-specific backup manifest matched the exact hashes and six `ok` databases; 19/19 payload files are present, all 20 files and three directories have correct root ownership and 0600/0700 permissions.
- An in-process TestClient web root/health probe and worker import passed, but an actual candidate container health probe did not complete because a test container was not running when probed; long-running startup remains unverified.
- Current grouped live SQLite state showed nine routed jobs, 12 completed operator requests, one terminal `done` batch, and nine `reported` usage attempts. Credential mounts were correctly scoped/read-only and shared secret env values blank. Remaining gates: diagnose/repeat candidate runtime container startup, final consolidated ten-gate acceptance, and separate deployment approval. No provider calls or production mutations.

- Requirements traceability accepted the two blockers against `68911ffc11b7f868cfa3e958490616fb1cc3270c`; that candidate remains blocked and must not be pushed or deployed.
- Corrected `classify_document` / `decide` to distinguish verified PDF evidence from model observations. Invalid, stale or unsupported classification supplements cannot confirm a marking. Unresolved synthetic/sample claims route to review with a deterministic finding.
- `allow_demo` now requires both policy `allow_demo` and a server-derived demo reviewer context. Direct processing reconstructs it from authenticated reviewer identity; native batches persist it per item; historical revalidation binds and rechecks it. Admin and unknown contexts are not authorized.
- Focused safety/path group: **141 passed in 48.65s**. Corrected full `python -m pytest -q` with the existing optional OAuth package path: **308 passed in 144.48s**; the bare run's two failures were missing optional imports, not code failures. All local mocked/synthetic; zero provider requests.
- Corrective populated Chromium run: 35 checked views/screenshots (32 portal views plus the public homepage at each width), including administrator synthetic classification and Human Review at 390/768/1440 px. Zero horizontal overflow, zero unexpected page/console errors, six expected pre-login 401 probes, CSV consistency passed, zero provider calls.
- OCI rebuild, read-only readiness, backup freshness, confidentiality scan, and consolidated ten-gate report remain pending; prior OCI evidence applies to blocked `68911ff` only. No push, deployment, or production correction.
- No environment variable or database schema change was introduced. Public documentation is being synchronized; private preparation remains ignored and excluded from commits.

## Stage 9B local candidate status (11 December 2026)

### Pre-push verification refresh (11 December 2026)

- Application candidate remains `68911ffc11b7f868cfa3e958490616fb1cc3270c`; local `origin/main` is `f372530`, and the ancestry check passes. The independent full regression previously recorded 294 passing tests; it was not rerun for this verification refresh.
- Populated local browser verification: 29 sanitized screenshots for Administrator and Reviewer at 390/768/1440 px; zero horizontal overflow, zero unexpected browser errors, CSV job IDs consistent with authenticated workspace records, zero provider calls. Six expected pre-login `/portal/state` requests returned 401.
- Targeted current runs: synthetic-policy suite `15 passed in 2.22s`; V3 evidence extraction `1 passed in 1.72s`; isolated 7-Administrator/2-expired-Reviewer V3 snapshot `1 passed in 5.41s` and `1 passed in 7.51s`; public branding/licence parity `6 passed in 4.64s`.
- **Schema audit correction:** `extraction_supplements`, `revalidation_history`, and their indexes were already present at `f372530`. Stage 9B adds only lazy table `drive_sighting_checksums` (PK `file_id, revision`) and V3 supplement kind `v3_evidence`; no new columns, explicit secondary indexes, or startup migration.
- Read-only inspection of the saved Coolify profile found all 79 expected application keys plus 13 Coolify/deployment metadata assignments; the four shared sensitive values normalize to blank and `INVOICE_SYNTHETIC_POLICY` is absent. No live profile was imported or changed.
- OCI Docker build, isolated candidate startup, `/license` parity, and compatibility against a copy of the verified six-database production snapshot passed. Read-only production inspection confirmed both `f372530` containers healthy with zero restarts; all jobs routed; no active batches, pending operator work, running scans, or open financial commitments; six live database integrity checks passed; service credentials remained scoped and read-only; and the four shared sensitive variables were blank. A restricted backup passed all six database integrity checks, covered 13 persistent state files, and preserved Reviewer redaction. No live V3 compatibility request, production mutation, push, or deployment occurred.

- **9B.1–9B.4:** Local commits `3c96136`, `ded9509`, `1ed3906`, and `d019115`; production release baseline remains `f372530`.
- **9B.5:** Historical V3 evidence supplements and digest-bound plan are implemented in the local working tree. Targeted isolated historical/financial suite: **20 passed in 24.39s**, `0` Bridge calls. Supports explicit multi-tax evidence, document classification phrases, sibling-date context, and optional PO/payment references while preserving original extraction JSON and prior V2 history.
- **Regression evidence:** Independent full `python -m pytest -q` rerun with the already available ignored `.venv/stage4a` package directory on `PYTHONPATH` (no installation or network) collected and passed **294 tests in 161.65s**. The earlier bare-system run had 2 optional OAuth dependency failures; this configured run had none.
- **Prior responsive checkpoint limitation (superseded by the verification refresh above):** The earlier six authenticated isolated Chromium renders showed empty workspaces. Populated verification is now recorded above.
- **Configuration and compatibility review:** Added `INVOICE_SYNTHETIC_POLICY=review` to all four profiles (80 assignments; four shared sensitive values remain blank in the Coolify profiles). Missing, empty, and invalid policy values fail safe to `review`. Direct and native batch paths still construct `BridgeClient` with `PROMPT_V2`; no V3 selection or startup historical application was found. Schema differences are described in the audit correction above.
- **Release status:** Local implementation and the available pre-push safety gates are complete; candidate `68911ff` is still not deployed. On 11 December, isolated candidate Docker builds/startup and six-database snapshot compatibility passed on OCI. Read-only production checks confirmed healthy `f372530` services, quiescent jobs and financial commitments, and a fresh protected WAL-safe backup. No live V3 compatibility request, production correction, push, or deployment occurred; PROMPT_V2 remains operational.

On 10 December 2026, expenditure release `9398b42` passed hosted acceptance, including the historical 87-kobo writeback and idempotent replay. The intake provenance update is a separate local candidate. [Hosted results and provenance verification](INTAKE_PROVENANCE_VERIFICATION.md)
Stage 2 accepted for Stage 3 preparation. The independent review reported matching archive integrity, 26 passing tests and inspection of all 21 previews at contact-sheet level. A raster field-by-field audit remains open.

- [x] Define invoice use case and architecture direction.
- [x] Explore Bridge Design a Solution and create native AI Task.
- [x] Import one wrapped JSON pilot (import only).
- [x] Review public Bridge documentation and historical console evidence. See [contract verification](BRIDGE_CONTRACT_VERIFICATION.md).
- [ ] Recheck saved JSON task ID, input bindings, schema, categories and evaluation settings from a redacted export or screenshots.
- [x] Generate and verify 20 synthetic invoices, split ground truth, and financial expectations. See the [generation report](DATASET_GENERATION_REPORT.md) and [verification report](DATASET_VERIFICATION_REPORT.md).
- [ ] Finalize extraction categories and expected answers. Verify multimodal workload import before exporting practice-only JSONL or console JSON.
- [x] Prepare the [single-PDF smoke test](SMOKE_TEST_PLAN.md).
- [x] Audit all 20 fixture labels, confirm the PDF hash and catalog capabilities, and implement the proposed schema locally. See [Stage 5A schema alignment](STAGE_5A_SCHEMA_ALIGNMENT.md).
- [x] Save and reopen the Bridge contract and baseline setup. Confirm the complete schema matches the Python export, including nullable unions and all enum values.
- [ ] Independently annotate and validate category labels before scoring classification accuracy.
- [x] Run one approved live PDF inference and verify schema, arithmetic, usage and reply-reported cost. See the [Stage 5B report](BRIDGE_LIVE_INFERENCE_REPORT.md).
- [ ] Review the two review-field mismatches before persisting the result into the processing job state and authorizing routing. Verify images in a separately authorized test.
- [x] Initialize Git repository, dependencies, secrets template, unit tests. See [foundation report](FOUNDATION_REPORT.md).
- [x] Implement and mock-test Drive authentication, folder setup, discovery, metadata, download and movement. See the [Drive guide](GOOGLE_DRIVE_INTEGRATION_GUIDE.md).
- [x] Verify the dedicated Drive folder, live refresh, concurrent and repeated setup, synthetic upload/discovery/download, and move reconciliation. See the [Stage 4B evidence](DRIVE_INTEGRATION_VERIFICATION_REPORT.md#stage-4b-live-drive-results).
- [x] Prepare the offline OAuth consent helper and mock-test Drive folder guards. See the [Stage 4A pre-consent report](DRIVE_INTEGRATION_VERIFICATION_REPORT.md).
- [x] Use the operator-authorized dedicated-account OAuth token for the synthetic Drive check.
- [x] Define dual intake and update the public status and data disclosures. See [architecture](ARCHITECTURE.md).
- [ ] Complete the direct Drive workflow and the approved live Bridge PDF smoke test before expanding Gmail implementation.
- [ ] Implement optional Gmail intake with separate OAuth, attachment filtering, durable checkpoints, upload reconciliation, and independent retries. Test that mailbox failures leave direct Drive intake available.
- [ ] Verify cross-channel provenance and SHA-256 deduplication with competing Gmail and direct Drive sightings. Verify different-byte business duplicates and corrected invoices through the shared workflow.
- [x] Implement and mock-test the Bridge adapter and single-call smoke command. See the [Bridge adapter report](BRIDGE_API_IMPLEMENTATION_REPORT.md).
- [ ] Verify multimodal workload execution, then configure a practice-only baseline and obtain approval for an estimated run.
- [ ] Evaluate alternatives and held-out cases; record actual recommendation and costs.
- [ ] Publish Live Name if justified; test batch compatibility and fallback path.
- [ ] Implement SQLite state machine, batch orchestration, validation and Drive routing.
- [x] Implement the initial SQLite identity, claim, submission intent and uncertain-state recovery primitives. See the [concurrency results](CONCURRENCY_VERIFICATION_REPORT.md) and [recovery limitations](FAILURE_RECOVERY_REPORT.md).
- [ ] Verify all [idempotency and recovery activation gates](IDEMPOTENCY_AND_CONCURRENCY_CONTRACT.md) before wiring or enabling automated processing.
- [ ] Test malformed JSON, null fields, incorrect totals, duplicates, prompt injection, timeouts, 429, insufficient balance, partial batch failure, restart recovery and overlapping schedules.
- [ ] Deploy single container on Coolify with persistent storage; test health and recovery.
- [x] Prepare the container data directory, non-root ownership, and [Coolify configuration](COOLIFY_DEPLOYMENT_GUIDE.md) for review.
- [x] Prepare architecture and README for public review.
- [x] Prepare and verify local homepage, privacy policy and terms for OAuth branding. See the [branding report](GOOGLE_OAUTH_BRANDING_REPORT.md).
- [x] Finalize branding navigation, sharing metadata, policy disclosures and local screenshot evidence.
- [x] Publish the MIT repository on GitHub and verify the branding links, public docs, and commit history. See the [publication report](GITHUB_PUBLICATION_REPORT.md).
- [ ] Approve and validate the Coolify deployment, DNS and HTTPS before publishing OAuth branding.
- [ ] Produce benchmark report and demo recording.

## Mandatory processing activation verification

| Requirement | Automated evidence needed before activation |
| --- | --- |
| Business-level duplicates and corrections | Submit different files for the same normalized supplier and invoice number. Flag duplicate candidates while preserving deliberately corrected or revised invoices and their relationship to the originals. |
| Claims across processes | Race separate processes against the same database. Verify one claim, stale-worker rejection, lease expiry, and database constraints under WAL, busy timeout, and contention. Assert that remote calls occur outside write transactions. |
| Scheduler overlap | Overlap scheduled, manual, and retry entry points. Verify the job limit and backpressure, and that all entry points respect durable claims. |
| Durable batch handling | Persist submission intent, remote IDs, and result correlations. Simulate repeated results, ambiguous acceptance, restart, and reconciliation without another billable submission. |
| Recovery at every boundary | Inject crashes around intent, remote acceptance, extraction persistence, validation, and Drive movement. Verify recovered state, correct retry boundaries, and no duplicate records. |
| Independent retries | Fail extraction, validation, and routing separately. Verify retries resume at the failed stage and that a routing or validation failure sends no further inference request. |
| Uncertain provider outcomes | Simulate a billable request accepted before timeout. Verify quarantine, no blind resubmission, and an operator-visible reconciliation path. Document provider guarantees and where exactly-once execution remains unverified. |
| Persistent audit | Verify an audit record for each attempt and transition, including known identifiers, costs, and outcomes, without secrets or document bytes in logs. |

The 61 local tests cover the job repository and mocked adapter behavior. Live processing remains disabled until the remaining cases above pass.

## Evidence log template
Date | stage | command/request (redacted) | expected | actual | pass/fail | artifact | next action

## Suggested repository
`app/bridge_client.py`, `app/drive_client.py`, `app/batch_processor.py`, `app/schemas.py`, `app/financial_validator.py`, `app/repository.py`, `app/scheduler.py`, `app/main.py`, `evaluation/invoices/`, `evaluation/expected_answers/`, `evaluation/examples.jsonl`, `tests/`, `reports/`, `Dockerfile`, `docker-compose.yml`, `.env.example`, `README.md`.

## First Codex task
Read the documentation. Inspect repository. Create foundation and tests with mocked external calls, plus a dataset manifest and generator plan. Do not make paid calls or deploy. Report files changed, test results, unresolved contracts and next step. Stop at the first gate for review.

## Stage 5C review

- [x] Implement local receipt import, Decimal checks and Human Review routing.
- [x] Verify concurrent routing and failure recovery with mocked Drive. Full suite reported 69 passed.
- [x] Update public contact and developer attribution.
- [x] Verify one approved live move to Human Review and replay with zero move calls, one stored extraction and unchanged PDF SHA-256.
- [ ] Approve release, commit, push and redeploy.

## Stage 5D release

- [x] Prepare credential-free public website, test the controlled-pilot release and prepare private demonstration materials.
- [ ] Verify published main and the separate Coolify redeployment.

## Stage 5E review

- [x] Implement local dashboard, request preview, approval and bounded manual Drive-to-Bridge workflow.
- [x] Verify routing, replay, uncertain submission recovery and request limit with mocks. Full suite reported 82 passed.
- [x] Prepare a separate synthetic clear invoice and recording sequence.
- [ ] Approve and execute one unified live run, then verify byte-identical duplicate replay.

- [x] Document the proposed invoice exception taxonomy, trusted-record dependencies and schema migration gates. See the [exception roadmap](INVOICE_EXCEPTION_ROADMAP.md).

## Stage 6A review

- [x] Assess repository, map dependencies and implement reusable intake, processing and structured exception decisions.
- [x] Verify additive data migration, fenced claims, provenance, business-duplicate review and mock recovery. Full regression suite reported 98 passed.
- [ ] Review Stage 6A and proceed to authenticated portal and upload ingestion. See the [interactive product plan](INTERACTIVE_PRODUCT_PLAN.md).

## Stage 6B local intake review

- [x] Verify local sign-in, role boundaries, session expiry, workspace-scoped upload, queue views and downloads.
- [x] Enforce three PDFs per upload, five MB and five pages per document locally.
- [ ] Enable deployed access only after verified reviewer quota and budget reservations, retention, kill switch and private worker controls. See the [reviewer release contract](REVIEWER_PORTAL_RELEASE.md).

## Runtime and financial monitoring

- [x] Wire portal runtime accounts, session policy, rotation and upload limits.
- [x] Implement the shared reservation ledger, reviewer usage views, administration filters and kill switch.
- [x] Use response-based expenditure reports with date and provenance filters. Keep provider account and billing APIs out of scope.
- [ ] Verify conservative release estimates, retention cleanup, native batch transport and restart settlement before enabling live reviewer inference.

See [release integration verification](RELEASE_INTEGRATION_VERIFICATION.md) for runtime setup, mock results and external approval gates.

## Remaining release integration

- [x] Remove monetary admission locks while preserving expenditure history and document quotas.
- [x] Implement runtime limits, Gmail intake, native batch, private worker, reviewer PDF expiry and Compose preparation.
- [ ] Verify native PDF batch compatibility, unified live direct inference, dedicated Gmail OAuth/read and Docker runtime behavior through their separate gates.
- [ ] Approve public publication and production deployment after local review.

## Execution inspector review

- [x] Instrument source intake, shared claims, processing, decisions, guarded outcomes and native batch state.
- [x] Verify persisted replay, authenticated SSE cursor resume, workspace isolation and responsive drawer.
- [ ] Observe the new trace layer during approved live integration canaries. See [execution inspector verification](EXECUTION_INSPECTOR.md).

## Trigger controls review

- [x] Implement and verify local administrator manual operations and reviewer direct queueing with the existing scheduled worker.
- [x] Correlate trigger provenance, duplicate sightings and operation execution status in the inspector.
- [ ] Enable and observe live triggers after integration and deployment approval. See [execution triggers](EXECUTION_TRIGGERS.md).

## Gmail discovery and noise filtering

- [x] Add bounded discovery, checkpoints, local validation and relevance screening, cross-channel Drive handoff, and source-specific traces.
- [ ] Verify approved live Gmail discovery, replay and Drive routing on the dedicated integration account. See [Gmail intake verification](GMAIL_INTAKE_VERIFICATION.md).

## Reviewer Drive storage

- [x] Implement private per-workspace Drive provisioning, storage handoff, scoped proxy access, routing and retention.
- [ ] Approve dedicated reviewer OAuth, verify real folder isolation and cleanup, then approve controlled live reviewer inference. See [reviewer Drive storage](REVIEWER_DRIVE_STORAGE.md).

## Scheduler acceptance

- [x] Verify actual scheduled task wiring without browser sessions, manual Drive with scheduling off, and delayed portal uploads using mocks.
- [x] Verify administrator Drive dashboard results and native batch schedule gating with mocks.
- [ ] Confirm hosted restart and approved live scheduled discovery and batch runs. See [scheduler acceptance](SCHEDULER_ACCEPTANCE.md).

## Release acceptance

- [x] Separate administrator Drive and Gmail queue admission from direct queue processing.
- [x] Connect the administrator shared Drive queue to native batch settlement and routing.
- [ ] Complete the approved live gates and hosted acceptance checks in the [release acceptance report](RELEASE_ACCEPTANCE.md).
- [ ] Publish the audited release and update recorded demonstration evidence after hosted verification.

- [x] On 6 December 2026 the operator's PowerShell output confirmed that the separate Gmail OAuth client and saved token exist and that live token refresh succeeded. The credential paths are ignored and untracked. Gmail discovery and Drive handoff remain separate live checks.

- [x] Verify isolated live Gmail screening and fixture hash. See [Gmail verification](GMAIL_INTAKE_VERIFICATION.md).

- [x] Verify one live Gmail-to-Drive transfer, byte integrity, canonical job, provenance and zero-upload replay.

- [x] Verify one live Gmail email with two eligible PDFs and one irrelevant PDF, including hashes, separate jobs, replay and scoped Drive rediscovery.
- [x] Verify a controlled autonomous discovery tick with the normal Inbox PDF query. See [the Gmail verification report](GMAIL_INTAKE_VERIFICATION.md).

The isolated scheduled-discovery harness is prepared and its mock dry run passed. It uses the application Scheduler tick and production Gmail Inbox PDF query with a fixed window. The guarded read-only callback verifies a sole candidate's Message-ID after discovery and then checks the PDF hash. The replay uses the saved checkpoint and cached Gmail responses. The full suite passed 148 tests. The subsequent live result is recorded below.

The isolated live Gmail scheduler canary for the 6 December 2026 synthetic delivery query found one candidate using the normal Inbox PDF policy within the fixed test window. The supplied Message-ID matched only after discovery. The scheduled tick inspected one attachment and classified one invoice as eligible. The PDF matched the recorded practice fixture invoice-018 SHA-256. SQLite recorded the scheduled trigger, Gmail discovery and download, validation, fingerprinting and relevance events. A restarted scheduler replay used cached Gmail responses and the persistent checkpoint, recorded previous=1 and inspected=0, and created no jobs. The check ran without a dashboard. It made zero Drive uploads and zero Bridge requests. The canary used the production scheduler and Gmail intake with a guarded read-only callback. Continuous scheduling and the hosted production worker remain pending.

- [x] Audit reviewer OAuth, owner-only Drive storage, portal isolation, quota reservations and retention paths.

- [x] Verify reviewer Drive OAuth identity, private root, live storage, protected download and replay across two synthetic workspaces.

- [x] Verify controlled live reviewer retention, redaction, usage preservation and replay.
- [ ] Approve one complete live direct invoice run through the portal and worker. See the [release checklist](RELEASE_ACCEPTANCE.md).

- [x] Preview the isolated reviewer portal direct run and verify model pricing.

- [x] Verify live reviewer inference, Human Review routing, protected downloads, duplicate replay and local persistence. See [reviewer direct verification](REVIEWER_DIRECT_VERIFICATION.md).
- [ ] Prepare the administrator direct canary and request a separate single-call approval.

## Portal interface refinement backlog

Cover authentication, administrator and reviewer dashboards, human-readable job states, worker health, visible quota and retention information, drag-and-drop upload, and readable invoice details. Improve the Under the Hood timeline with a live connection state, queue delay, worker duration and inference latency, a compact model/token/cost summary, and less repeated metadata. Preserve persisted events, cursor replay and responsive desktop, tablet and mobile layouts. The document allowance is consumed at inference admission.

### Authenticated invoice details

- Use a shared administrator and reviewer details page with role-appropriate workspace authorization. Retain the existing authenticated JSON response as the machine-readable API. Provide optional view and copy actions for authorized raw JSON in a collapsed technical section.
- Show invoice number, filename, status, supplier and tax ID, issue and due dates, currency, category, line items, subtotal, extracted rate, tax and total. Show missing and ambiguous fields clearly.
- Present financial checks and readable exception reasons, AI review flags and reasons, the independent backend decision, review priority, and final routing destination. Distinguish an extracted-value discrepancy from an error confirmed on the original.
- Offer an authenticated PDF preview and protected download. Show source, processing mode, model, reported cost, input and output and total tokens, inference latency, queue waiting time and observed processing duration. Link the selected invoice to Under the Hood and derive display values from persisted evidence.
- Keep private storage IDs, credentials and internal billing attempt identifiers out of responses and presentation. Verify desktop, tablet and mobile layouts, cross-workspace denial, expired originals and raw JSON access.
- Deliver in the dedicated pre-release frontend refinement stage after the current acceptance checks.

- [x] Preview the existing Gmail-origin administrator job, current model pricing and isolated manual operation.

- [ ] Complete the mandatory customer-facing portal usability gate after the live backend checks. See [acceptance criteria](RELEASE_ACCEPTANCE.md#mandatory-portal-usability-acceptance-before-release).

- [ ] Verify deterministic plain-language invoice interpretation in the pre-release portal stage, including zero-request rendering and truthful treatment of multiple taxes. See [acceptance criteria](RELEASE_ACCEPTANCE.md#mandatory-evidence-based-invoice-interpretation).

- [x] Verify one live Gmail-origin administrator direct inference, Processed routing, protected download, canonical CSV and duplicate replay.
- [ ] Verify native PDF batch preflight and obtain single-batch-item approval.

### Execution selection and historical records

- [ ] Label executions with supplier and invoice reference when known. Show original source, filename and status as secondary information. Use Administrator Workspace as the administrator view title.
- [ ] Show the saved result for earlier invoices without detailed stage events. Explain that detailed tracking was unavailable for that run. Preserve genuine later events and never reconstruct a historical timeline from the saved result.
- [x] Restore Arovia's historical protected administrator download from the verified Human Review original.

- [x] Reverify administrator protected originals, canonical CSV and cross-channel duplicate evidence.
- [x] Complete read-only native PDF batch envelope preview.

### Mandatory execution timing presentation

Group persisted events by individual operation or attempt. Show document history span and duplicate sightings separately from manual wait, worker time, Bridge inference and routing. Preserve start and completion semantics. Rivermark's observed history span was 37,214,860 ms. Its durable manual operation waited 769 seconds and ran for 21 seconds at one-second timestamp resolution. The claim-to-completion interval was 16,007 ms, including 2,399 ms Bridge inference and a 5,261 ms recorded routing span. The older Arovia record shows only saved results and actually recorded events.

- [x] Prepare a single-POST native batch guard and record current derived batch pricing.

- [x] Submit and persist the one approved native batch item.

- [x] Verify completed native PDF batch, deterministic Human Review routing, protected download and zero-work reconciliation replay.
- [ ] Verify native workload preflight and secure separate approval for paid execution.
- [ ] Confirm actual batch billing if Bridge exposes a scoped reconciliation field.


## Stage 7A workload preflight

Saved Bridge task schema and model verified through GET requests. All 20 fixture hashes verified locally and 13 practice cases prepared offline. Baseline evaluation awaits the provider grading, request and pricing checks in the [preflight report](BRIDGE_WORKLOAD_PREFLIGHT.md).


## Stage 7B baseline readiness

Separate configuration saved and verified. Pilot correction, practice import, grading and baseline-only provider controls remain open. Offline scoring is covered by the regression suite. [Baseline readiness](BRIDGE_BASELINE_READINESS.md)


## Stage 7C

Local portal refinement and deterministic interpretation implemented. Production acceptance still requires secure hosted configuration, worker heartbeat and restart validation. [Workload decision](BRIDGE_WORKLOAD_DECISION.md)

Local Stage 7C regression suite reported 154 passing tests. The targeted portal check and eight screenshot captures are summarized in [portal acceptance](PORTAL_LOCAL_ACCEPTANCE.md).


## Stage 8A

Corrected the saved Zaveli interpretation and refined keyboard access to the inspector. Hosted verification and publication remain approval-gated. See the [Stage 8A publication and Coolify runbook](STAGE_8A_RELEASE_RUNBOOK.md).

[Stage 8A local verification](STAGE_8A_LOCAL_VERIFICATION.md) records 155 passing tests and the hosted checks still open.


The mandatory natural-language report check is recorded in [invoice report acceptance](INVOICE_REPORT_ACCEPTANCE.md).


## Stage 8B presentation

The isolated UI branch refreshes the existing portal and the public palette. See [UI acceptance](STAGE_8B_UI_ACCEPTANCE.md) and [design rules](UI_DESIGN_RULES.md).


Keep paginated channel outcomes, workspace totals and filtered ledger usage explicitly scoped. See [dashboard metric availability](DASHBOARD_METRIC_AVAILABILITY.md).


Keep contextual invoice actions separate from business overview and administrative monitoring. See [ingestion history UI](INGESTION_HISTORY_UI.md) for exact history coverage.


The Stage 8B sidebar monitor supersedes the earlier contextual-only placement. See [live execution monitor](LIVE_EXECUTION_MONITOR_UI.md) for placement, stream evidence and active-list limits.


Reviewer presentation shares the administrator visual shell while remaining workspace scoped. See [reviewer workspace acceptance](REVIEWER_WORKSPACE_UI.md) for exact metric and history coverage.

### Stage 8B final visual review

- [x] Implement independent frontend pages, financial tables and reports, a reviewer allowance card, and grouped execution events.
- [ ] Approve the consolidated visual review before beginning Stage 8C. See the [Stage 8B acceptance report](STAGE_8B_UI_ACCEPTANCE.md#final-visual-review-corrections).
- [ ] Separately authorize Stage 8C coverage for all-time successful invoice value by currency and outcome counts, invoice summary dates and amounts, workspace-wide duplicate history, and authorized active execution discovery across invoice pages.

## Stage 8C analytics and observability

- [x] Add read-only workspace aggregation, currency totals, ledger breakdowns, canonical ingestion comparisons, duplicate activity, active discovery, execution history and recorded scan retrieval.
- [ ] Approve the consolidated Stage 8C acceptance evidence.
- [ ] Separately approve any future additive scan recording or indexes. Hosted acceptance remains pending.

See the [API contract](STAGE_8C_ANALYTICS_API.md) and [verification report](STAGE_8C_VERIFICATION.md).

## Stage 8D final local gate

- [x] Implement additive scan and Gmail attachment observation records for future worker runs.
- [x] Reconcile the historical canary, job and ledger dataset coverage without changing billing.
- [ ] Approve the consolidated local candidate before publication, migration rehearsal on the hosted volume and Coolify deployment.

See the [verification report](STAGE_8D_VERIFICATION.md).

### Stage 8D visual addendum

Applied review feedback to cost terminology and scope, missing and zero values, historical execution labels, date rendering, token formatting and Processing navigation. The final bundle reflects the addendum. See the [local acceptance](STAGE_8D_VERIFICATION.md).

## Stage 9A release candidate preparation

- [x] Freeze product development at `de21be0` and verify regression, remote ancestry, Git history, Docker context and synthetic migration.
- [x] Prepare publication commands, Coolify configuration, rollback and hosted acceptance.
- [ ] Obtain final visual approval and complete Docker runtime and restored-volume rehearsal.
- [ ] Obtain publication approval before any push. Hosted deployment and activation remain separate gates.

See [release evidence and runbook](STAGE_9A_RELEASE_PREPARATION.md).

### Final visual approval recorded

On 8 December 2026 the reviewer accepted the representative administrator and reviewer dashboards, independent navigation, financial and Wekoya cost presentation, invoice interpretation, scan history and Under the Hood views in the 79-screenshot archive for `de21be0`. Feature development and the UI remain frozen. Docker build, restored-volume migration rehearsal, publication approval, and hosted acceptance remain open.

### Public product documentation

The README, architecture diagram and website describe the implemented system in present tense. See [release acceptance](RELEASE_ACCEPTANCE.md) and [release preparation](STAGE_9A_RELEASE_PREPARATION.md) for verification results and hosted gates.

The hosted demonstration configuration includes all three administrator intake channels, with live inference separately gated. See [infrastructure](ARCHITECTURE.md#hosting-infrastructure) and [hosted profile verification](STAGE_9A_RELEASE_PREPARATION.md#hosted-demonstration-profile).

The production demonstration profiles define five-minute Drive and Gmail scans, five-second queue polling and authenticated administrator and reviewer uploads. Hosted deployment and integration acceptance are tracked in the [runbook](STAGE_9A_RELEASE_PREPARATION.md#production-configuration-and-credential-installation).

## 9 December 2026 Coolify startup diagnosis

The first Compose build succeeded, and web exited during account provisioning because both configured passwords fell below the minimum length. Both failed images contained exact values for the three old account and session secrets. Replacements were prepared privately and runtime-only scope must be set in Coolify before the next build. The shared volume and OAuth mounts passed the targeted inspection. See [startup incident](STAGE_9A_RELEASE_PREPARATION.md#9-december-2026-startup-incident).

On 9 December 2026, the production Drive journal was bound to the seven existing administrator workflow folders. Hosted manual Drive and Gmail discovery completed with all inference disabled. The fresh-volume code path now binds existing folders before discovery when the journal is absent.

## 9 December 2026 continuous processing release gate

Authorized-source PDF admission, shared administrator budget reservations, and exact-byte batch fencing are implemented. Controlled hosted evidence on the previous build includes 3 routed source jobs, 3,332 tokens, NGN 2.90 reported and one unpriced batch item. Administrator jobs 2 and 4 passed a read-only admission preflight and remain queued. The continuous worker deployment retains disabled inference switches pending approval. See the [continuous processing runbook](STAGE_9A_RELEASE_PREPARATION.md#continuous-administrator-processing).

The full local regression suite passed 170 tests. Added coverage includes competing administrator reservations, daily and monthly limits, uncertain holds, later actual-charge reconciliation, bounded source admission and restart-safe batch routing.

Hosted continuous activation on 9 December 2026 produced two automatically routed administrator invoices. See the [hosted evidence and remaining issues](STAGE_9A_RELEASE_PREPARATION.md#9-december-2026-hosted-continuous-activation).

On-demand execution now uses the shared administrator Drive drain and a workspace-scoped reviewer queue operation. The hosted Compose overrides did not defeat Coolify’s shared environment injection. The worker now reads a mounted Wekoya key, and the updated Coolify profiles leave the shared value blank. Hosted scope verification and provider key rotation remain separate steps.

The final local suite passed 172 tests. The hosted manual check exposed a missing processing mode in canonical Drive rows. Regression coverage now exercises Process Now through the authenticated administrator endpoint with a Drive-backed job, plus mounted-key precedence and missing-file failure.

On 9 December 2026 the replacement Wekoya key passed authenticated, non-inference model discovery and was staged for worker startup. The coordinated release also moves portal authentication to a web-only mounted file. Global expenditure controls are absent. Account-level provider usage and hosted ledger figures have not been reconciled by provider request ID.

The full local suite passed 173 tests, including replacement passwords, old session invalidation and preserved workspace identifiers. The final Coolify profiles contain 72 runtime-only settings each. SQLITE_PATH was removed because no application entry point reads it.

## 9 December 2026 canonical inventory correction

The hosted baseline contained four administrator jobs and two reviewer jobs. The previous inventory API exposed eight and six rows respectively, and reviewer CSV exported six. Overview and administrator CSV were already canonical. Isolated regression fixtures reproduce the observed ingestion counts, financial totals, 11 new duplicate sightings and 31 routine scan rechecks. The narrowed change retains historical events and authorizes no new provider requests.

Full local regression: 174 passed in 92.61 seconds. Chromium checked the Duplicate Activity layout and category filter at 390, 768 and 1440 px. The correction requires an application rollout after approval and no environment import.

The operator accepted production commit `eb96405` on 9 December 2026 with four administrator and two reviewer invoices, 11 genuine duplicate sightings, 34 routine rechecks at verification and zero additional charges. CSV, workspace and credential isolation checks passed.

## 9 December 2026 expenditure visibility and billing investigation

The administrator Overview and Bridge Expenditure page now break down recorded platform, administrator and reviewer charges, estimates, tokens and settled attempts using the same ledger query. Reviewer reporting remains workspace-scoped. Local Chromium checked authenticated expenditure views and the public site at 390, 768 and 1440 px with zero inference calls. Publication and deployment are pending approval. [API contract](STAGE_8C_ANALYTICS_API.md) · [Provider investigation and proposed architecture](PROVIDER_BILLING_RECONCILIATION.md)

Local verification on Windows

- `python -m pytest -q tests/test_portal_analytics.py` reported 7 passed in 9.30 seconds.
- The first `python -m pytest -q` reported 173 passed and two failures because the default Python import path lacked the existing optional Google OAuth dependency. The full rerun with `.venv/stage4a` appended to Python's import path reported 175 passed in 102.02 seconds. The suite used local and mocked evidence.
- `python -m data.interview.expenditure-browser` passed synthetic administrator, reviewer and public site layout checks at all three viewport widths. The administrator filter results and keyboard focus on the scrolling table were verified. Screenshots are ignored.

## 9 December 2026 native batch settlement and Wekoya account snapshot

The operator reconciled NGN 27.73 across 12 requests at aggregate level. A confirmed NGN 0.87 batch charge awaits historical hosted writeback. Local read-only probes verified the provider batch status and the account summary contracts. Native batch polling now settles a matched single-item status charge against the original attempt. The optional worker-only account monitor provides a cached administrator snapshot. No hosted ledger write or deployment has been performed. [Billing evidence](PROVIDER_BILLING_RECONCILIATION.md) · [Release procedure](NATIVE_BATCH_ACCOUNTING_RELEASE.md)

- The first focused regression run reported 23 passed and two fixture failures. The multi-item fixture exceeded the existing administrator concurrency limit and the login fixture omitted its origin header. The first full run reported 181 passed and one fixture failure because sign-in returns HTTP 204. After correcting the fixtures, running pytest with the existing optional Google OAuth dependency under `.venv/stage4a` reported 183 passed in 100.64 seconds.
- `python -m data.interview.provider-account-browser` passed synthetic authenticated layout and access checks at 390, 768 and 1440 px with no inference. It verified an administrator account snapshot and reviewer HTTP 403 while retaining the expenditure breakdown checks.
- The isolated saved canary rehearsal applied the verified 87-kobo charge once with three live read-only status calls. The original receipt and the attempt and token counts were preserved.
- Docker CLI was unavailable locally. Static Compose YAML inspection verified the worker-only flag and credential mount. Hosted runtime validation remains a release gate.

## 9 December 2026 Coolify profile preparation

The nonbillable and final Coolify profiles each increased from 72 to 73 assignments. The local profile increased from 66 to 67 and the example retained 73. The final production profile enables account monitoring. All original private assignments were preserved byte for byte, every Coolify assignment retained its runtime-only directive and every Compose interpolation key is covered. Production remains pending operator confirmation of the saved profile and release authorization. [Hosted acceptance and rollback](NATIVE_BATCH_ACCOUNTING_RELEASE.md#coolify-preparation-and-hosted-acceptance)

`python -m pytest -q tests/test_provider_accounting.py tests/test_runtime_billing.py` reported 17 passed in 10.12 seconds. This configuration preparation used static Compose inspection. The 183-test full regression applies to the underlying implementation.

## 10 December 2026 global expenditure safeguards and cross-role concurrency protection

Implemented atomic global and per-role expenditure safeguards (`₦100`/`₦1,000` global, `₦50`/`₦500` administrator, `₦35`/`₦350` reviewer, `₦7` per-item reservation) and cross-role concurrency protection (`1` global concurrent invoice inference item) in the authoritative `usage.sqlite` ledger using `BEGIN IMMEDIATE` write locks across direct and native batch inference. Added additive `settled_at`, `usage_attempts_admission` index, and `job_deferrals` table with anti-spam deferral recording, dual-role restart recovery, WAT day/month rollover commitment protection, administrator **Expenditure Protection** view on Bridge Expenditure, strictly workspace-scoped reviewer expenditure allowances with generic `PLATFORM_CAPACITY` sanitization, and updated `compose.yaml`, `.env.example`, and 79-assignment Coolify profiles (four sensitive variables blank). Publication, Coolify profile import, and hosted acceptance remain pending approval. [Global expenditure safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md) · [Capability matrix](CAPABILITY_MATRIX.md)

### Pre-deployment safety review and documentation freshness audit

- Hardened post-dispatch HTTP `400, 401, 402, 403, 422, 429` error handling in `app/processing_engine.py` and `app/native_batches.py` to fail closed to `uncertain` whenever explicit confirmed `cost_ngn` is absent; reservations release only when deterministic local evidence proves zero HTTP dispatch occurred (`unsupported_or_empty_document` or pre-intent crashes).
- Verified equivalent 5 MB / 5-page document restrictions across Portal, Gmail, and authorized Drive intake alongside the 1,500-token output cap, and documented the bounded overrun ceiling for worst-case dense 5-page PDFs under the approved ₦7 reservation.
- Added authoritative [Capability Matrix](CAPABILITY_MATRIX.md), corrected outdated current-state statements in `app/public/privacy.html` and `docs/PORTAL_RUNTIME_AND_BILLING.md`, and added historical status notes to dated early-stage specifications without rewriting historical evidence.

Local verification on Windows (local and mocked; 0 live Wekoya requests, ₦0.00 charges):

- Full regression suite (`python -m pytest -q` with `.venv/stage4a` on `PYTHONPATH`) passed **234 tests** (+48 tests in `tests/test_global_safeguards.py`), including multi-thread and multi-process SQLite WAL admission contention, atomic batch rollback, exact daily/monthly kobo boundaries, WAT rollover, fail-closed HTTP `400/401/402/403/422/429` direct and batch handling, local pre-dispatch rejection release, billed error settlement, crash-between-response-and-settlement recovery, in-place pre-migration SQLite startup upgrades, non-billable availability, and reviewer isolation.
- Local Chromium responsive verification (Playwright verification harness) passed public homepage, privacy page, administrator Overview and Bridge Expenditure (`Expenditure Protection` + `Wekoya Account`), and reviewer Overview, `My Expenditure`, `My Invoices`, and deferred detail views at 390, 768, and 1440 px with zero page errors, zero horizontal overflow, verified keyboard table focus, HTTP 403 on admin endpoints for reviewers, and zero `BridgeClient.complete` calls.
- Static environment and Compose audit verified 79 unique assignments in `.env.example`, local `.env`, `.env.coolify`, and `.env.coolify.final`, 100% Compose interpolation coverage, runtime-only Coolify directives on every variable, blank sensitive fields, and clean `RuntimeSettings.from_env()` validation. Docker CLI remained unavailable locally; hosted container health and migration checks remain part of the rollout gate.
- Final pre-deployment documentation clarifications & readiness (documentation-only; zero code/schema changes): confirmed both roles implement `Process immediately` / `Next scheduled batch` upload selection locally while hosted native batch verification remains administrator-only (`₦0.87`); qualified modeled dense-PDF estimates (`~₦7.83`–`~₦9.68`) as estimates rather than guaranteed provider ceilings; documented the deliberate `GLOBAL_MAX_CONCURRENT_JOBS=1` unresolved-`uncertain` blocking trade-off and the distinction between additive schema compatibility and behavioral/financial rollback safety; updated `README.md`, `docs/ARCHITECTURE.md`, and `docs/CAPABILITY_MATRIX.md` with reusable enterprise reference positioning and proposed future Bridge native capabilities (Workloads, Live Names, fallback open questions, MCP). Consistent WAL-safe SQLite backup of all 6 hosted databases passed `PRAGMA integrity_check = ok` with 0 pending jobs, 0 outstanding commitments, 0 restarts, and unchanged `1e29aa3` production state (`₦8.70` hosted spend, `₦1,972.27` cached Wekoya balance); deployment remains paused awaiting explicit approval.

## Future Engineering Milestone — Bridge Native Evaluation, Model Optimisation and Lifecycle Management (Proposed · Not Implemented)

Recorded as the next post-freeze engineering milestone in [FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md](FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md). Not implemented, not executed as paid runs, and not a blocker for current rollout, final hosted acceptance, or demonstration:

- **Phase 1 — Formal baseline benchmarking:** Frozen 13 practice / 7 private held-out split; field-level, critical-field, complete-invoice, hallucination, schema, validation/routing, latency, token, and NGN cost baseline across direct and native batch (`95%` accuracy remains an unachieved target).
- **Phase 2 — Bridge native AI Tasks / Workloads:** Official API verification for workload registration, output contracts, NDJSON case imports (resolving Stage 7B pilot mismatch & PDF byte integrity), baseline configs, `/runs/estimate`, and dataset sizing without held-out contamination.
- **Phase 3 — Native model optimisation:** Controlled `adapt` runs comparing candidate models/prompts against explicit critical-field thresholds with pre-approved budgets.
- **Phase 4 — Live Names & configuration management:** Investigating `cfg:invoice-extractor` (or verified equivalent), versioning, zero-code model switching, contract validation, eligible automatic fallback, rollback, and direct + native batch PDF compatibility.
- **Phase 5 — Financial safety integration:** Verifying fallback billing, multi-attempt reservation sizing, `UsageLedger` caps/concurrency/quarantine preservation, batch charge reconciliation, and attribution under Live Names.
- **Phase 6 — Developer enablement:** Evaluating Bridge MCP (`https://wekoya-api.wekoya.tech/mcp`) workflows and documenting reusable customer deployment patterns.
- **Public homepage & README roadmap presentation (10 December 2026):** Added the responsive **Engineering Roadmap — Beyond Invoice Extraction** section (`Planned Development` badge, 6 cards, visible disclaimer, and direct GitHub link) to `app/public/index.html` and `app/public/assets/site.css`, enhanced `README.md` with a current-vs-planned capability table, and added homepage roadmap assertions to `tests/test_public_branding.py` without modifying inference logic, database schemas, expenditure controls, authentication, or `.env.coolify.final` (`79` assignments).

## 10 December 2026 · Production Rollout (`71a80ce`), Zero-Charge Hosted Acceptance & Formal Feature Freeze

- **Deployment:** Fast-forward pushed `1e29aa3..71a80ce` to `origin/main` after refreshing the WAL-safe OCI SQLite backup (`6` of `6` databases `PRAGMA integrity_check = ok`, `0` pending jobs/batches/commitments). Coolify webhook deployed both containers in `1m 10s` (`web` and `worker` `running (healthy)`, `Restarts = 0`, `SOURCE_COMMIT = 71a80ce`, zero tracebacks, existing persistent volume and service-scoped credential mounts preserved, all four shared sensitive env fields empty).
- **Zero-charge hosted acceptance (`0` live inference requests, `₦0.00` charges):**
  - **Additive SQLite migrations:** Confirmed `settled_at` column and `usage_attempts_admission` index on `usage.sqlite` and `job_deferrals` table across both workspace job databases (`PRAGMA integrity_check = ok`).
  - **Financial & inventory preservation:** Preserved `6` canonical invoices (`4` admin including Rivermark's `6` genuine duplicates, `1` internal transfer, `5` scan rechecks; `2` reviewer), `6` settled attempts, `6,739` tokens, `₦8.70` hosted spend (`₦5.50` admin, `₦3.20` reviewer), `0` unpriced, `0` outstanding commitments, `0` deferred jobs, and fresh cached Wekoya balance (`₦1,972.27` spendable, `₦27.73` 30-day usage, `12` requests).
  - **Safeguards & isolation:** Verified live HTTPS `/portal/admin/usage` reporting global `₦100`/`₦1,000` (`₦100.00` daily / `₦991.30` monthly remaining on `2026-12-10` WAT), `max_concurrent = 1` (`0 / 1` active), admin `₦50`/`₦500` (`10` daily submissions), and reviewer `₦35`/`₦350` (`5` daily uploads). Verified reviewer `/portal/state` returning strictly workspace-scoped remaining allowance (`₦35.00` daily / `₦346.80` monthly), zero leakage of admin/global/provider data, `401` on anonymous requests, and `403` on `/portal/admin/usage`, `/portal/admin/wekoya-account`, and `/portal/admin/operations`.
  - **Public site & roadmap:** Verified live HTTPS `/health` (`{"status":"ok"}`), `/`, `/privacy`, `/terms`, `/portal`, and `#roadmap` (**Beyond Invoice Extraction**, `Planned Development`, all 6 cards & SVG icons, disclaimer, HTTP `200` GitHub link) at **390, 768, and 1440 px** with zero console errors and zero horizontal overflow.
- **Formal Feature Freeze:** Application development is formally frozen on `71a80ce` (`234` passing automated tests locally). Further model benchmarking, native optimisation, Live Names, and MCP exploration remain cleanly documented as future milestone work in [FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md](FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md).

## 10 December 2026 · Minor UI Cleanup (`f0062fe`), Gmail Rehearsal & Financial Reliability Investigation (Read-Only · Pending Authorization)

- **Hosted verification of `f0062fe`:** Removed redundant Overview `Upload invoices` button (`app/portal.html`, `234` passing local tests). Both containers confirmed `running (healthy)`, `Restarts = 0`, `SOURCE_COMMIT = f0062fe`, credential mount isolation intact, and persistent state volume preserved.
- **Gmail multi-attachment rehearsal & financial reconciliation:** One 3-PDF rehearsal email (Meridale Print Works, Tavren Facility Services, Norvessa Office Supply) fanned out into three independent canonical jobs processed sequentially under `GLOBAL_MAX_CONCURRENT_JOBS = 1` (`+₦4.69` total: `₦1.57`, `₦1.56`, `₦1.56`). Live production state stands at **9 canonical invoices** (`7` admin, `2` reviewer; Reviewer Job #1 expired under 24h retention), **9 settled attempts**, **`10,084` tokens**, **`₦13.39`** hosted expenditure (`₦10.19` admin, `₦3.20` reviewer), `0` unpriced, `0` outstanding commitments, and `₦1,967.58` spendable Wekoya credit (`₦32.42` 30-day usage across `15` requests).
- **Completed read-only investigation & 9-invoice dry-run audit (`0` additional inference, `₦0.00`):** Documented all **18 confirmed issues** and exact file-and-line root causes in [FINANCIAL_VALIDATION.md](FINANCIAL_VALIDATION.md) and reference walkthroughs in [INVOICE_PROCESSING_EXAMPLES.md](INVOICE_PROCESSING_EXAMPLES.md), including comma-formatted monetary normalization, monolithic vs independent arithmetic checks (unmasking Tavren's `+₦1,500.00` VAT discrepancy and Ilavon's valid line/subtotal checks), Gmail NGN aggregation (`₦241,090.00 + 3 unavailable` → `₦457,590.00`), Revalo's `₦6,000.00` PDF discount contract/validator gap, Revalo's missing `₦0.87` reconciled batch charge in Details/Under the Hood/CSV (stale receipt lookup instead of `usage.sqlite`), `NOT_PAYABLE_MARKING` phrase-matching gap on Revalo/Arovia, natural-language date formatting, duplicate Bridge observations, persisted lifecycle timestamp availability across all 9 jobs, Gmail scan `manual_counts` shadowing defect, and Under the Hood WAT date/time accuracy.
- **Financial Reliability & Invoice Reconciliation Release — Locally Implemented & Verified (Pending Controlled Rollout & Hosted Acceptance):**
  - [x] Authorize and implement shared monetary/currency/percentage/date normalization (`app/financial_normalization.py`) and independent 4-state `Decimal` validation checks (`app/financial_validation.py`).
  - [x] Authorize and implement versioned v2 discount-aware extraction/validation contract (`app/invoice_contract.py`, `PROMPT_V2` in `app/background_worker.py`, v1 16-field contract preserved verbatim) and PDF + observation `NOT_PAYABLE_MARKING` detection (`app/invoice_policy.py`, `app/processing_engine.py`, `app/native_batches.py`). *(Live Bridge v2 extraction compatibility remains unverified pending a separately authorized live run.)*
  - [x] Authorize and implement workspace- and role-scoped authoritative `usage.sqlite` per-job cost lookup (`UsageLedger.job_expenditure` / `workspace_job_costs`) in Details, Under the Hood, `/portal/state`, and CSV exports (resolving Revalo's `₦0.87` reconciled native batch charge without workspace job-ID collisions).
  - [x] Authorize and implement persisted WAT processing timestamps (`Processed at` sortable column, full Details lifecycle timestamps, CSV export columns, separate `Revalidated at` via additive `revalidation_history`).
  - [x] Authorize and implement observation deduplication, Gmail scheduled-vs-manual scan status separation (`app/background_worker.py`, `app/portal.html`), and Under the Hood WAT date+time / winning-fence / active-refresh accuracy.
  - [x] Authorize and implement idempotent zero-inference historical revalidation utility (`app/historical_revalidation.py`, dry-run default) with operator-approved Option A SHA-256-verified PDF supplements (`extraction_supplements`), atomic CAS concurrency guards, reviewer expiry scrubbing, and operator runbook (`docs/HISTORICAL_REVALIDATION_RUNBOOK.md`).
  - [x] Expand automated regression suite to **`252` passing tests** (`+18` in `tests/test_financial_reliability.py`, `0` live calls), add mandatory reviewed dry-run plan binding (`--plan-file` + `--approve-plan-digest`, per-workspace atomic `BEGIN IMMEDIATE` execution with recoverable cross-workspace continuation), align `docs/HISTORICAL_REVALIDATION_RUNBOOK.md` CLI commands verbatim, enforce non-Drive reviewer retention scrubbing parity in `expire_portal_pdfs()`, preserve minimal hash-bound PDF payment-restriction evidence before cleared reviewer batch settlement (with fail-closed `require_document_evidence`), add 6 isolated synthetic reliability fixtures (`evaluation/reliability_fixtures/`) without touching the frozen 20-case benchmark, verify fresh retention-compliant WAL-safe production backup (`6/6` integrity ok, both reviewer records naturally expired & redacted, superseded pre-expiry backup securely disposed), pass isolated retention-compliant 9-invoice snapshot reviewed-plan dry-run/apply/replay (`7` eligible admin, `2` expired reviewer skipped, `0` Drive moves, `0` Bridge calls, `₦0.00`, Gmail Review `₦241,090.00 → ₦457,590.00`, Revalo `₦0.87`, `usage.sqlite` byte-identical at `₦13.39`), and pass local Playwright Chromium checks at 390/768/1440 px (`0` errors, `0` overflow).
  - [x] **Hosted zero-charge deployment acceptance of `bbbc3bc` (`10 Dec 2026, 01:32 PM WAT`, `0` live inference calls, `₦0.00`):** Coolify webhook deployed `bbbc3bc` (`f0062fe -> 952c2e0 -> bbbc3bc`) in `1m 12s`. Verified `web` and `worker` `running (healthy)`, `Restarts=0`, `SOURCE_COMMIT=bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733`, `0` tracebacks, persistent `/data` volume and credential mount isolation intact, `81` runtime-only Coolify env keys (`4` shared secrets blank), `6/6` SQLite `PRAGMA integrity_check = ok`, additive `extraction_supplements` (`0` rows) and `revalidation_history` (`0` rows) initialized cleanly, all `10` worker tasks `ok`, unchanged baseline (`9` canonical records = `7` admin + `2` redacted expired reviewer placeholders, `9` settled attempts, `10,084` tokens, `₦13.39` platform = `₦10.19` admin + `₦3.20` reviewer, `₦1,967.58` Wekoya balance, `0` outstanding commitments), live HTTPS API & Playwright (`390/768/1440 px`, `0` errors, `0` overflow, sortable `Processed at (WAT)`, Revalo `₦0.87` in Details/Under the Hood/CSV, Gmail Review `₦457,590.00` via normalized read path, deduplicated observations, `403` reviewer isolation), and generated the read-only production dry-run plan artifact (`plan_digest = 7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7`, `7` eligible admin, `2` skipped expired reviewer, `1` Revalo supplement, `0` Drive moves, `post_dryrun_zero_writes_verified = true`).
  - [x] **Production Historical Revalidation Apply & Mandatory Idempotent Replay on `bbbc3bc` (`10 Dec 2026, 02:20 PM WAT`, `0` Bridge calls, `₦0.00`):** Executed the exact reviewed production plan (`plan_digest = 7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7`, `--actor operator`) on OCI. Updated `7/7` eligible administrator invoices (`revalidated_at = 1796908802`), recorded `1` verified Revalo `₦6,000` PDF discount supplement (`6/6` Revalo checks passed, `₦0.87` cost), confirmed Tavren `+₦1,500` VAT diff and Zaveli `+₦2,140` VAT diff, skipped both retention-expired Reviewer records untouched, verified mandatory idempotent replay (`overall_status = "already_current"`, `applied = 0`, `0` duplicate history/supplement rows), confirmed `usage.sqlite` byte-identical (`9` attempts, `10,084` tokens, `₦13.39` total, Gmail Review `₦457,590.00` with `0` unavailable, not double-counted), `6/6` SQLite `PRAGMA integrity_check = ok`, verified live post-apply HTTPS APIs, and securely removed `/tmp/reval-plan.json`.
  - [x] **Source-Available Licensing Transition & Public `/license` Page (local commit `9acb639` directly on top of `bbbc3bc`):** Transitioned post-`bbbc3bc` commits to `Bridge Invoice Intelligence — Source-Available Evaluation Licence v1.0` (`LICENSE`, `pyproject.toml`), preserved verbatim historical MIT licence in `LICENSES/LICENSE-MIT-HISTORICAL.txt` (commits through `bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733`), documented third-party dependency notices in `LICENSES/THIRD_PARTY_NOTICES.md`, added public `/license` route (`app/public/license.html`, `app/main.py`) verified character-for-character against `LICENSE`, added homepage `Source-Available Software` callout and consistent `Software Licence` footer links across `/`, `/privacy`, `/terms`, `/license`, and `/portal`, and expanded `tests/test_public_branding.py`.
  - [x] **Reviewer Workspace Expired Document Visibility & Retention UX (local candidate sequenced strictly on top of `9acb639` under `Source-Available Evaluation Licence v1.0`, `256` passing tests, `₦0.00`):** Excluded retention-expired Reviewer documents at the backend query/API level across `/portal/state`, analytics, queues, search/sort/pagination, and `/portal/report` CSV exports (both Drive-backed and non-Drive local workspaces); enforced `HTTP 404` on direct `/portal/documents/{id}`, `/pdf`, and `/traces/{ref}`; added non-sensitive `active_documents` / `expired_documents` counts, clear 24-hour empty state, and active `Expires at (WAT)` timestamps in Details while preserving `usage.sqlite` historical expenditure (`₦3.20`, `2` attempts), allowances, duplicate protection, and Administrator retention. Verified locally with **`256 passed`** pytest tests and local Chromium checks across `/`, `/privacy`, `/terms`, `/license`, and `/portal` at `390`, `768`, and `1440 px` (`0` errors, `0` overflow).
  - [ ] Authorize push & Coolify deployment of the sequenced source-available licensing + Reviewer Retention UX candidate, separately authorize controlled live Bridge v2 extraction & fresh Gmail/Drive rehearsals, publish final GitHub release, and restore formal feature freeze.


### Stage 9B.8 — historical V3 dry-run (12 December 2026)

- [x] Restore established read-only OCI access; verify the hosted release and create a restricted six-database SQLite online-backup snapshot. Six integrity checks passed; seven Administrator PDFs matched canonical hashes; two expired Reviewer tombstones remained content-free.
- [x] Run the deployed V3 dry-run against the isolated snapshot. Seven Administrator records were evaluated; two expired Reviewer records were skipped; zero inference requests or additional expenditure occurred.
- [ ] Approve or apply the generated plan. It is not approval-ready: the verified source outcomes differ from some expectations, the plan omits original extraction hashes, and it binds only a 12-character release commit prefix. No production correction was applied. Live V3 compatibility remains unverified. Private evidence is recorded in the ignored Stage 9B.8 checkpoint.

### Final combined release acceptance (13 December 2026; local candidate)

- [x] Production read-only audit and fresh isolated six-database snapshot complete. Current baseline: 12 attempts, 14,051 tokens, NGN 19.10. All six databases passed integrity and foreign-key checks; manifest verified.
- [x] Candidate dry-run covers 10 Administrator records and two expired Reviewer tombstones. Synthetic classification and proposed validation outcomes are separate; eight proposed Passed, one Failed, one Uncheckable; two retention-expired Reviewer records skipped. The Kestrel source PDF supports a 10% pre-tax discount; all six proposed arithmetic checks pass while synthetic routing remains Human Review. Zero Bridge calls, zero additional expenditure and no live writes.
- [x] Active `review` policy and empty allowlist confirmed in live web/worker runtime and local environment profiles. Compose defaults to `review`; its omission of the optional allowlist variable leaves that value empty. No Compose, environment or Coolify changes required.
- [x] Synthetic policy notices now appear on manual upload, Gmail and Drive scan controls. Rendering follows the active policy enum from the authenticated admin operations endpoint.
- [x] Authenticated isolated Chromium verified 44 Administrator, Reviewer and public views at 390/768/1440 px, including keyboard Tab/Enter navigation to the Gmail and Drive channel views; no horizontal document overflow or unexpected browser errors; CSV consistency passed; zero provider calls. This is local verification, not hosted production UI verification.
- [x] Full regression after the final notice/API regression: **342 passed in 168.08s**. Earlier planner-only suite passed 340.
- [ ] Amend the local candidate commit with the final UI notice and regression, then regenerate the isolated revalidation plan against that exact release identity. The current plan is not to be applied.
- No live revalidation, inference, push, deployment or Coolify change. Keep release approval blocked until the final regression and commit-bound plan are complete; no production write is authorized.
### 14 December 2026 — CSV export action field correction (local candidate)

- Corrected the CSV `Required next action` column to use the same saved invoice interpretation and evidence supplements as dashboard details. Review explanations remain separately exported.
- Existing isolated production snapshot comparison: all 10 Administrator CSV rows match canonical state; review reasons and recommended actions match state/detail views for 10/10 records. Local endpoint contract returned HTTP 200, `text/csv`, and an attachment header. Snapshot files matched all 8 manifest hashes. Its checkpoint predates the separately completed historical correction; this export check did not repeat or alter revalidation.
- Full regression with existing `.venv/stage4a` on `PYTHONPATH` and test-only `SOURCE_COMMIT=9f72908a20afc9f3ba958d745bb8f4f36d5b27dc`: **342 passed in 171.93s**. No provider request, production write, push or deployment. Hosted endpoint response remains pending.

### 14 December 2026 — Final rehearsal and inspector candidate review

- Operator-provided hosted evidence reports release `791ddea6fb6d108b177258f96911be57cc31da56` healthy on web and worker, with `/health` ok, and reports the CSV correction verified against all 10 corrected Administrator invoices. This is supplied evidence, not an independent hosted query from this local run.
- Operator-provided rehearsal evidence: Gmail 3 unique (3,967 tokens, ₦5.71); Google Drive Cendrix, Solberg and Orvellan 3 unique (4,093 tokens, ₦6.21); matching Manual Upload submissions 3 duplicates (0 additional inference/tokens/cost). Platform result: 15 attempts, 18,144 tokens, ₦25.31; Administrator 13 / 15,895 / ₦22.11; Reviewer 2 / 2,249 / ₦3.20. All 15 priced, no reservations or uncertain holds. Wekoya screenshot: ₦1,955.66 credit, ₦44.34 charges, 21 requests.
- Provider snapshot freshness assessment: code labels the account snapshot current for up to 30 minutes and coalesces successful refreshes at 15 minutes. Mocked tests verify cache/coalescing, stale status, prior-snapshot preservation on provider failure, and admin-only access. Supplied timestamps show refresh from 07:59:32 to 08:15:11 WAT, then exact agreement with Wekoya; this indicates delayed polling, not an established persistent failure. No provider-account code change is justified by current evidence.
- Under the Hood local candidate fixes operation-to-job event correlation, retains completed results and waits for all linked jobs to finish. Targeted repository/API/presentation/operator tests previously passed 22; local mocked Chromium covered two correlated jobs at 390/768/1440 px. Full local regression rerun using `.venv/stage4a` and test-only `SOURCE_COMMIT=791ddea6fb6d108b177258f96911be57cc31da56`: **344 passed in 162.86s**. Tracking coverage includes scheduled Gmail/Drive, Process Now, manual upload and duplicate sightings; native batch trace stages; direct invoice Inspect buttons; workspace-scoped inspector history, admin-only operator actions, shared worker locking, reviewer duplicate quota and provider snapshot boundaries. Relevant cases include `test_manual_process_now_routes_shared_admin_and_scoped_reviewer_jobs`, `test_scheduled_drive_without_browser_and_later_admin_result`, `test_administrator_shared_drive_native_batch_routes_original`, `test_native_batch_restarts_and_handles_partial_results`, `test_portal_history_cursor_sse_and_workspace_isolation`, `test_reviewer_isolation_and_admin_expenditure_protection_api`, and `test_account_snapshot_is_private_bounded_and_cached`. No inference or hosted write occurred.
- Release status: local code/doc candidate only. No commit, push or deployment in this review. Hosted verification of this inspector candidate is still outstanding.
