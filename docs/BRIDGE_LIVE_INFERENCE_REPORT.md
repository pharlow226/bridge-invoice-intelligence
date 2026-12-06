# Stage 5B live Bridge inference report

6 December 2026. One approved synchronous Chat Completions request sent the original, SHA-256-verified synthetic Arovia Cable Supply PDF, invoice `AC/26/041`, directly to Bridge. Automatic retries were disabled. The authenticated response returned structured JSON using `gemini-3.5-flash-lite`.

| Measure | Observed result |
| --- | --- |
| Schema | All 16 required keys, zero validation errors or extra fields |
| Ground truth | 13 of 15 fields with an expected value matched exactly. Both review fields differed |
| Decimal checks | Both line extensions, subtotal, printed tax and total reconciled |
| Latency | 2,601 ms |
| Usage | 817 prompt, 342 completion, 1,159 total tokens |
| Reply-reported cost | NGN 1.74, not independently reconciled against the ledger |
| Estimate from previously recorded catalog rates | NGN 1.73 using the reported token counts |

The model set `review_required: true` and added a reason citing the fixture's “NOT PAYABLE” demonstration marking. Ground truth expects `false` and an empty reason list. These are recorded mismatches. The returned category `Materials and Stock` is allowed by the schema. Expected category is null, so classification accuracy is unmeasured. No evaluation answers were modified.

Independent Decimal arithmetic reproduced line amounts of NGN 15,000.00 and 10,000.00, subtotal 25,000.00, tax of 1,875.00 at 7.5%, and total 26,875.00. The smoke test preserves the original extraction and checks the arithmetic separately. This is evidence for one document. It does not measure the 95% evaluation target or native workload performance.

Command executed once:

```powershell
$env:WEKOYA_MODEL = 'gemini-3.5-flash-lite'
python -m app.bridge_smoke --pdf '.\data\stage5-invoice-001.pdf' --approve-live
```

Process exit status was 0. The ignored local `data/bridge-smoke-invoice-001.json` contains the full structured extraction, request ID, validation and usage evidence. At the end of Stage 5B, the PDF remained in `02_Processing`. No routing, subsequent inference, native evaluation, or deployment was initiated.

Stage 5C implements the local receipt replay and Human Review routing path. The approved Stage 5C run moved the PDF to Human Review and verified replay without another Drive move or Bridge request. See [Stage 5C verification](STAGE_5C_VERIFICATION.md).
