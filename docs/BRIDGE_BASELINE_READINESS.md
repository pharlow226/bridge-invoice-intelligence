# Stage 7B native baseline readiness

## Live Bridge checks

On 7 December 2026, Bridge returned HTTP 201 for a separate Stage 7B practice baseline configuration. Read-back verified gemini-3.5-flash-lite, 1,500 output tokens in model parameters, repair disabled, no configured fallback and schema enforcement retained. The original configuration was backed up in ignored local storage and its remote representation remained identical. Automatic checks were disabled. The workload still had one case, no runs and no deployments. These checks confirm the saved settings. Runtime enforcement is pending.

The existing external ID invoice-001 and its digital_pdf slice match the local manifest. The stored expected object has the same keys but differs in ten values, including supplier, invoice number, dates, line items, totals and category. The stored user file part contains only its type marker. It provides no accessible attachment bytes or reference for SHA-256 comparison. This pilot cannot count toward the verified practice set.

Prepare one corrected pilot and the other twelve practice cases in ignored local storage. Preserve the current pilot snapshot or an export before any correction. Confirm supported replacement or exclusion, expected-answer handling and import side effects with Bridge. Only after that confirmation, insert the corrected practice pilot and the remaining twelve with read-back of IDs, slices, expected answers and original attachment integrity. Confirm exactly 13 distinct runnable practice cases, no held-out cases and no run triggered. The 12-case payload alone would leave the wrong pilot in the baseline. No import or grading mutation was performed.

## Grading and evidence

Prepared six deterministic candidate rules covering exact invoice number, currency, subtotal, total and review flag, and normalized supplier name. Treat review-flag agreement as diagnostic because the legacy labels omit genuine document restrictions. Bridge documents exact, normalized, numeric, set, contains and presence modes. Verify null, partial expected-object and nested array behavior before configuring additional native rules. No model judge was used. [Bridge grading and configuration reference](https://bridge.wekoya.tech/docs/model-status)

Capture the raw provider run and item responses in ignored local storage once approved. Adapt the actual result format to a JSON array with case_id, output, bridge_native, latency_ms, usage, reported_cost_ngn and request_id. Preserve unavailable metrics as null. A missing required case or duplicate case stops aggregation. Represent a returned item failure as a null output so it remains in the denominator. Run:

```powershell
python -m evaluation.score_practice data/interview/stage7b/receipts.json data/interview/stage7b/scored.json
```

The offline scorer separates exact from normalized comparisons, keeps ordered line-item associations, compares ambiguity fields separately from free-text wording, excludes unlabelled categories and reports critical financial denominators. It retains arithmetic, exception codes and routing versus the frozen financial labels, plus per-case costs, tokens and latency. Native grades remain separate from application metrics. Scores and 95% target achievement remain unmeasured.

## Paid-operation gate

Bridge documents a run estimate endpoint with an adaptation request as the example. A supported baseline-only request, exact case set, zero retries, one inference per case, zero grading inference and hold behavior are still unverified. No provider estimate was requested because a baseline-only body is unverified and the remote practice set is incomplete. [Bridge workload guide](https://bridge.wekoya.tech/docs/workloads)

If Bridge confirms those controls, the proposed operation is one existing-workload native evaluation using the Stage 7B configuration, exactly 13 approved practice cases, maximum 1,500 output tokens per case, no repair or fallback, deterministic grading, and no optimization or deployment. Obtain the matching provider estimate and any temporary balance hold before asking for paid approval. No validated endpoint payload is available for submission today.

The live catalog confirmed input/output rates of NGN 471.90 and 3,932.50 per million tokens. The 13-request planning scenario assumes 10,621 input tokens and 4,446 output tokens, giving NGN 22.50. At the same assumed input and 19,500 output tokens it is NGN 81.70. Those are catalog-based scenarios and do not bound actual expenditure. Historical direct expenditure remains NGN 4.86 as reported by Bridge. The NGN 0.87 batch estimate stays separate from the unpriced batch ledger entry.

Exact workload and config IDs were returned in the live API evidence and are available to the project owner separately from public documentation.

The full regression suite passed 152 tests in 77.92 seconds, including two new scorer tests. After the copy update, the six targeted scorer and public branding tests also passed.


Stage 7C records the available native and application-controlled options with their remaining provider checks. [Workload decision](BRIDGE_WORKLOAD_DECISION.md)
