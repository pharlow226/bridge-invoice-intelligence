# Dataset generation report

4 December 2026

Generated 20 fictional Nigerian invoices and 20 provisional extraction answers. The manifest retains all case IDs, slices, and split assignments. The two previously planned USD cases now print NGN to follow the Stage 2 brief. The currency-omission fixture still omits currency.

| Slice | Practice | Held out | Total |
| --- | ---: | ---: | ---: |
| Digital PDF | 3 | 2 | 5 |
| Simulated scanned PDF | 3 | 2 | 5 |
| Simulated photograph | 3 | 1 | 4 |
| Complex PDF | 2 | 1 | 3 |
| Missing-information PDF | 2 | 1 | 3 |
| **Total** | **13** | **7** | **20** |

The generator uses ReportLab for text PDFs, PDFium for rasterization and Pillow for seeded noise, skew, blur, perspective, shadow and rotation. The multipage case preserves row order with the totals on page two. Currency and date omissions are represented in the documents themselves. Each invoice carries a synthetic fixture label, a distinct fictional supplier and a distinct invoice number.

Decimal produces the monetary amounts before rendering. Expected extraction retains printed amounts, including the incorrect total, and distinguishes a printed zero from an absent or unreadable value. The approved Bridge category enum is still unknown. The existing extraction keys are used provisionally with `category: null`, while local descriptive expense labels and anticipated financial decisions are recorded separately in metadata.

## Files

| Path | Change |
| --- | --- |
| `evaluation/manifest.csv` | Updated the two currency scenarios |
| `evaluation/generate.py` | Reproducible fixture, answer, metadata and optional preview generation |
| `evaluation/practice/documents/`, `evaluation/practice/expected_answers/` | 13 documents and 13 answers |
| `evaluation/held_out/` | Reserved location. Seven documents, answers, source records and metadata remain private |
| `evaluation/metadata/cases.json` | Practice paths, SHA-256, page counts, local expense labels and expected financial outcomes |
| `evaluation/bridge_imports/README.md` | Conditions for export and handling of attachment-bearing files |
| `pyproject.toml`, `tests/test_evaluation_dataset.py` | Local generation/test dependencies and integrity tests |
| `BRIDGE_CONTRACT_VERIFICATION.md`, `SMOKE_TEST_PLAN.md`, `IMPLEMENTATION_TRACKER.md` | Contract findings, proposed single call, and review-gate status |
| `DATASET_GENERATION_REPORT.md`, `DATASET_VERIFICATION_REPORT.md` | Dataset and evidence reports |

Bridge JSONL is pending multimodal workload import verification and confirmation of the saved extraction contract. Held-out fixtures were used only for local fixture checks. No documents were uploaded.

## Reproduce

```powershell
python -m pip install -e ".[evaluation,test]"
python -m evaluation.generate --preview-dir .venv/stage2-review
python -m pytest -q
```

The commands actually run and their results are in the [verification report](DATASET_VERIFICATION_REPORT.md).
