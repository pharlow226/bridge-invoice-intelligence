# Scheduler independence and execution acceptance

The private worker owns execution. The portal submits durable jobs and manual requests, reads results, and streams execution evidence. An open browser or an active portal session is unnecessary after submission. Closing a contributor's laptop has the same effect once a separately running Coolify worker is configured and deployed.

## Operating behavior

- The administrator Drive and Gmail scans run on the configured schedule when enabled. The default Drive scan interval is five minutes. The Drive pilot processes one allowlisted synthetic PDF per pass. Additional eligible documents wait for subsequent passes or approved manual scan operations.
- Administrator **Scan & process now** uses the same worker, workspace, scheduler lock, and fenced processing pipeline. A manual scan leaves the next scheduled due time unchanged. Disabling SCHEDULER_ENABLED stops scheduled discovery and new batch scheduling while allowing authorized manual work, direct portal queue polling, and polling already submitted batches.
- Reviewers use portal uploads only. **Upload & process now** is the default and enqueues direct work. **Upload & queue for scheduled batch** becomes available when the worker has announced verified native batch capability and scheduling is enabled. Previously accepted jobs remain queued if the worker goes offline.
- The dashboard refreshes invoice status in the background. Offline and suspended states explain the delay. Under the Hood replays by workspace and job after reload, and the live SSE connection may resume from its persisted cursor.
- Administrator Drive-only jobs appear in the authorized shared dashboard with extraction results and traces. Their Drive identifiers are omitted, and this view does not provide a direct Drive download link.
- Gmail skip checkpoints without file IDs are excluded from Drive processing. Existing document and claim protections prevent resubmission across sources or after restart. An insufficient-credits or uncertain Bridge response produces an operator-visible trace and does not resubmit the same job.

## Verification boundary

Local tests exercise actual worker task wiring with mocked Drive, Gmail and Bridge, scheduled and manual execution, mocked native batch timing, upload with the worker offline followed by reconnect, workspace isolation and response-loss safety. Existing tests cover scheduler overlap, lost uploads, fenced claims, duplicate intake, quota exhaustion and retention. Hosted worker restart, live Drive and Gmail scheduling, and live native PDF compatibility remain approval gates. The administrator's last successful scan and the inspector's trigger fields must be used as evidence during the demo.

The full regression suite reported 138 passed in 56.15 seconds. Local Chromium checks at 390, 768 and 1440 px confirmed that selecting a file alone creates no job, an offline upload persists, a refresh restores the active claim, SSE delivers completion, and the invoice table updates without reloading. The first browser harness checked state before sign-in completed. It was corrected to wait for the authenticated upload control before checking the API.
