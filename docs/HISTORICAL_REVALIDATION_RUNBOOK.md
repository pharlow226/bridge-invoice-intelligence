# Historical Zero-Inference Revalidation Runbook

**Document status:** Operator-only runbook (**updated 13 December 2026; historical V2 record plus deployed V3 schema v2 procedure**)
**Target module:** `app/historical_revalidation.py`  
**Provider cost:** **`₦0.00`** (`0` Bridge API calls; strictly deterministic local/SQLite execution)  
**Scope:** Revalidates canonical historical invoices across Administrator (`drive-state.sqlite`) and Reviewer (`jobs.sqlite`) workspaces using existing `extraction_json`, SHA-256-verified canonical PDF bytes (Option A discount supplement and `NOT_PAYABLE_MARKING` verification), and read-only `usage.sqlite` ledger costs.

---

## 1. Preconditions, Consistency Guarantees & Safety Boundaries

Before running `--apply` against production `/data`:

1. **Deploy the approved application candidate first** so the running containers include the applicable code and schema behavior. `extraction_supplements` and `revalidation_history` already exist in release `f372530`; they are not new Stage 9B migrations. Stage 9B adds `drive_sighting_checksums` lazily when a Drive checksum is first recorded (primary key `(file_id, revision)`) and stores V3 evidence as a new `kind` in the existing supplement table. No new columns, startup migration, or explicit secondary index is required.
2. **Confirm zero active or pending work:** Verify `0` non-routed jobs, `0` active native batches, `0` pending operator requests, and `0` outstanding financial commitments in `usage.sqlite`.
3. **Take a fresh retention-compliant WAL-safe SQLite backup** of all six databases on `/data` using `sqlite3.Connection.backup()`, verify `PRAGMA integrity_check = ok`, record SHA-256 checksums, and apply `0o700` / `0o600` permissions.
4. **Understand the exact transaction boundary (no overstated cross-DB atomicity):**
   - **Pre-write cross-workspace preflight:** Before ANY database write occurs, `--apply` validates the reviewed plan file, its `plan_digest`, `plan_schema_version`, `validation_version`, target workspace identities, canonical invoice inventory, per-job document `sha256`, live retention `eligibility`, `expected_outcome_digest`, supplement consistency, and `routing_changes_required == 0` across **ALL** workspaces. Any mismatch rejects the entire run with exit code `2` and **zero writes**.
   - **Per-workspace SQLite atomicity:** Within each SQLite database (`drive-state.sqlite` or a reviewer `jobs.sqlite`), ALL approved supplements, `revalidation_history` inserts, `processing_outcomes` updates, and `revalidated` events commit inside **one `BEGIN IMMEDIATE` transaction** with per-row compare-and-swap (CAS) protection. If any single job in a workspace fails CAS, the entire workspace rolls back cleanly.
   - **Cross-database recovery protocol:** Because Administrator and Reviewer records live in separate SQLite files, no distributed two-phase commit spans both files. Instead, `--apply` reports `transaction_boundary = "per_workspace_sqlite_atomic"`, explicit `per_workspace_results`, and `overall_status` (`"applied"`, `"already_current"`, `"partially_applied"`, or `"failed"`). A partially applied run exits with code `2` (never falsely reporting success) and recovers safely and idempotently by re-running the exact same reviewed `--plan-file` and `--approve-plan-digest` after resolving the failing workspace.
5. **What `--apply` NEVER modifies:**
   - **Zero Bridge API calls (`₦0.00`)** and zero writes to `usage.sqlite`.
   - **Original `extraction_json` and provider `receipt`** remain immutable verbatim.
   - **Original `Processed at` timestamps** (`execution_events`, `job_transitions`, `completed_at`) are never overwritten; revalidation writes a separate `revalidated_at` timestamp into `revalidation_history`.
   - **Original validation decision** is preserved in `revalidation_history.previous_decision_json` and `outcome_json["original_decision"]`.
   - **Retention-expired reviewer documents** are skipped untouched (`eligibility = "skipped_retention_expired"`) and never reconstructed from administrator data.
   - **No automatic Google Drive folder moves** occur inside the CLI; any plan with `routing_changes_required > 0` is rejected by default unless `--allow-routing-changes` is explicitly passed.

---

## 2. Historical V2 Operator Execution Sequence (Verified CLI Commands)

This section records the already-completed V2 correction procedure and its historical plan contract. Do not reuse its schema/version assertions or digest for the current V3 plan. The current deployed V3 plan contract and approval boundary are recorded in the Stage 9B appendix below.

All commands below match `app/historical_revalidation.py` verbatim and have been verified against isolated test databases. Run inside the deployed worker container (or an isolated local copy of `/data` first).

### Step 1 — Generate the Reviewed Dry-Run Plan Artifact (Default Read-Only Mode)

```bash
docker exec -i <worker-container> python -m app.historical_revalidation \
  --root /data/portal \
  --drive-state-file /data/drive-state.json \
  --plan-out /tmp/reval-plan.json
```

This writes `/tmp/reval-plan.json` with `0o600` permissions and prints the full plan JSON to stdout.

### Step 2 — Review Plan Contents & Record `plan_digest`

Inspect the printed JSON (or `/tmp/reval-plan.json`):
- Record `plan_digest` (64-character lowercase hex SHA-256).
- Confirm `plan_schema_version == 1`, `validation_version == 2`, `bridge_calls == 0`, `additional_expenditure_ngn == "0.00"`, and `routing_changes_required == 0`.
- Confirm `target_workspaces` and `canonical_inventory` match the live baseline.
- Confirm retention-expired reviewer placeholders appear as `eligibility: "skipped_retention_expired"` (`0` reconstructed reviewer records).
- Confirm Revalo Job #3 proposes `supplement_proposed` (`source: "verified_pdf_text"`, `page: 1`, `supporting_text: "Discount 6000.00"`, `discount_total: "6000.00"`), all 6 arithmetic checks `passed`, `reconciled_cost_ledger: "0.87"`, and `proposed_destination: "04_Human_Review"`.
- Confirm Tavren Job #6 unmasks `tax_matches: "failed"` (`ARITHMETIC_MISMATCH`), Norvessa Job #7 and Meridale Job #5 promote all 4 arithmetic checks to `passed` (`04_Human_Review`), and `gmail_review_value_after_ngn == "457590.00"` (`gmail_unavailable_after == 0`).

### Step 3 — Explicit Reviewed-Plan Apply (Bound to Plan + Approved Digest)

`--apply` **requires both** `--plan-file` and `--approve-plan-digest` (passing `--apply` alone fails immediately with exit code `2` and zero writes):

```bash
docker exec -i <worker-container> python -m app.historical_revalidation \
  --root /data/portal \
  --drive-state-file /data/drive-state.json \
  --apply \
  --plan-file /tmp/reval-plan.json \
  --approve-plan-digest <PLAN_DIGEST_SHA256> \
  --actor operator
```

Confirm in the JSON output:
- `overall_status == "applied"` (exit code `0`)
- `actor == "operator"` and `approved_plan_digest == "<PLAN_DIGEST_SHA256>"` (both persisted inside `revalidation_history.evidence_json`)
- `per_workspace_results` reports every workspace as `"applied"` or `"no_changes"` (zero `"failed"`)
- `summary.applied` equals the reviewed eligible count (`7` if both reviewer documents have expired; `8` if Arovia is still within its 24h window)
- `summary.supplements_recorded == 1` (Revalo Job #3)
- `summary.bridge_calls == 0` and `summary.additional_expenditure_ngn == "0.00"`

### Step 4 — Mandatory Idempotent Replay Verification

Re-run the exact same Step 3 command immediately:

```bash
docker exec -i <worker-container> python -m app.historical_revalidation \
  --root /data/portal \
  --drive-state-file /data/drive-state.json \
  --apply \
  --plan-file /tmp/reval-plan.json \
  --approve-plan-digest <PLAN_DIGEST_SHA256> \
  --actor operator
```

Confirm:
- `overall_status == "already_current"` (exit code `0`)
- `summary.applied == 0`, `summary.supplements_recorded == 0`, `summary.would_change == 0`, `summary.bridge_calls == 0`

### Step 5 — Secure Cleanup of Temporary Plan Artifact

Remove the temporary plan JSON immediately after verification so no invoice metadata remains in `/tmp`:

```bash
docker exec -i <worker-container> rm -f /tmp/reval-plan.json
```

---

## 3. Stale-Plan Rejection, Concurrent Modification & Interruption Recovery

- **Stale plan or retention change between dry-run and apply:** If any job is added/removed, any `sha256` or `outcome_json` changes, any unreviewed supplement appears, or a reviewer document expires between Step 1 and Step 3, preflight rejects the run with exit code `2`, `"overall_status": "rejected"`, explicit `reasons`, and **zero database writes**. Generate and review a fresh dry-run plan before re-applying.
- **Tampered plan file or wrong digest:** Any edit to `/tmp/reval-plan.json` or mismatch in `--approve-plan-digest` fails immediately with exit code `2` before touching any database.
- **Concurrent write during apply:** Each workspace executes inside one `BEGIN IMMEDIATE` transaction checking `expected_sha256` and `expected_outcome_digest` per row; any concurrent write rolls back that workspace transaction cleanly.
- **Recovery after cross-workspace interruption:** If Workspace 1 committed and Workspace 2 failed (`overall_status == "partially_applied"`, exit code `2`), inspect `per_workspace_results`, resolve the cause on Workspace 2, and re-run the **exact same Step 3 command** with the same `--plan-file` and `--approve-plan-digest`. Workspace 1's already-committed rows match `idempotency_key` (`already_current`) and Workspace 2 applies cleanly.

---

## 4. Safe Rollback & Backup Disposal Guidance

- **Logical rollback without restoring old databases:** `revalidation_history.previous_decision_json` and `outcome_json["original_decision"]` preserve the exact pre-revalidation decision, and `extraction_json` is immutable.
- **Full volume backup caution:** Never blindly restore a pre-deployment SQLite backup over `/data` if **any** billable inference, native batch submission, or reservation occurred after backup; always stop the worker first, inspect `usage.sqlite` commitments, and reconcile before considering any restore.
- **Retention-compliant backup disposal:** Any superseded pre-deployment backup taken prior to a reviewer document's 24-hour expiry (e.g., `<pre-expiry-backup-dir>`) must be securely removed (`shred -u` / `rm -rf`) once replaced by a verified retention-compliant backup or after deployment stabilization, rather than retained indefinitely with expired reviewer extractions.


---

## 5. Production Execution Record (`bbbc3bc`, 10 December 2026)

- **Reviewed plan digest applied:** `7323474e4d68b652e2a3a507d0af513a42fa4b4c15849a7b31fcc183741b99d7` (`plan_schema_version = 1`, `validation_version = 2`, `--actor operator`).
- **Apply outcome (`10 Dec 2026, 02:20 PM WAT`):** `overall_status = "applied"`, `admin: applied = 7` (`[1, 2, 3, 4, 5, 6, 7]`, `supplements_recorded = 1` for Revalo `₦6,000.00` PDF discount), `reviewer: no_changes` (`2` naturally expired Reviewer records skipped untouched), `routing_changes_required = 0`, `bridge_calls = 0`, `additional_expenditure_ngn = "0.00"`.
- **Mandatory idempotent replay outcome:** `overall_status = "already_current"`, `applied = 0`, `already_current = 7`, `supplements_recorded = 0`, `revalidation_history = 7` (`0` duplicates), `extraction_supplements = 1` (`0` duplicates).
- **Post-apply verification & cleanup:** `usage.sqlite` byte-identical (`9` attempts, `10,084` tokens, `₦13.39`), `extraction_json` byte-identical across all 7 admin jobs, `6/6` SQLite DBs `PRAGMA integrity_check = ok`, live HTTPS APIs verified (Revalo `6/6` passed & `₦0.87`, Tavren `+₦1,500.00` VAT diff, Zaveli `+₦2,140.00` VAT diff, Gmail Review `₦457,590.00` with `0` unavailable, not double-counted), and `/tmp/reval-plan.json` securely removed.

## Stage 9B V3 Procedure (corrective release deployed; Stage 9B.9 correction applied)

### Stage 9B.8A plan integrity correction (12 December 2026)

Plan schema version 2 binds the exact release identity and each eligible job's original persisted extraction payload. In OCI, `SOURCE_COMMIT` must be a complete 40-character SHA-1 or 64-character SHA-256 Git identity supplied by the deployment runtime; a missing, abbreviated, malformed, or mismatched value fails closed. Local execution resolves the full commit with Git. Production does not require `.git` in the image. The complete identity is part of the canonical plan digest.

`extraction_sha256` is SHA-256 over the exact SQLite `invoice_jobs.extraction_json` TEXT encoded as UTF-8, before JSON parsing or normalization. It is stored per invoice alongside its role, workspace, job ID and canonical document hash. It is distinct from the PDF hash, normalized extraction, evidence supplements and derived outcomes. Apply recomputes it during full read-only preflight and again inside each workspace's `BEGIN IMMEDIATE` transaction before any correction write. The per-row transaction also checks the expected document hash, outcome digest and existing same-version evidence binding. A changed payload is rejected even if its normalized financial outcome is unchanged.

Plan invoice fields distinguish `historical_original_decision` (preserved pre-V2 decision), `current_decision` and `current_decision_digest` (persisted effective state), and `proposed_decision`. Corresponding `original_*`, `current_*` and `proposed_*` result fields follow those meanings. Routing-change detection compares current effective routing with proposed routing. Existing V2 history and original extraction bytes are preserved.

The rejected Stage 9B.8 V3 plan is schema version 1 and lacks both required bindings. Schema version 2 rejects it before writes even if its old digest is supplied. Historical V2 records remain readable and unchanged; no old digest is treated as approval of a regenerated plan. The rejected digest and its audit details remain in private records. At the 8A checkpoint, the candidate still required deployment and a fresh production-snapshot plan; that gate is now complete as recorded below. The isolated test plan is never a production approval plan.

### Required apply preflight additions

Before application, confirm the plan has schema version 2, full release identity matching the executing release, and a valid per-invoice extraction hash. Full-workspace preflight compares release, workspaces, inventory, source PDF hashes, extraction hashes, retention eligibility, current persisted decisions, supplements, financial invariants and proposed outcomes. Then each affected workspace transaction rechecks the extraction hash at the protected write boundary. A release mismatch or any record-level mismatch stops before correction writes to that workspace. Separate SQLite workspaces still do not have cross-database distributed atomicity; partial recovery remains an explicit same-plan retry with stale-input checks.

Do not apply the rejected Stage 9B.8 digest. Generate a fresh exact plan only from the corrected deployed release and an isolated, verified production snapshot; review its digest and matrix before seeking approval. A fresh WAL-safe backup is required before any later live correction.

**Requirements-traceability correction (12 December 2026):** Candidate `68911ff` was blocked because model-only classification claims and global `allow_demo` were unsafe. Corrected local logic accepts only verified source PDF text or canonical-hash-bound supplements for `SYNTHETIC`/`SAMPLE`. The plan reconstructs demo context only for the authenticated account matching configured `DEMO_EMAIL`; admin and unknown contexts require review. The prior OCI, readiness and backup evidence applies to the older candidate and must be refreshed before any release. The isolated test snapshot may exercise a routing change; no production plan or correction has been run.

The local candidate `68911ff` uses `VALIDATION_VERSION = 3` and adds hash-bound V3 evidence supplements while retaining the V2 discount supplement independently. It does not add a Bridge V3 activation switch: the worker still constructs the provider client with `PROMPT_V2`, and startup does not apply historical plans. V3 evidence is derived from existing canonical PDF bytes only during an explicitly invoked local historical dry run. The verified Zaveli PDF prints VAT `₦8,025.00` and a levy `₦2,140.00`; the local V3 supplement reconciles those components to extracted tax `₦10,165.00` and the printed total. This does not claim legal tax treatment. The production V2 result remains historically recorded until any separately authorized V3 plan is reviewed and applied.

Historical at Stage 9B.8B: the fresh schema v2 / validation v3 production plan bound the complete release identity, per-record canonical PDF and original extraction hashes, workspace/job identity, current and proposed decisions, verified supplement provenance, retention eligibility, inventory and financial invariants. That exact plan was later explicitly approved and applied under Stage 9B.9 after a fresh WAL-safe backup and unchanged-input preflight. Seven eligible Administrator updates, seven V3 evidence supplements and one internal routing change were applied; two expired Reviewer tombstones remained excluded. The plan made zero Bridge calls and incurred no additional inference. Do not reuse rejected or isolated-test digests. Live provider compatibility and PROMPT_V3 activation remain pending separate authorization.


## Stage 9B.9 production correction record (13 December 2026)

The exact digest-approved schema v2 plan was applied to the production release after a fresh restricted WAL-safe backup and successful full-input preflight. Seven eligible Administrator records were updated, seven V3 history rows and seven verified evidence supplements were recorded, existing V2 history and the verified discount supplement were preserved, and two expired Reviewer tombstones remained excluded. One internal route changed; the CLI did not move a physical Drive file. Six databases passed integrity and foreign-key checks. Exact-plan replay returned already_current without duplicate writes or additional inference. The plan digest, source evidence and backup location are retained only in private project records. The operation is atomic per workspace database; it does not provide cross-database distributed atomicity. Authenticated hosted UI verification and live V3 provider compatibility remain separate checks.

## Stage 9C combined-candidate planner correction (13 December 2026)

The dry-run planner supports an additional version 2 discount-evidence case. If the persisted decision marks `discount_matches` as `uncheckable`, the extraction contains discount terms, and the canonical PDF bytes are available and hash-verified, the planner may propose a separate deterministic PDF supplement. It requires the parsed PDF and extraction to agree on discount total, item count, amount, kind, application, and percentage rate. A failed check, conflicting value, unsupported or missing term, or absent original PDF does not produce a supplement. The original extraction and provider receipt remain unchanged. This zero-inference path is covered by `test_historical_revalidation_plans_verified_v2_pre_tax_discount`.

On 13 December 2026, the isolated fresh six-database snapshot produced a hash-bound plan for 12 canonical records: 10 Administrator records and two retention-expired Reviewer tombstones. It proposed no routing changes, preserved the expired tombstones, and recorded zero additional inference expenditure. Kestrel's original PDF supplied an explicit 10% pre-tax discount; the isolated plan passed all six arithmetic checks and retained Human Review because the document is synthetic. The plan was not applied. Its digest and invoice-level material remain in the ignored private interview folder. The candidate is now committed locally and the isolated plan was regenerated against that candidate release identity. Its digest and invoice-level material remain private. Regenerate if the candidate commit changes or before applying against a different runtime release. This result does not authorize a production write.
