# Historical Zero-Inference Revalidation Runbook

**Document status:** Operator-only runbook (**10 December 2026**)  
**Target module:** `app/historical_revalidation.py`  
**Provider cost:** **`₦0.00`** (`0` Bridge API calls; strictly deterministic local/SQLite execution)  
**Scope:** Revalidates canonical historical invoices across both administrator and reviewer workspaces using existing `extraction_json`, SHA-256-verified canonical PDF bytes (Option A discount supplement and `NOT_PAYABLE_MARKING` verification), and authoritative `usage.sqlite` ledger costs.

---

## 1. Preconditions & Safety Guarantees

Before running `--apply` against production `/data`:

1. **Deploy the Financial Reliability candidate first** so the running containers include additive SQLite migrations (`extraction_supplements`, `revalidation_history`), updated portal projections, and `app/historical_revalidation.py`.
2. **Confirm zero active or pending work:** Verify `0` non-routed jobs, `0` active native batches, `0` pending operator requests, and `0` outstanding financial commitments in `usage.sqlite`.
3. **Take a fresh WAL-safe SQLite backup** of all databases on `/data` using SQLite's online backup API (`sqlite3.Connection.backup`), verify `PRAGMA integrity_check = ok` on every backup file, and record the backup timestamp.
4. **Understand what `--apply` NEVER modifies:**
   - **Zero Bridge API calls (`₦0.00`)** and zero writes to `usage.sqlite` (`usage_attempts`, `batch_charge_audit`, expenditure totals, and token totals stay byte-identical).
   - **Original `extraction_json` and provider `receipt`** remain immutable verbatim.
   - **Original `Processed at` timestamps** (`execution_events`, `job_transitions`, `completed_at`) are never overwritten; revalidation writes a separate `revalidated_at` timestamp into `revalidation_history`.
   - **Original validation decision** is preserved both in `revalidation_history.previous_decision_json` and in `outcome_json["original_decision"]`.
   - **Duplicate submissions and intake provenance** are untouched.
   - **Retention-expired reviewer documents** (such as Reviewer Job #1, `filename = "Expired document"`, `extraction_json = NULL`) are skipped automatically (`eligibility = "skipped_retention_expired"`) and never reconstructed from administrator data.
   - **No automatic Google Drive folder moves** occur inside the CLI; if `routing_changes_required > 0`, stop and inspect every proposed routing change before proceeding.

---

## 2. Exact Operator Execution Sequence

Run all commands inside the worker container (or an isolated local copy of `/data` first).

### Step 1 — Mandatory Dry-Run (Default Mode; Zero Writes)

```bash
python -m app.historical_revalidation --data-dir /data --json
```

Inspect the JSON summary and every per-invoice entry:
- Verify `bridge_calls == 0` and `additional_expenditure_ngn == "0.00"`.
- Verify `routing_changes_required == 0` (confirm no unintended Drive destination shift).
- Verify retention-expired reviewer records appear as `eligibility: "skipped_retention_expired"` (check Reviewer Job #2 Arovia's live 24-hour retention eligibility at execution time).
- Verify Revalo Job #3 proposes `supplement_proposed` (`source: "verified_pdf_text"`, `page: 1`, `supporting_text: "Discount 6000.00"`, `discount_total: "6000.00"`), all 6 arithmetic checks `passed`, `reconciled_cost_ledger: "0.87"`, and `proposed_destination: "04_Human_Review"`.
- Verify Tavren Job #6 unmasks `tax_matches: "failed"` (`ARITHMETIC_MISMATCH`), while Norvessa Job #7 and Meridale Job #5 promote all 4 arithmetic checks to `passed` while staying in `04_Human_Review` (`MISSING_REQUIRED_FIELD`, `NOT_PAYABLE_MARKING`).
- Verify `gmail_review_value_after_ngn == "457590.00"` and `gmail_unavailable_after == 0`.

### Step 2 — Explicit Authorized Apply

Only after reviewing and approving the dry-run output:

```bash
python -m app.historical_revalidation --data-dir /data --apply --actor operator --json
```

Confirm:
- `applied` equals the expected eligible count (`8` if Arovia is within its 24h retention window, or `7` if Arovia has already expired naturally under retention).
- `supplements_recorded == 1` (Revalo Job #3).
- `bridge_calls == 0`, `additional_expenditure_ngn == "0.00"`.
- `routing_changes_required == 0`.

### Step 3 — Mandatory Idempotent Replay Verification

Re-run `--apply` immediately with the exact same command:

```bash
python -m app.historical_revalidation --data-dir /data --apply --actor operator --json
```

Confirm:
- `would_change == 0`
- `applied == 0`
- `already_current` equals the eligible count from Step 2
- `supplements_recorded == 0`
- `bridge_calls == 0`

### Step 4 — Post-Apply Integrity & Portal Verification

1. Run `PRAGMA integrity_check` across `drive-state.sqlite`, `portal/usage.sqlite`, and every reviewer `jobs.sqlite` (`ok` on every file).
2. Confirm `usage.sqlite` attempt count (`9`), tokens (`10,084`), platform expenditure (`₦13.39`), admin expenditure (`₦10.19`), reviewer expenditure (`₦3.20`), and unpriced count (`0`) are unchanged.
3. Verify live portal endpoints/UI:
   - Gmail channel Review invoice value shows `₦457,590.00` (`0` unavailable).
   - Revalo Details, Under the Hood, and CSV export show `₦0.87` reported cost, `Gross subtotal ₦61,000.00`, `Discount (Verified PDF text) −₦6,000.00`, `Net taxable amount ₦55,000.00`, all 6 arithmetic checks `Passed`, `Not payable · High priority`, original `Processed at` (`09 Dec 2026, 03:05 AM WAT`), and separate `Revalidated at`.
   - Tavren Details shows `+₦1,500.00` VAT discrepancy and deduplicated Bridge observations.
   - Norvessa & Meridale show all 4 arithmetic checks `Passed`, `₦` currency symbols, normalized `10 Dec 2026` dates, and deduplicated observations.
   - Rivermark remains `03_Processed` (`payment_restriction = null`, `6` genuine duplicates, unchanged `Processed at`).
   - Zaveli preserves `+₦2,140.00` VAT discrepancy and `04/12/2026` verbatim.
   - Reviewer workspace preserves strict isolation (`HTTP 403` on admin routes) and expired Reviewer Job #1 remains redacted.

---

## 3. Concurrency Guard & Safe Rollback Guidance

- **Concurrency safety:** Every update runs inside a SQLite `BEGIN IMMEDIATE` transaction checking the current `outcome_json` SHA-256 digest (compare-and-swap). If a concurrent worker updated the job between read and write, the apply rejects the stale write cleanly rather than overwriting newer state.
- **Logical rollback without restoring old databases blindly:** Because `revalidation_history` records `previous_decision_json` verbatim and `extraction_json` is never modified, an operator can audit or revert a specific job's decision without losing newer jobs or `usage.sqlite` financial history.
- **Full volume rollback caution:** Never blindly restore a pre-deployment SQLite snapshot if **any** new billable inference, native batch submission, or reservation occurred after backup — doing so could erase active `usage.sqlite` commitments or create duplicate provider submissions. Stop the worker first, inspect `usage.sqlite` commitments, and reconcile before restoring any database file.
