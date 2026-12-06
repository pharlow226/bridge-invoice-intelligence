# Architecture

FastAPI exposes `GET /health` for a process check. A Python function exercises the document handoff with injected Drive and Bridge interfaces. Local tests verify that the original bytes reach the extractor and that a failed download skips inference. Stage 3 adds concrete adapters tested with mocks and a standalone Bridge smoke command. The health route performs no external calls.

## Planned invoice processing

```mermaid
flowchart TD
    Email[Supplier email] --> Gmail[Optional Gmail attachment intake]
    Gmail --> Drive[Drive: 01_Incoming_Invoices]
    Manual[Finance staff direct upload] --> Drive
    Drive --> Python[Python discovery and SQLite atomic claims]
    Python --> Bridge[Bridge document inference]
    Bridge --> Verify[Python schema and Decimal checks]
    Verify --> Route[Drive: Processed, Human Review, or Failed]
    Route --> Audit[SQLite audit and operational reporting]
```

- **Bridge owns inference and model comparison.** Document understanding, expense classification, native evaluation, and optimisation belong to Bridge. Direct PDF chat and PDF support inside native evaluation have separate test gates.
- **Python owns financial checks.** The planned validator will preserve printed strings alongside normalized values, check arithmetic with Decimal, and send discrepancies and uncertain duplicates to human review.
- **SQLite owns durable processing state.** A single-instance deployment can use atomic claims and a persisted audit trail without a separate database. Recovery must reconcile ambiguous submissions and interrupted Drive moves.
- **Original documents stay in Drive.** The planned workflow routes originals after a durable state transition. It has no payment execution path.
- **Email is a separate intake module.** It uploads qualifying attachments to the same Drive inbox and has no inference or routing path of its own. Direct uploads work without Gmail credentials. Mailbox outages affect email intake only.
- **Evaluation preserves independence.** Practice cases are available for tuning. Held-out inputs and ground truth stay private until a final benchmark is recorded.

The [project specification](PROJECT_SPEC.md) describes the planned workflow. The [contract report](BRIDGE_CONTRACT_VERIFICATION.md) and [implementation tracker](IMPLEMENTATION_TRACKER.md) record what has been verified.

## Planned email intake

Use a dedicated finance mailbox, separate OAuth authorization, and read-only access unless mailbox mutation is separately approved. Poll at a configurable cadence with per-mailbox checkpoints and bounded backoff. Handle each attachment independently, including multiple PDFs or supported images in a single message. Validate type, file signature and size before accepting untrusted uploads. Keep only the sender and message metadata needed for intake and audit. Email bodies and unrelated mailbox contents stay out of Bridge requests. Leave original messages intact.

Key email sightings by account, message ID, and attachment ID. Persist the attachment hash and upload intent before creating the Drive file, use a reserved Drive ID, and reconcile uncertain responses against that ID rather than uploading another copy. Advance checkpoints only after outcomes are durable. Gmail read state and labels are insufficient for deduplication.

Store email and direct Drive sightings separately from the canonical job. Key direct observations by Drive file ID and revision. An email upload also gets a Drive observation, which links back to its email provenance. Compute SHA-256 on the original bytes from either channel so byte-identical uploads share one canonical job. Flag different-byte invoices with matching normalized supplier and invoice number for review, retaining correction and revision evidence. All downstream callers use the same SQLite claims, fences, retry rules and routing. A failed move retries routing without issuing another Bridge request.

## Fixture asset licensing

The checked-in practice documents were generated for this project. The generator draws text and vector elements using PDF standard Helvetica font references and generates raster effects from those pages. It bundles no font files, external logos, stock photography or third-party sample invoices. Python dependencies are installed separately through the package manifest and keep their own licenses.

### Single-invoice receipt replay

Stage 5C reuses the observed Bridge receipt. In one SQLite transaction it imports the extraction and review decision for the hash-matched job. The Drive journal lock serializes routing on the pilot host. A Drive metadata read reconciles a failed move response before any later attempt. See [Stage 5C verification](STAGE_5C_VERIFICATION.md).
