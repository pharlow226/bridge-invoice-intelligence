# Under the Hood live-monitor acceptance

Under the Hood sits above Sign out at the bottom of both workspace sidebars. The desktop rail displays its activity icon and accessible label when collapsed. Mobile access uses the workspace navigation drawer. The header is reserved for site identity and navigation.

The sidebar count comes from authorized workspace-wide state. It includes queued, claimed, submitting and extracted jobs. The active selector uses the currently loaded invoice page and filters. The original state refresh updates the selector without opening the drawer or changing an explicit selection. A job can remain selected when it leaves the page. The recent selector uses completed or uncertain page records and the existing workspace-scoped recent trace index. There is no backend endpoint for an exhaustive active or historical list.

An acknowledged manual upload or queue-sample action opens the relevant trace. Existing authorized manual operations retain their acknowledged execution reference. Completed invoice actions remain available in the table and details. Reviewers see Processing History for those contextual actions.

The drawer distinguishes a live stream connection, reconnecting, polling, unavailable and historical replay. It presents only recorded events. A queued native batch displays as queued for batch when the authorized job summary supplies its mode. A submitted batch remains distinct from direct inference, with recorded submission and reconciliation events available. The existing trace GET request, EventSource path, cursor handling, polling cadence and reconnect behavior are unchanged.

## Local evidence and limits

A loopback Chromium run used isolated SQLite workspaces and real portal GET, SSE and polling routes. An uploaded synthetic PDF selected its acknowledged job automatically. Fixture events written through the repository arrived while the monitor was open. The bounded SSE stream moved to the existing polling fallback and picked up later events. A routed fixture replayed as history. The check exercised navigation without clearing selection, active-job switching, mobile navigation, authorization denial in a second reviewer workspace, and an administrator-side simulated Gmail and Drive discovery without forced opening.

Fixture events are test data, not newly measured inference or processing. The browser blocked external traffic and instrumented BridgeClient.complete with a fail-fast guard. Hosted connection reliability and exhaustive global active discovery remain outside this verification.

The final regression suite passed 156 tests in 85.60 seconds. Chromium verified the updated homepage at 360, 768 and 1440 pixels. Desktop live and completed captures and a mobile monitor capture remain in the ignored review directory.

## Final visual review corrections

The default timeline groups adjacent business stages within an execution and uses recorded statuses and durations. The technical disclosure retains each original event. Active execution discovery still depends on the current authorized invoice page. Workspace-wide discovery needs separate Stage 8C approval.
