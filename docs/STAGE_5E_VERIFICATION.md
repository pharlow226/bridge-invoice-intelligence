# Stage 5E demonstration verification

## Local evidence

- The focused tests cover Processed, Human Review, Failed, duplicate uploads, changed approvals, concurrent replay, lost Drive responses, restart after a move into Processing, and expired or uncertain Bridge submissions. The external services were mocked.
- With the local Stage 4A dependencies on PYTHONPATH, python -m pytest -q reported 82 passed in 10.51s.
- Headless Chromium checked the loopback dashboard at 390, 768 and 1440 CSS pixels. It rendered SQLite-driven counts without overflow and kept the run button disabled before preview and approval.
- PDF text extraction verified the new synthetic invoice's identifier and total. The original evaluation fixtures and answers were preserved.
- No external service calls or billable requests were made in Stage 5E. The earlier live Human Review receipt remains the evidence for that branch.

## Startup and demonstration

From PowerShell on the pilot host:

```powershell
Set-Location 'C:\Users\hp\Desktop\bridge-invoice-intelligence'
$env:PYTHONPATH = (Resolve-Path '.venv/stage4a').Path
python -m app.demo_dashboard
```

Open http://127.0.0.1:8765. The dashboard starts on loopback and loads local configuration with the existing Stage 4B journal and SQLite database. Its status is based on known SQLite jobs and sightings. Use only the dedicated demo inbox. Preview lists and hashes PDFs, indexes allowlisted sightings, and shows a maximum of one new billable request. A plan expires after two minutes, can be consumed once, and is checked again under the Drive journal lock. Existing extracted jobs may also reconcile their Drive destination when a run starts, without inference.

| Scenario | Input | Expected demonstration |
| --- | --- | --- |
| A | Upload clear-invoice.pdf from evaluation/demo. Supplier Rivermark Office Demo Ltd, DEMO-2026-005, NGN 53,750.00. | Preview one request. Execute only after approval. A complete, financially consistent response without review flags should route to Processed. Observed model behaviour remains to be verified. |
| B | Show the already routed Arovia Cable Supply AC/26/041 and its existing SQLite receipt. | Human Review due to NOT PAYABLE. Replay the historical evidence without resubmitting the PDF. |
| C | Reupload the identical bytes from scenario A under a different filename. | Preview zero new requests. The duplicate sighting is recorded and the duplicate file remains in Incoming for operator handling. |

Record the public workflow first, then show the upload, preview and approval, response and Decimal checks, and final Drive location. Finish with the existing Human Review case, zero-request duplicate preview and public repository. Keep credentials, receipt files and unrelated Drive content off screen. Use the private recording sequence for timing.

## Boundaries

The worker is for the allowlisted synthetic PDFs on one pilot host. Identical-byte deduplication is verified with mocks across the same journal and database. Different-byte business duplicates, multi-host coordination, scheduling, private worker deployment, native batch processing and Gmail remain pending. Uncertain Bridge submissions stay quarantined in Processing for reconciliation. The dashboard reports stored responses, durable submission intents and known reported costs separately. Intents can exceed known responses, and reported cost remains distinct from a billing ledger charge.
