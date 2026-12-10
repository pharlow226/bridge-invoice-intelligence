# Stage 8C analytics and observability API

8 December 2026

All routes require the existing portal session. They accept no write methods. Pagination uses `limit` and `offset`, returns at most 100 records, and includes `next_offset` when more results exist. Offset pages reflect the current database snapshot. New writes can move records between pages. Trace replay retains the existing event cursor semantics.

| GET path under `/portal` | Access | Source and filters |
| --- | --- | --- |
| `analytics/overview` | Administrator and reviewer | Workspace invoice totals, per-currency values, channel comparisons, duplicate events and ledger usage. The administrator ledger defaults to all roles, while the administrator invoice metrics follow the existing workspace and shared Drive configuration. |
| `analytics/invoices` | Administrator and reviewer | Canonical invoice summary rows with saved dates and amounts. Search by invoice reference, supplier or filename. Filter by source, state or destination. |
| `analytics/expenditure` | Administrator and reviewer | Settled usage ledger grouped by model, source, mode and role. Filter by period, model, source, mode and inclusive local dates. Administrators can filter by workspace or role. Reviewer claims for either parameter are replaced by the signed-in workspace and reviewer role. |
| `duplicates` | Administrator and reviewer | Recorded duplicate events joined to the authorized canonical invoice. Search by invoice and filter by encounter channel. |
| `executions/active` | Administrator and reviewer | Queued, claimed, submitting and extracted jobs. A current-fence batch acceptance event distinguishes awaiting results from submission in progress. |
| `executions/history` | Administrator and reviewer | Persisted job executions, scoped administrator operation events and available administrator shared intake events. Search by invoice, original channel, mode, current finalized invoice outcome, latest recorded event status and start interval in epoch milliseconds. End is exclusive. |
| `ingestions/drive/scans` | Administrator | Workspace manual requests, recorded scheduled scan observations and latest scheduler snapshot when present. |
| `ingestions/gmail/scans` | Administrator | Workspace manual requests, scheduled query observations and latest scheduler snapshot when present. |
| `ingestions/gmail/skipped` | Administrator | Recorded attachment-level skip time, trigger and reason code. Message-level sender filtering is excluded. |

The existing `/portal/state` invoice rows also make saved invoice date, due date, currency and total available using the same authorization and redaction as the existing supplier and reference fields. The existing administrator expenditure endpoint accepts optional inclusive start and end dates. The dashboard and ledger group requests separately. Provider-reported and estimated amounts are integer kobo, null aggregates mean unavailable, and an estimate does not price an unpriced item.

## Metric definitions and coverage

- Unique invoices are distinct authorized jobs represented by portal documents or by the administrator shared Drive scope. Final counts require both `routed` and a matching saved destination. Queued and active exclude final and uncertain jobs. Scheduled counts are open batch jobs, so they overlap the queued and active counts. Awaiting batch is backed by a current-fence acceptance event.
- Invoice values are sums of finite saved decimal amounts grouped by currency and destination. Unknown or ambiguous amount and currency pairs are reported as unavailable. Printed values remain separately available. Review value is based on usable extracted figures and does not indicate reconciliation or payment.
- The original intake source comes from the first persisted sighting. A Gmail-to-Drive handoff stays one Gmail invoice. Duplicate totals count recorded duplicate events under their encounter channel. The legacy event vocabulary can label storage handoff sightings as Drive duplicates. Historical events do not always distinguish a handoff from a separate same-byte encounter. Counts describe recorded sightings, and should not be read as duplicate invoices or avoided fees.
- Historical Gmail query and Drive scan observations show that a scan was observed. They do not prove that a whole scan finished. Manual operation request status and duration apply to the durable command, which can cover more than discovery. Latest scheduler counters are explicitly a snapshot. Missing historical counts, failures and full attachment data remain unavailable.
- Reviewer invoice, duplicate and execution data exclude documents beyond existing protected storage retention. Usage can remain after the invoice expires. The admin role follows the existing shared queue configuration and operator workspace restriction. Public and unauthenticated requests have no access.

## Authorization and storage

Job readers use SQLite URI read-only access and select only authorized rows. Counts use SQL grouping. Exact currency sums stream only eligible financial records on the server. No source bytes, filesystem paths, mailbox identifiers or provider request IDs appear in new collection responses. The execution reference opens the existing independently authorized replay route. The portal uses existing scoped admin and reviewer ledger filters.

Existing event indexes cover job and execution lookups. Grouped joins prevent per-job scans of provenance and portal sighting tables. Large-history query plans should be measured after hosted rollout. Candidate indexes on source/stage/event order, operator workspace/action/date and ledger workspace/state/date require separate approval if measurements justify them. This stage adds none.

## Deferred recording proposal

Use one sanitized scan record per actual trigger with explicit start, finish, status and available counters. Link optional attachment decision rows to a scoped scan identifier and store only approved reason codes and timestamps. Record zero-result runs and sanitized failure codes directly. An additive schema, retention policy and runtime recording changes require separate approval. Existing history cannot fill those gaps.

## Stage 8D durable ingestion extension

The existing administrator-only scan and Gmail skipped routes accept `durable=true`. Omitting it preserves the earlier partial observation responses. Durable scan results are scoped by channel and administrator workspace and expose scan ID, trigger, observed start and finish, measured monotonic duration, status, sanitized reason and available counters. Filters include `status` and `trigger`. Durable Gmail observations filter by `scan` and `reason`, and return the scan reference, local ordinal, time, decision and existing reason code. Raw filenames and mailbox identifiers are omitted. The [schema and metric definitions](STAGE_8D_SCAN_DESIGN.md) describe retention and recording coverage.
## Administrator expenditure breakdown and protection snapshot

Authenticated administrator responses from `GET /portal/analytics/overview` and `GET /portal/admin/usage` include an additive `usage_breakdown` with `platform`, `admin` and `reviewer` totals. The page applies selected ledger filters before computing all three scopes. Attempts count direct and batch items in the existing settled reporting states. Unpriced items have no reported amount and may have an estimate. Missing monetary or token evidence remains null. Reviewer endpoints retain workspace-scoped totals and omit the breakdown.

`GET /portal/admin/usage` also returns an additive `protection` snapshot with global and per-role WAT daily/monthly limits, reported spend, outstanding reservations, unresolved commitments, remaining admission allowances, per-item active concurrency slots, deferred job counts/reasons, settlement evidence counters, and the application-limit policy disclaimer. `GET /portal/admin/operations` adds `global_active_jobs` and `global_max_concurrent`.

For reviewers, `GET /portal/state` returns strictly workspace-scoped expenditure fields under `usage` (`daily_budget_minor`, `monthly_budget_minor`, `daily_reported_minor`, `monthly_reported_minor`, `outstanding_reservations_minor`, `unresolved_commitments_minor`, `daily_remaining_minor`, `monthly_remaining_minor`, `deferred_jobs`, and optional `deferral`). Queued invoice rows in `/portal/state` and `/portal/documents/{id}` include additive `deferral` metadata when deferred; global deferrals returned to reviewers are sanitized to `PLATFORM_CAPACITY` without revealing administrator expenditure, global limits, or provider balances. [Global expenditure safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md)
