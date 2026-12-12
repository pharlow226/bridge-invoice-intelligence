# Stage 9B Progress and Pre-Push Safety Gate

## Corrective implementation checkpoint (12 December 2026)

Requirements traceability found two blockers in candidate `68911ffc11b7f868cfa3e958490616fb1cc3270c`; that candidate remains blocked from push and deployment. The local corrective working tree now:

- Separates verified source-document classification evidence from preserved model observations in `app/financial_normalization.py::classify_document` and `app/invoice_policy.py::decide`. Unverified or unusable evidence remains `UNKNOWN`, produces `SYNTHETIC_EVIDENCE_UNVERIFIED`, and routes to Human Review. Supplement acceptance requires verified-PDF provenance, a page, matching canonical SHA-256 and supported verification metadata.
- Requires both `INVOICE_SYNTHETIC_POLICY=allow_demo` and the configured server-designated demo reviewer identity. `ProcessingEngine` receives the server-derived authorization; `NativeBatches.submit` saves it in durable batch intent and `_settle` restores it after completion/recovery. Historical revalidation reconstructs the configured reviewer identity; administrator and legacy contexts remain false.
- Saves independently extracted classification evidence before reviewer batch staging bytes are cleared. The saved supplement is bound to the canonical document hash and survives settlement without reconstructing expired reviewer content.
- Updates the isolated seven-invoice historical simulation: Rivermark remains historically Processed in the stored V2 record, while the corrected V3 proposal for the Administrator workspace is Human Review even under global `allow_demo`. The local simulation explicitly applies that proposal only to a disposable test snapshot; no production plan or correction was run.

The corrective application checkpoint is `d63fe496659a55ecd8cfb56b7b7f86c5723ab3cd`; the separate documentation checkpoint is `bd4a605e9f5c63c3384a41c4af482776a4d1762b`. The current local candidate is `bd4a605e9f5c63c3384a41c4af482776a4d1762b`, descended from both `68911ff` and expected baseline `f372530`. It is local only; push and deployment remain unauthorized.

Preliminary focused runs exposed and corrected one stale policy-only test expectation; they are superseded by the final results below. The final corrected tree passes the full regression and responsive checks. Previous 294-test result, browser captures, Docker builds, OCI readiness and backup are historical and do not establish this corrected candidate. Clean-archive OCI rebuild, read-only readiness, backup freshness, confidentiality scan and consolidated ten-gate report remain pending. No schema/environment assignment, push, deployment, paid inference or production correction has been made.

### Corrective regression and responsive verification refresh

- Full `python -m pytest -q` initially observed **305 passed, 2 failed** because system Python lacked the already-present optional `google_auth_oauthlib`. Final rerun with `$env:PYTHONPATH=(Resolve-Path .venv/stage4a).Path` completed **308 passed in 144.48s**. Local synthetic/mocked tests; zero Bridge requests. The suite grew from 294 to 308 with corrective coverage.
- Focused cross-path command (classification, history, worker, financial, safeguards, retention and engine files) → **141 passed in 48.65s**.
- A disposable historical snapshot was recreated with the corrected Rivermark Human Review proposal. `data/interview/stage9b-local-ui/capture_corrective.py` captured **35** checked views (32 populated portal views plus the public homepage at 390, 768 and 1440 px), including administrator synthetic classification/findings at all three widths. All had zero horizontal overflow; the harness recorded zero unexpected page/console errors, six expected pre-login 401 probes, authenticated CSV consistency, and zero provider calls. Sanitized screenshots are in ignored `data/interview/stage9b-local-ui/populated-corrective/`.
- These results verify local app logic/UI only. OCI Docker rebuild, read-only production readiness, backup freshness, and consolidated ten-gate report remain pending. A local confidentiality pattern scan found no matches in the committed diff. No production correction, live V3 call, push, deployment, or paid inference occurred.

### Corrected candidate gate status

| Gate | Status for this candidate | Evidence / limitation |
| --- | --- | --- |
| Candidate ancestry and scope | Pass locally | Corrective implementation commit `d63fe496659a55ecd8cfb56b7b7f86c5723ab3cd` descends from `68911ff` and `f372530`. Only reviewed application, tests and public docs were committed; unrelated untracked files remain untracked. |
| Environment/profile preservation | Not refreshed | No environment assignments or schema changed in the correction. OCI environment profiles were not accessible for a current comparison. |
| Evidence and policy defaults | Pass locally | Policy remains `review` when missing/empty/invalid; source verification and designated reviewer context tests pass. `ADMIN_INVOICE_ADMISSION` remains separate. |
| PROMPT_V2 and historical safety | Pass locally | V2 remains operational; corrected seven-invoice outcomes and two expired reviewer cases pass in an isolated snapshot. No stored V1/V2 extraction bytes or production history changed. |
| Full regression and focused safety tests | Pass locally | Full suite: 308 passed in 144.48s. Focused cross-path suite: 141 passed in 48.65s. Mocked/synthetic only; zero Bridge requests. |
| Responsive Admin/Reviewer acceptance | Pass locally | 35 views at 390/768/1440 px; zero horizontal overflow or unexpected page/console errors; six expected pre-login 401s; CSV consistency pass; zero provider requests. |
| OCI production Docker build/startup | Blocked by local tooling | `docker` and `podman` are not installed/available in this workspace. Prior image evidence applies to `68911ff`, not this code. |
| Production snapshot compatibility and six integrity checks | Pending | Requires a fresh isolated OCI build and authorized snapshot access; not inferred from the previous candidate. |
| Read-only production readiness and fresh backup | Blocked by access | No SSH agent/key is available here (`ssh-add -l` reports no agent); no production inspection or backup operation was attempted. Previous evidence is historical. |
| Confidentiality, requirements traceability and release approval | Pass locally / pending release | Committed-diff credential-pattern scan found no matches; matrix maps both blockers to implementation/tests. The final consolidated approval remains pending because OCI, readiness and backup gates are outstanding. |

**Release decision:** Keep deployment blocked. This candidate is ready for review, not deployment. Do not transfer prior OCI build, readiness, backup or ten-gate claims to it.

> **Superseding verification update (11 December 2026):** The application candidate remains `68911ffc11b7f868cfa3e958490616fb1cc3270c` (commit `68911ff`), a descendant of the expected production release `f372530`. The earlier gate statuses below are a checkpoint snapshot; use the current table in this update. The independent full regression remains the previously observed `294 passed in 161.65s`; this verification turn did not repeat it.

The populated local Chromium run used the isolated synthetic 9-invoice V3 test snapshot plus one generated active Reviewer fixture, patched `BridgeClient.complete` to forbid provider calls, and captured **29** sanitized screenshots under ignored `data/interview/stage9b-local-ui/populated/`. Administrator and Reviewer Overview, All Invoices, Invoice Details, and Under the Hood were checked at `390`, `768`, and `1440` px. Reviewer expiry and expenditure were captured; administrator captures covered the verified Zaveli VAT/levy components, Tavren's `+₦1,500.00` extracted-tax difference, purchase/payment references, and export consistency. All checked viewports had zero horizontal overflow. There were zero unexpected console/page errors; six expected pre-login requests to `/portal/state` returned `401` (one per browser context). Authenticated CSV job IDs matched the workspace records, and provider calls were zero.

### Current ten-gate status

| Gate | Status | Evidence or blocker |
| --- | --- | --- |
| Git ancestry and release integrity | Pass locally | `HEAD` was `68911ffc11b7f868cfa3e958490616fb1cc3270c`; local `origin/main` was `f372530`; `git merge-base --is-ancestor f372530 HEAD` succeeded. No push occurred. |
| Environment configuration | Pass locally and read-only hosted check | All four local profiles have 80 assignments and `INVOICE_SYNTHETIC_POLICY=review`; the tracked template adds only that assignment versus `f372530`. The saved Coolify profile contains the expected 79 application keys plus 13 Coolify/deployment metadata entries; all four shared sensitive values normalize to blank, and the synthetic-policy key is absent. The four local shared secrets are blank. Ignored local profile history is not versioned, so earlier local values cannot be independently diffed. No live profile was imported or changed. |
| V2 compatibility and safe defaults | Pass locally | Direct worker code still constructs `BridgeClient` using `PROMPT_V2`; no automatic V3 selection or startup revalidation was found. `tests/test_stage9b_synthetic_exemption.py`: 15 passed in 2.22s; no paid request. |
| Populated responsive portal verification | Pass locally | 29 screenshots; Admin/Reviewer at `390`, `768`, `1440` px; zero horizontal overflow; zero unexpected console/page errors; six expected pre-login state-probe 401s; authenticated CSV consistency; zero provider requests. |
| Drive terminal-state optimization | Pass with mocked tests (prior recorded evidence) | 50 unchanged terminal observations: optimized path measured zero metadata calls, downloads/bytes, SHA-256 calculations, duplicate writes, and provider requests. Previous-path comparison is an estimate: 100 metadata calls, 50 downloads/hashes, and 112,350 bytes. No live Drive benchmark is claimed. |
| Historical V3 safety | Pass in isolated local simulation; live V3 application pending | The targeted 9-invoice test passed twice (`1 passed in 5.41s`, `1 passed in 7.51s`); verified-PDF extraction test passed (`1 passed in 1.72s`). The test preserves original extraction bytes and seven V2 history rows, binds V3 evidence to PDF SHA-256, rejects tampering/stale plans, tests atomic/idempotent application, preserves the Revalo discount separately, redacts expired reviewer content, and leaves historical ledger expenditure intact. Read-only production snapshot verification confirmed the seven deployed V2 rows and original discount remain intact. No production plan or correction was run. |
| Production Docker build | Pass on OCI | Clean `68911ff` Git archive checksum matched after transfer. Both production web and worker images built. Both services passed offline startup and health checks with task-scoped volumes, synthetic auth, read-only root filesystems, no network, no production mounts or credentials. `/license` text matched the authoritative `LICENSE`. Both also started against an isolated copy of the six-database backup; six integrity checks and historical/ledger assertions passed. |
| Read-only production readiness | Pass on OCI | Existing authorized key authenticated as `ubuntu` to the documented OCI host with strict host verification. Production remains on `f372530`; web and worker healthy, zero restarts, fresh worker heartbeat, all scheduled tasks `ok`, same persistent volume, scoped read-only mounts, four shared secrets blank, and no V3 activation keys. Six live SQLite integrity checks passed. Seven Admin and two Reviewer jobs are routed; no active batch, queued/running operator work, running scan, or open financial commitment. |
| Fresh production backup | Pass | Created a restricted OCI backup at 2026-12-11 15:34:02 UTC using SQLite Online Backup API from read-only source connections. Six databases and 13 persistent state files; `6/6` integrity checks; directory `0700`, files `0600`, root-owned. Exact path and manifest hash are retained in the ignored private dossier. Pre/post quiescence and snapshot comparison passed. Two expired Reviewer tombstone jobs have zero PDF bytes, extraction, supplements, or revalidation history. |
| Confidentiality and documentation | Pass locally | Tracked release scan found no credential-pattern hits and no licence changes. `evaluation/held_out/` contains only its tracked README stub, no held-out answer data. Private screenshots, OCI backup details, and interview notes remain outside Git. Documentation was refreshed; no application source or tests changed. |

**Schema correction:** `extraction_supplements` and `revalidation_history`, including their existing indexes, were already present in `f372530`. Stage 9B adds no columns and no explicit secondary indexes. It introduces `drive_sighting_checksums` with `(file_id, revision)` as its primary key; this table is created lazily on the first checksum record, not by a startup migration. New supplement behavior adds the `v3_evidence` kind within the existing supplements table. The deployed V2 production revalidation has not been replaced by V3.

**Remote verification completed:** The existing key authenticated successfully to the documented OCI host using strict host verification. Candidate Docker builds, isolated startup, and snapshot compatibility passed. Read-only production readiness and a fresh protected backup passed. Production remains at `f372530`; no production mutation, push, or deployment occurred. Live Bridge V3 compatibility remains unverified, and the candidate remains local.

---

**Historical checkpoint snapshot:** 11 December 2026 at `034bca2`. **Expected hosted baseline:** `f372530`.

Stage 9B is implemented locally and has not been pushed or deployed. Commits `3c96136`, `ded9509`, `1ed3906`, `d019115`, `77ca2de`, and `034bca2` form a fast-forward sequence from `f372530`. An independent full regression rerun passed **294 tests in 161.65 seconds**, using the already available ignored `.venv/stage4a` package path. No dependency installation or provider request occurred.

## Verified Locally

- Git fetch completed. The local ancestry check is fast-forward and all six Stage 9B commits are included. Unrelated untracked handover and archive files remain excluded.
- Stage 9B adds `INVOICE_SYNTHETIC_POLICY=review` to `.env.coolify.final`, `.env.coolify`, `.env.example`, and the ignored workstation `.env`: **80 assignments in each**, up from 79. The four shared sensitive assignments are blank in the deployment profile. Missing, empty, and invalid policy values resolve to `review`.
- The worker constructs `BridgeClient` with `PROMPT_V2`; native batch receives that client. No V3 automatic selection or startup historical application was found. No paid compatibility request was made.
- V3 historical evidence is hash-bound to canonical document SHA-256. `extraction_supplements` and `revalidation_history` predate Stage 9B. Stage 9B adds only the lazy `drive_sighting_checksums` table (primary key `(file_id, revision)`), no columns or explicit secondary indexes, and the `v3_evidence` supplement kind. The runbook distinguishes the deployed V2 production procedure from the V3 local candidate.
- The candidate diff does not modify `LICENSE`, `LICENSES`, or `pyproject.toml`. Held-out evidence remains outside tracked release paths. `git diff --check` for local changes is clean.

## Safety Gates Still Open

| Gate | Status | Evidence or blocker |
| --- | --- | --- |
| Git ancestry and release integrity | Pass | Fetch completed; `FETCH_HEAD` is `f3725303b3e38dc3f2c5bc4a599a5584446b81e4`, matching `origin/main`. `034bca2` is a fast-forward descendant and the six Stage 9B commits are present. |
| Environment configuration | Local pass | All four profiles contain 80 assignments including the new safe default; four shared sensitive values remain blank in `.env.coolify.final`. Profile has not been loaded into Coolify. No V3 extraction selector exists. |
| Operational V2 compatibility | Local pass | Direct and native batch use `PROMPT_V2`; local mocked tests only, no live request. |
| Populated responsive verification | Open | Existing screenshots cover empty workspaces only. No populated Admin/Reviewer capture was produced. |
| Drive optimization measurements | Mocked measured pass | Over 50 unchanged terminal duplicate scans, observed after counts are 0 metadata calls, 0 downloads/bytes, 0 SHA-256 calculations, 0 new `execution_events`, 0 Bridge requests, and ₦0.00. Comparing the prior `f372530` code path gives 100 metadata calls, 50 downloads and hashes, and 112,350 downloaded bytes (50 × 2,247-byte fixture). The prior duplicate branch recorded 50 duplicate events; the optimized branch records none. New/changed files, unresolved routes, and recovery remain covered in mocks. No production Drive file is deleted or moved by this optimization. |
| Historical V3 safety | Local tests only | Full local tests pass. No production plan generated or applied; no hosted inventory checked. |
| Production Docker build | Blocked | Docker and Podman CLIs are unavailable. |
| Read-only production readiness | Blocked | No authorized SSH/Coolify runtime session or production database access was available. |
| Fresh production backup | Blocked | Requires authorized production access; no production files were touched. |
| Confidentiality and docs | Partial | License unchanged; unrelated untracked files excluded; public docs updated. Private dossier and populated visual captures were not refreshed. |

No push, deployment, production environment change, historical correction, Drive move, or paid inference was performed. This is not deployment authorization or complete pre-push acceptance.
