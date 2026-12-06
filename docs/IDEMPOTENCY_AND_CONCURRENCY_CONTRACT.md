# Idempotency and concurrency contract

Keep one application replica and one scheduler for the pilot. All scheduler, manual and retry entry points must use the same durable SQLite claim path. No remote API call may run inside a SQLite write transaction.

## Identity and claims

- Persist a Drive file ID and revision, and SHA-256 of the original bytes. Uniqueness of each Drive observation and of each canonical byte hash prevents repeated discoveries from opening another inference job. A conflicting hash for the same file revision requires reconciliation. The caller must supply a meaningful revision or equivalent observation identifier.
- Detect business duplicates using normalized supplier identity and invoice number. Treat matches across different bytes as candidates for review. Define the normalization and unique financial record constraints before the validator goes live.
- Use WAL, a bounded busy timeout, atomic state changes, worker ownership, lease expiry, and monotonically increasing fencing tokens. Stale owners cannot submit or persist results. Add bounded concurrency, backpressure and scheduler overlap protection before connecting the worker.

## Submission, results and routing

- Commit submission intent before contacting Bridge. Capture the remote batch and request identifiers, result correlation identifiers, and available cost in durable records. Unknown cost remains null.
- Move ambiguous submissions to an uncertain state. A worker or operator must reconcile remote acceptance before any resubmission. Exactly-once external execution remains unverified. Server-side idempotency support must be verified before the application depends on it.
- Apply replayed results once. Persist extraction and financial outcomes before attempting a Drive move. Retry and reconcile the move independently of inference.
- Recover durable work on restart. Reclaim expired claims that never entered submission. Quarantine expired submission intents, including crashes between intent and the network call. Verify the lease policy against actual request and batch durations before live operation.

## Activation gates

Drive folder bootstrap is separate from inference job claiming. On the pilot host, serialize bootstrap calls using the same lock and durable state path. Save each Drive-reserved folder ID before the create call. On retry, reuse that ID and reconcile 409 responses by verifying the folder name, parent, and MIME type. Stop if a recorded ID disappears or disagrees with Drive. This mechanism cannot prevent duplicate names created by outside writers or hosts with a separate journal. See the [live Drive verification](DRIVE_INTEGRATION_VERIFICATION_REPORT.md#stage-4b-live-drive-results).

The production worker must pass mocked tests for 100+ concurrent duplicate sightings, overlapping scheduler/manual paths, identical PDFs under different names, suspected business duplicates, crashes before and after submission, timeout after remote acceptance, repeated batch results, Drive movement failure, restart with unfinished jobs, expired leases and stale workers, SQLite contention, and retries that cannot duplicate financial records. Controlled acceptance targets are zero duplicate records or inference submissions, zero lost accepted results, zero invalid transitions and zero blind retries of uncertain requests. These targets do not describe production results.

Local multi-attachment tests cover distinct and identical bytes across filenames, two and five eligible documents, concurrent workers sharing the same journal, nested MIME parts, corrupt input, lost transfer responses, restart and per-pass limits. Transport failures allow sibling attachments to proceed and retain a retry checkpoint. An explicit encrypted PDF or multiple distinct printed invoice references is recorded for intake review before transfer. The reference check is heuristic, with bounded PDF text extraction. It cannot reliably detect separate invoices without distinctive printed references or with image-only text. An attached .eml is screened only if Gmail exposes nested MIME parts.
