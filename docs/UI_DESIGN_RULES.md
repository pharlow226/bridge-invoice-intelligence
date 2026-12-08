# UI design rules

Use the existing FastAPI HTML, CSS and browser JavaScript. Keep a single presentation system with green actions, a neutral canvas, white surfaces, subtle borders, a 24px desktop inset and 8px cards. Keep financial values and operational timings in tabular numerals. Use the installed system font stack when Inter is unavailable.

Use a 56px sticky header, a 240px expanded sidebar and a 56px collapsed icon rail. The rail preference is browser-local presentation state. On small screens use a temporary navigation drawer with a labelled toggle, keyboard dismissal and focus restoration. Keep reviewer navigation scoped to what the existing authenticated view returns.

Use concise, consistent labels and semantic color for status. Use text as well as color. Keep invoice rows compact, align financial table values right, and let tables scroll inside their own containers when needed. Prefer white surfaces and small separators over decorative badges, imagery or charts. Every metric, cost and timing must be backed by existing data.

Present the saved invoice interpretation before technical evidence. Keep the sanitized JSON and technical event timeline collapsed initially. Keep the execution inspector independently scrollable and expose a labelled modal on narrow screens. Never add a provider request or write persisted state to render a report.

Use visible focus, labelled controls, consistent close actions and readable contrast. Test authenticated desktop, tablet and mobile views using saved synthetic evidence. Include both rail states, mobile navigation, the report, the inspector, and before and after screenshots. Keep authenticated screenshots and operational evidence in ignored local storage.

These design rules apply only to presentation. Preserve authorization, API contracts, financial logic, event semantics, and all deployment and approval gates.


Keep paginated channel outcomes, workspace totals and filtered ledger usage explicitly scoped. See [dashboard metric availability](DASHBOARD_METRIC_AVAILABILITY.md).


Keep contextual invoice actions separate from business overview and administrative monitoring. See [ingestion history UI](INGESTION_HISTORY_UI.md) for exact history coverage.


The Stage 8B sidebar monitor supersedes the earlier contextual-only placement. See [live execution monitor](LIVE_EXECUTION_MONITOR_UI.md) for placement, stream evidence and active-list limits.


Reviewer presentation shares the administrator visual shell while remaining workspace scoped. See [reviewer workspace acceptance](REVIEWER_WORKSPACE_UI.md) for exact metric and history coverage.
