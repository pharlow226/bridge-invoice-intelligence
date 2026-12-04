# Dataset verification report

4 December 2026

## Automated checks

The final combined run passed **26 tests**. This includes 4 Stage 1 tests, 20 parameterized fixture checks, and 2 dataset-level checks. The suite verifies document decoding and rendering, SHA-256 values, partition membership, distinct IDs/suppliers/invoice numbers, answer keys and types, printed PDF fields and ordered line items, Decimal arithmetic, and intentional special cases. Scans were checked for the absence of a hidden text layer.

## Visual inspection

Viewed all 21 rendered pages/images across six contact sheets, from the final PDF or JPEG bytes. Checked the readable printed fields, quantities, prices and totals against the fixture values. No unintended clipping or overlapping text was observed after adjusting and reinspecting the glare fixture. The unreadable scan digit and photo tax amount were deliberate. Raster fields were inspected visually. The automated field comparison uses the text layer of the digital PDFs.

| Cases | Observed evidence |
| --- | --- |
| 001–003 | Printed totals 26875.00, 59985.00 and 44200.00. Case 003 explicitly shows 0% and 0.00 tax. |
| 006–008 | Grayscale, skew and reduced contrast leave lines visible. Printed totals are 58050.00, 26337.50 and 55642.00. |
| 011–013 | Perspective, shadow and rotation leave the lines visible. Printed totals are 74497.50, 115562.50 and 66650.00. |
| 015–016 | The 6000.00 discount and separate taxes of 8025.00 and 2140.00 are visible. Printed totals are 59125.00 and 117165.00. |
| 018–019 | Case 018 omits the due date and tax fields. Case 019 omits currency. Printed totals are 64800.00 and 90622.50. |
| Held-out cases | Seven cases were inspected. Case-level visual observations and expected values are retained in the private Stage 2 archive. |

This is a local verification pass with an independent parsing library and visual review. A separate human reviewer has yet to sign off. These checks provide fixture evidence and no measurement of AI extraction accuracy.

## Commands and actual results

| Command | Result |
| --- | --- |
| `python -m pip install --target .venv/stage2 reportlab pypdfium2` | Initial sandboxed attempt encountered WinError 10013. The escalated retry installed ReportLab 5.1.3, pypdfium2 5.15.2, Pillow 13.0.0 and charset-normalizer 3.5.3. |
| `$env:PYTHONPATH = (Resolve-Path .venv/stage2).Path` followed by `python -m evaluation.generate --preview-dir .venv/stage2-review` | First attempt raised `TypeError: 'PdfPage' object does not support the context manager protocol`. Switched child resources to explicit closing. The rerun generated 20 fixtures and 21 pages/images. |
| `python -m pytest -q` with the same PYTHONPATH | First run reported 25 passed and 1 failed. The missing-tax assertion matched the distinct “Tax ID” label. Corrected it to check for a printed numeric tax amount. |
| After narrowing the glare: `python -m evaluation.generate --preview-dir .venv/stage2-review`, `Get-FileHash evaluation/metadata/cases.json`, `python -m evaluation.generate`, and a second `Get-FileHash evaluation/metadata/cases.json` | Both generations produced 20 fixtures and 21 pages/images. Identical metadata confirmed the recorded SHA-256 for each document matched across both generations. |
| Final `python -m pytest -q` with the same PYTHONPATH | `26 passed in 1.62s`. |

The saved Bridge contract and category enum remain open. Bridge has not run inference or grading on these fixtures, so there are no platform results or observed costs to report.

## Public repository preparation

After separating the private held-out fixtures from the publication candidate, the full local suite passed all 26 tests in 2.12s. An isolated copy made from the 54 Git-visible candidate files regenerated 13 practice fixtures and passed 19 tests in 1.57s. The publication review checked local Markdown links, private path exclusions, and common credential patterns. The original Stage 2 review archive retained its SHA-256 checksum.
