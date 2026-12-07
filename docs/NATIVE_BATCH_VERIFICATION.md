# Live native PDF batch verification

Bridge completed the single native batch on 7 December 2026. The result matched the original canonical Gmail-origin practice invoice and returned an item HTTP 200. The shared validator accepted all 16 fields and routed the original to 04_Human_Review with ARITHMETIC_MISMATCH and MODEL_REVIEW_REQUIRED. The Drive SHA-256 matched the fixture. One extraction and one batch ledger entry persisted. A fresh reconciliation process reopened the saved batch state and performed zero additional settlements or moves. The running administrator portal served the verified PDF, included the job once in CSV and displayed persisted batch stages.

Thirteen of the 15 annotated fields matched exactly. Bridge added a review flag and reason for the printed synthetic/not-payable mark, while the expected values leave the extraction review flag false. Category is unscored. The returned amounts matched the fixture. NGN 61,000 multiplied by 7.5% gives NGN 4,575, whereas the invoice shows tax of NGN 4,125. The subtotal plus printed tax gives NGN 65,125, whereas the displayed total is NGN 59,125. Those discrepancies independently justify Human Review.

The provider returned 817 input tokens, 342 output tokens and 1,159 total tokens. Batch creation to completion took 113.205 seconds. Measured local poll start to routing completion was 14.434 seconds, including a 4.960-second recorded routing span. The status and result responses supplied neither a final charge nor model inference latency. The ledger retained an unpriced batch entry. An estimate based on observed tokens and documented half-price rates is NGN 0.87. The confirmed direct total remains NGN 4.86, with the actual batch charge pending. [Bridge batch pricing](https://bridge.wekoya.tech/docs/batches)

## Non-billable release preparation

For the workload preflight, validate the frozen prompt, model and 16-field contract. Use practice cases only to check import and scoring. Keep held-out answers private and separate from model selection. Report extractable field agreement, deterministic decision agreement, time and cost independently. Obtain separate approval for the first paid workload run before optimisation or Live Name changes.

During portal refinement, map durable batch states to Scheduled processing, Processing, Complete or Needs attention. Derive these statuses from stored events. In the plain-language view, report the extracted and calculated tax and totals, and recommend comparing the figures with the original. Keep technical identifiers, provider waiting time and application processing time in the authorized inspector.
The full local regression suite passed 150 tests. Four public branding checks passed after the homepage update.
