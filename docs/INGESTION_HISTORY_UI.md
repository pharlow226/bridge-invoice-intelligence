# Ingestion history and execution inspector

The workspace header no longer has a global execution button. Administrators open Under the Hood from an invoice row or report, or inspect recent records through System → Execution Logs. Reviewers use Processing History. The drawer leaves the current page in place, returns keyboard focus to its opener and starts with the plain-language overview. It uses the original history, SSE, polling and reconciliation code.

| View | Evidence shown | Boundary |
| --- | --- | --- |
| Manual Upload → Upload History | Current portal results, received timestamp when available, saved mode and outcome | Uses the current page and filters. |
| Google Drive → Scan History | Latest automatic attempt, last available worker result count, next scan and recent authorized manual operations | No complete automatic scan archive. |
| Google Drive → Folder Routing | Final workflow destination for routed Drive-origin jobs on the current page, deduplicated by job | No private storage identifiers, folder browsing or cross-channel reattribution. |
| Gmail → Scan History | Latest automatic attempt and available counts, recent manual trigger times and status, persisted transfer count and duration where available | No unrecorded metrics per historical request. Failed or interrupted operations retain their saved status and existing inspector evidence. |
| Gmail → Skipped Attachments | Latest available aggregate automatic and manual skip counts | The response does not expose a paginated list of attachment-level reasons or filenames. |
| System → Execution Logs | Existing authorized recent execution index, up to 30 entries, with contextual inspector links | A workspace-scoped index. Complete system-wide history and full automatic scan coverage require a separate backend proposal. |

No changes were made to scheduling, scan execution, persistence, financial logic, authorization, API contracts or provider integrations. No live scan, inference or native batch was run. Test data uses local copies of saved synthetic records, including the latest Gmail worker snapshot. Execution logs use summary labels without printing internal trace references or mailbox metadata.

## Local acceptance

The full suite passed 156 tests in 76.16 seconds. Chromium verified the channel tabs, scoped execution index, role-specific invoice openers, collapsed technical details and focus restoration at desktop and mobile widths. The screenshot set combines the copied persisted automatic Gmail snapshot with one clearly controlled manual-operation fixture. The actual browser checks blocked external network traffic and verified zero Bridge inference calls. Public presentation was checked at three widths.


The [sidebar monitor correction](LIVE_EXECUTION_MONITOR_UI.md) adds a persistent live entry point alongside the contextual invoice actions described above.
