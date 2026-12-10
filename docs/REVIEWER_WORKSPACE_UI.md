# Reviewer workspace acceptance

> **Historical stage note (10 December 2026):** This document preserves the Stage 8B reviewer UI baseline (156 tests) prior to Stage 8C workspace analytics, canonical inventory/provenance (`1e29aa3` production-verified), and workspace expenditure allowance cards with sanitized deferral notices (locally verified awaiting rollout). See [Capability Matrix](CAPABILITY_MATRIX.md), [Stage 8C Analytics API](STAGE_8C_ANALYTICS_API.md), and [Global Expenditure Safeguards](GLOBAL_EXPENDITURE_SAFEGUARDS.md).

The reviewer and administrator use the same workspace shell, invoice details and execution drawer. Reviewer navigation adds Manual Upload, personal processing views and personal expenditure. The shared sidebar still opens Under the Hood. An invoice opens with its natural-language report, and its technical disclosure stays collapsed.

| Reviewer view | Existing data | Scope and limits |
| --- | --- | --- |
| Overview | Authorized state counts, usage, limits, records | Unique jobs and record sightings are workspace-wide. Outcomes and recent activity are from the current invoice page. |
| Manual Upload and Upload History | Existing upload form and authorized records | File selection is local presentation. Scheduled submission remains gated by runtime configuration. The history follows the current results page. |
| Processing Queue | Authorized state, mode and received time | Shows queued and in-progress jobs on the current page. The execution inspector shows recorded stages. |
| Scheduled Processing | Persisted batch mode and job state | Shows waiting, submission in progress, result processing and final destination where recorded. Provider submission and reconciliation details remain in the authorized execution trace. |
| Needs Attention and Failed Invoices | Saved destination and uncertain state | Uses existing invoice reports for findings, next actions and protected PDF access. |
| Duplicate Activity | Workspace duplicate count, repeated job IDs on this page, recorded duplicate events | Lists page records that share a job. Job details and history distinguish actual duplicate reuse. No avoided cost estimate is shown. |
| My Processing Analytics | Workspace-wide state counts and page-scoped outcomes | The existing response does not expose all-time outcome-specific totals or processed invoice value by currency. |
| My Expenditure | Existing reviewer account summary | Reported and estimated expenditure, input, output and total tokens, and responses with request IDs. Per-invoice usage remains available through details. Reviewer-specific model, mode and unpriced-batch aggregates are unavailable. |
| Allowance and retention | Authenticated runtime configuration and reviewer usage | Shows effective upload and concurrency limits, allowance, reset timing and retention. No quota or retention changes. |

No backend endpoint, query, inference, scheduling, authentication or deployment behavior was introduced. Reviewers see no Drive or Gmail administration, global execution logs, integration settings or administrator ledger. Existing server-side permissions remain authoritative.

## Consolidated local acceptance

The full suite passed 156 tests in 84.27 seconds. Chromium exercised reviewer navigation, both sidebar states, keyboard dismissal, personal usage, active SSE monitoring, historical replay, empty and upload-error states, protected preview and download, and administrator authorization boundaries. It checked overview layout at seven widths and captured the dedicated views on desktop and mobile. The scheduled, failed and active execution examples were isolated fixtures. The saved Zaveli report and the reviewer spend totals came from copied synthetic execution evidence. Zero Bridge requests were made. The public homepage was checked at three widths.

Runtime changes in this addendum are limited to app/portal.html and app/public/index.html. tests/test_portal_presentation.py adds checks for initially hidden reviewer content. Documentation updates cover AGENTS.md, README, changelog, UI rules, implementation tracker and release acceptance. The audit confirmed that the portal API call inventory and the administrator action and streaming code were preserved. Hosted verification and assistive-technology acceptance remain open.

## Final visual review corrections

Overview renders independently with workspace counts, account expenditure and token use, a current-page outcome and intake summary, recent invoice activity, and an allowance indicator sourced from runtime configuration. The independent invoice history uses a contained financial table with quick access to invoice details. Invoice dates, due dates and amounts appear in the detail response. List-level coverage is a Stage 8C candidate. All-time and current-page scopes are labeled in the overview.
