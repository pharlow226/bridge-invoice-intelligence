# Architecture

FastAPI exposes `GET /health` for a process check. A Python function exercises the document handoff with injected Drive and Bridge interfaces. Local tests verify that the original bytes reach the extractor and that a failed download skips inference. Stage 3 adds concrete adapters tested with mocks and a standalone Bridge smoke command. The health route performs no external calls.

## Planned invoice processing

```mermaid
flowchart LR
    Drive[Google Drive] --> Python[Python orchestration]
    Python --> Bridge[Bridge document inference]
    Bridge --> Verify[Python schema and Decimal checks]
    Verify --> SQLite[SQLite records and audit]
    SQLite --> Route[Drive routing and human review]
```

- **Bridge owns inference and model comparison.** Document understanding, expense classification, native evaluation, and optimisation belong to Bridge. Direct PDF chat and PDF support inside native evaluation have separate test gates.
- **Python owns financial checks.** The planned validator will preserve printed strings alongside normalized values, check arithmetic with Decimal, and send discrepancies and uncertain duplicates to human review.
- **SQLite owns durable processing state.** A single-instance deployment can use atomic claims and a persisted audit trail without a separate database. Recovery must reconcile ambiguous submissions and interrupted Drive moves.
- **Original documents stay in Drive.** The planned workflow routes originals after a durable state transition. It has no payment execution path.
- **Evaluation preserves independence.** Practice cases are available for tuning. Held-out inputs and ground truth stay private until a final benchmark is recorded.

The [project specification](PROJECT_SPEC.md) describes the planned workflow. The [contract report](BRIDGE_CONTRACT_VERIFICATION.md) and [implementation tracker](IMPLEMENTATION_TRACKER.md) record what has been verified.

## Fixture asset licensing

The checked-in practice documents were generated for this project. The generator draws text and vector elements using PDF standard Helvetica font references and generates raster effects from those pages. It bundles no font files, external logos, stock photography or third-party sample invoices. Python dependencies are installed separately through the package manifest and keep their own licenses.
