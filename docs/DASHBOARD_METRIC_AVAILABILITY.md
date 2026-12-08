# Dashboard analytics data availability

The Stage 8B addendum uses existing authorized portal responses. It adds no endpoints, queries, migrations or financial calculation rules. The administrator-only ingestion group opens Manual Upload, Google Drive and Gmail views. The selected view reuses the actual upload form, scan control, operation history and invoice list. Existing permissions and action handlers govern every operation.

| Metric | Existing data and scope | Display semantics | Availability |
| --- | --- | --- | --- |
| Unique invoice jobs and queue states | GET /portal/state counts, workspace-wide | Sum mutually exclusive counts already deduplicated by job. Present queued, claimed, submitting, uncertain, extracted and routed separately. | Available |
| Overall duplicate sightings | GET /portal/state duplicate_sightings, workspace-wide | Extra records in this dashboard dataset. This does not represent every cross-channel encounter or the number of inferred costs avoided. | Available with scope label |
| Processed, review and failed by channel | GET /portal/state records, current search/filter page | Use persisted destination only after a job is routed and deduplicate by job on the visible page. | Current page only |
| All-time processed, review and failed | State endpoint exposes a single routed count and paginated rows | A routed job can have any of three destinations. Global per-destination unique counts are unavailable. | Requires backend enhancement |
| Successfully processed invoice value and review value | Individual authorized invoice reports carry extracted figures and currencies | Keep individual amounts in invoice details. No available aggregate or verified conversion. Do not add currency values in browser analytics. | Aggregate requires backend enhancement |
| Channel invoice history | State records, current page only | Explicit original source on Drive-backed canonical rows. Portal-only rows come from the portal document list. Drive storage is not an intake source. Preserve pagination and filter scope. | Available with scope label |
| Cross-channel duplicate activity | State duplicate_sightings and job-specific trace | Keep overall record sightings and individual trace evidence. No global breakdown by encounter channel. | Channel totals unavailable |
| Reported cost, estimated cost, input, output and total tokens | GET /portal/admin/usage, filtered persisted ledger | Use grouped ledger rows once. Keep null amounts unavailable. Separate reported amounts and estimates. | Available for admins; reviewer cost stays workspace-scoped |
| Direct and native batch items | Same ledger grouped by mode | Count recorded responses, distinct from invoice or uploaded-document counts. | Available |
| Batch charges unavailable | Same ledger, batch mode only | Subtract priced documents from recorded batch responses. An estimate does not count as a reported charge. | Available |
| Expenditure by source, model and role | Same ledger server grouping and filters | Display attributed sources and keep missing source unattributed. Workspace is a server filter, not a returned grouping. | Available with scope label |
| Individual request usage history | Authorized invoice report and execution inspector | Keep original per-invoice evidence available through Details and Under the Hood. | Available by invoice; no aggregate request feed |
| Drive and Gmail scan state and history | GET /portal/admin/operations | Existing runtime status, successful timestamps, next runs, observation counts and filtered manual operations. Unknown health stays unavailable. | Available where persisted |
| Detailed scan attachment history | Existing Gmail trace and matched invoice rows | Show counts and existing authorized job/operation history. No mailbox content or full attachment dataset. | Complete attachment timeline unavailable |
| Reviewer allowance and cost | GET /portal/state usage scoped to reviewer account | Show existing quota, reset time and personal expenditure with workspace job totals. | Available; no global analytics |

A separate backend proposal would add a scope-authorized aggregate by canonical job, final destination and original source, a per-currency sum over processed or review jobs, and an encounter-channel duplicate ledger. Those changes need separate approval. This UI also does not copy the private NGN 0.87 batch estimate into production ledger cards when the ledger reports no estimate. Historical verified spending remains NGN 4.86 reported direct, with the separate NGN 0.87 batch estimate and unavailable actual batch charge.

## Acceptance

The full suite passed 156 tests in 88.57 seconds. Chromium checked both roles at 1440 and 390 pixels using cloned synthetic state, confirmed canonical Gmail attribution and protected administrator usage, compared costs and mode counts with the ledger response, and captured desktop and mobile views. The public homepage copy was checked at three widths. The frontend diff audit confirmed that the existing request, form, worker action and stream handlers were preserved. The local run made zero inference requests.

## Stage 8B cost scope

The Overview reads `/portal/state` and sums the recorded job costs once per job in the administrator workspace before invoice filters or pagination. Bridge Expenditure reads `/portal/admin/usage`. Its default scope includes all roles and sources in the usage ledger, and its filters change that scope. The displayed figures represent different authorized sets of records. Reported and estimated charges remain separate. The existing invoice list returns supplier and reference but lacks extracted invoice date, due date, currency and amount. All-time processing outcomes and invoice value by currency need a separately approved aggregate.

## Stage 8C

Authorized workspace counts and currency totals, original source metrics, duplicate encounter records, reviewer ledger breakdowns and cross-page execution selection are available from Stage 8C read-only APIs. Gmail and Drive scan history remains partial. Historical status, counters or skips that were never recorded are unavailable. See the [metric definitions and coverage](STAGE_8C_ANALYTICS_API.md#metric-definitions-and-coverage).
