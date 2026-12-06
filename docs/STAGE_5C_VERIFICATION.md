# Stage 5C verification

The local routing pilot verifies the original receipt hash, local fixture hash and Drive download hash. It uses the Stage 4B journal and job database. SQLite stores the extraction, request metadata, financial checks and routing decision before a Drive update. The model flagged the synthetic NOT PAYABLE marking, so passing arithmetic still leads to Human Review. Ground truth remains unchanged pending separate review-policy adjudication.

One previous direct Bridge call returned 16 of 16 required keys and matched 13 of 15 non-category fields. Native PDF extraction and independent Decimal arithmetic passed. Latency was 2,601 ms with 817 input and 342 output tokens on gemini-3.5-flash-lite. The reported cost was NGN 1.74 and the catalogue estimate was NGN 1.73. Ledger reconciliation, classification accuracy, the 95% evaluation target, and native workload evaluation and optimisation remain pending.

## Verification

- python -m pytest -q tests/test_stage5c.py reported 3 passed. Mocked Drive covered concurrent routing, receipt replay and failure before and after a remote move. The route has no inference call.
- python -m pytest -q reported 69 passed in 11.14 seconds after the live routing and website updates.
- Local headless Chromium checked the homepage, privacy and terms layouts at 390, 768 and 1440 CSS pixels. Portfolio, mailto and GitHub link targets and the workflow anchor were checked.
- On 2026-12-06, the explicitly approved live run matched the Arovia Cable Supply invoice AC/26/041 to the pinned receipt and checked the original and downloaded PDF against the fixture SHA-256. An instrumented run of the Stage 5C command checked one committed extraction and its Human Review decision in SQLite before invoking the Drive move. It recorded one move call and confirmed that job 1 reached `routed` with the PDF in `04_Human_Review`. A second run verified its destination and SHA-256 with zero move calls and the same unique extraction and receipt. The instrumented run exited 0.
- Routing submitted zero Bridge requests and incurred no additional inference charge from this operation. Reconciliation of the original NGN 1.74 against the billing ledger remains pending.
- The replay lock coordinates one host sharing one journal path. Multi-host execution and production recovery remain separate verification gates.

## Interview demonstration

Show the synthetic original and its NOT PAYABLE marking. Present the sanitized receipt summary, Decimal arithmetic and the discrepancy between the review labels. Show the SQLite state transition and the verified Human Review destination, then explain how replay confirmed the same PDF with zero additional move calls. Keep the private receipt, credentials and held-out answers off screen.
