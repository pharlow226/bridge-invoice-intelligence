# Stage 8B portal UI acceptance

The isolated branch starts at 87689ac, with a verified baseline of 155 passing tests. This stage changes presentation only. It follows the spacing, restrained status colors and sidebar principles in the Enterprise UI Design Architecture & Agent Rules Guide using the existing HTML, CSS and JavaScript.

## Changed-file inventory

| Area | Files |
| --- | --- |
| Runtime presentation | app/portal.html and app/public/assets/site.css |
| UI regression | tests/test_portal_presentation.py |
| Guidance and evidence | AGENTS.md, README.md, CHANGELOG.md, docs/UI_DESIGN_RULES.md, docs/IMPLEMENTATION_TRACKER.md, docs/RELEASE_ACCEPTANCE.md and this report |
| Public-safe presentation asset | docs/images/portal-sign-in.png |

The portal uses a sticky header, a persistent expanded or collapsed desktop rail, semantic invoice status labels, a compact invoice toolbar, right-aligned financial values, and an independently scrolling execution drawer. The same administrator and reviewer controls remain inside their authorized workspace. Invoice interpretation and the processing overview remain the default. The optional JSON and execution timeline remain collapsed. The public homepage and legal pages use the same neutral and green palette. Their copy, attribution and links were preserved.

## Verification and preservation

Before and after evidence was captured against local copies of saved synthetic records. The browser environment blocked external requests and guarded BridgeClient.complete. It used temporary accounts and no live worker. The live reviewer Drive original was unavailable to the isolated clone, so reviewer PDF checks use a newly uploaded synthetic fixture. Any uncertainty example is an isolated fixture and is not new live processing evidence.

The protected-file comparison from 87689ac showed no changes to Python, API contracts, migration and schema files, dependency manifests, Dockerfiles, Compose, or environment configuration. The request helper, form and operations handlers, authenticated trace and reconnect transport, and periodic refresh code matched the baseline after normalizing line endings. Existing tests were preserved. Visual-only browser preference keys contain no account or workspace data.

This stage does not add new charts, metrics, workflow states or administrative actions. Existing queue, intake, batch and scheduler controls remain grouped in Operations. The invoice list retains the existing filtering and pagination. Hosted review and screen-reader device checks are still release gates.

## Results

- The full suite passed 156 tests, including the new presentation test. No existing tests were changed.
- Chromium verified both roles at 1920 × 1080, 1440 × 900, 1280 × 800, 1024 × 768, 768 × 1024, 390 × 844 and 360 × 800. It checked desktop rail width and persistence, navigation access by role, mobile focus and Escape, the sticky header and page overflow. It also exercised the existing filter, synthetic upload in the isolated clone, original PDF download and inline preview, optional evidence, and the execution inspector.
- The homepage, privacy and terms fit all seven widths. Six representative text and status contrast pairs passed a 4.5:1 check. Chromium inspection is local and does not stand in for hosted assistive-technology testing.
- Visual inspection found the mobile header wrapping over the drawer. The header was corrected and the final browser assertions check the height at all widths. Screenshots of invoice content omit the sticky header in the report-only crop to keep it from covering evidence. Full-page captures retain the real header.
- Each verified report uses persisted evidence, apart from the labelled uncertain fixture. No Bridge inference or batch was submitted and there was no additional expenditure.


Keep paginated channel outcomes, workspace totals and filtered ledger usage explicitly scoped. See [dashboard metric availability](DASHBOARD_METRIC_AVAILABILITY.md).


Keep contextual invoice actions separate from business overview and administrative monitoring. See [ingestion history UI](INGESTION_HISTORY_UI.md) for exact history coverage.


The Stage 8B sidebar monitor supersedes the earlier contextual-only placement. See [live execution monitor](LIVE_EXECUTION_MONITOR_UI.md) for placement, stream evidence and active-list limits.


Reviewer presentation shares the administrator visual shell while remaining workspace scoped. See [reviewer workspace acceptance](REVIEWER_WORKSPACE_UI.md) for exact metric and history coverage.
