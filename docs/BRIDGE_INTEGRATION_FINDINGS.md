# Bridge integration findings
Source: historical project notes and recorded console exploration. Current public documentation and remaining verification steps are in the [Bridge contract report](BRIDGE_CONTRACT_VERIFICATION.md).

The [December 2026 billing investigation](PROVIDER_BILLING_RECONCILIATION.md) records the reconciled account total, remaining request-level attribution gaps, and the verified batch status and account response contracts.

## Confirmed in conversation
- Two Design a Solution iterations were reported complete.
- AI Task `Supplier Invoice Extraction and Classification` created; JSON output intended, after an earlier tool-call configuration issue. Recheck saved settings.
- Mobile picker would not select the JSONL pilot. Renaming to .json enabled selection, but upload required `{"cases":[...]}`. Wrapped JSON pilot imported as invoice-001 with attachment and expected answer. This confirms import, NOT PDF inference.
- Pasting schema metadata into the example builder exposed `properties.*` paths rather than invoice fields. Restore example-derived shape; verify schema separately. Potential UX issue, not a proven platform bug.

## Documented API contracts (reverify before coding)
Base URL `https://wekoya-api.wekoya.tech/v1`; Bearer key `WEKOYA_API_KEY`; OpenAI-compatible Chat Completions. GET /models for capabilities and pricing. `auto` routing is distinct from workload optimisation and application retry. Provider fallback before answering is documented, not tested here. Bridge bills in naira; SDK may need raw response access for provider-specific metadata.

Historical console JSON import example (abbreviated). The pilot's local alias is separate from the current `invoice-001` fixture, Arovia Cable Supply `AC/26/041`:
```json
{"cases":[{"id":"invoice-001","messages":[{"role":"user","content":[{"type":"text","text":"Extract this supplier invoice."},{"type":"file","file":{"file_data":"data:application/pdf;base64,..."}}]}],"expected":{"invoice_number":"INV-2026-001"},"slice":"digital_pdf"}]}
```
API workload case upload is documented separately as NDJSON (`application/x-ndjson`), one case per line, POST /workloads/{id}/cases relative to v1 base. Do not assume console and API accept identical wrappers. Existing IDs may replace examples.

Production request (proposed; verify attachment shape for chosen model):
```json
{"model":"cfg:invoice-extraction","messages":[{"role":"user","content":[{"type":"text","text":"Extract this supplier invoice."},{"type":"file","file":{"file_data":"data:application/pdf;base64,..."}}]}],"response_format":{"type":"json_object"}}
```
Production has no expected answer. JSON mode is not equivalent to schema or financial correctness. Live Name is proposed, not published.

## Native optimisation
Documented workload endpoints relative to v1: POST /workloads; /workloads/{id}/cases; /configs; /runs/estimate; /runs; GET /runs/{run} under workload; POST /deployments under workload (admin key). Save baseline config with model and instructions. Estimate cost and obtain approval before paid run. Poll every 30–60 seconds. Respect recommendations: switch, switch_with_fallback, keep_current, need_more_cases. Publish only if evidence supports it. Read `wekoya.configuration.valid` when available. Do not enable automatic learning or recurring checks without approval.

Batch endpoint /batches documented for supported Gemini models, up to 2,000 requests and half-price processing in supplied material. Verify actual payload, PDF support, limits, result format, pricing, partial failure behavior and cfg: compatibility. Do not invent a batch schema.

## Evaluation plan
20 synthetic invoices proposed/generated in earlier discussion: 5 digital, 5 simulated scans, 4 simulated photographs, 3 complex, 3 missing information. Original dataset files are not attached here; recover or regenerate and independently verify expected answers. Include wrong printed totals, zero tax, NGN/USD, different layouts. Synthetic feasibility only; later use authorized anonymized real invoices (ideally 100+). Separate practice and held-out final checks; avoid leakage. Target 95% pass rate and zero acceptable deterioration as proposed settings, not measured results. Critical fields: supplier_name, supplier_tax_id, invoice_number, invoice_date, currency, line_items descriptions/quantities/unit prices/amounts, subtotal, tax_rate, tax, total, missing_fields, ambiguous_fields, review_required. Verify nested paths and null matching. Evaluate remaining fields too. Exact printed-value matching where supported.

Rubric: faithfully extract printed data, never calculate or invent, retain line order, flag missing/ambiguous data, classify using approved categories, return valid JSON. Backend owns arithmetic and payment decisions.

Measure field accuracy, critical pass rate, schema validity, false acceptance, review rate, latency, actual NGN cost and failure rate on same held-out cases. Report sample size and limitations. Design estimate ₦416.80/1,000 batch vs ₦833.60 synchronous was illustrative, not observed spend; excludes evaluation and hosting.

## Open questions / constructive feedback
PDF inference in AI Tasks; nullable fields and array matching; image formats; exact batch/Live Name interoperability; actual cost fields; rate limits and retry behavior. Suggest clearer console upload examples and mobile picker support, clearer distinction between example JSON and JSON Schema, and explicit multimodal/batch compatibility guidance. Reproduce before filing bug reports.
