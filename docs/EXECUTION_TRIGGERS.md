# Scheduled and immediate execution

Authenticated administrators can queue Drive and Gmail scans, a bounded direct queue pass, native batch submission or polling, and a local integration status refresh. The dashboard shows the private worker heartbeat, enabled tasks, recent operations, last scheduled results and next due runs. The refresh command reports observed task outcomes and does not call a private mailbox or provider billing endpoint on demand.

The web application writes administrator requests to the shared SQLite volume and returns an execution ID. It performs no discovery or inference in the request handler. Repeated requests for the same operation are coalesced while queued or running. A different administrator cannot use the originating workspace's operation ID to read its trace. The private worker acquires its existing single-host lock before dispatching manual and scheduled work. A manual run never advances the corresponding scheduled timer. A restart marks an interrupted operation without replaying the command. Job claims, batch intents and uncertainty handling remain the recovery authority for document processing.

Reviewer **Process now** is the default direct upload mode. The upload creates a durable workspace job, which the private worker takes on the next queue poll if capacity, quota and activation permit. Reviewers cannot trigger Drive, Gmail or administrative operations. Batch is available for uploads only when the running worker advertises its enabled native batch integration. Manual or scheduled batch submission uses the same guarded adapter. For a Gmail scan, immediate inference can select only the allowlisted documents handed off by Gmail, subject to the existing Drive activation flag.

Under the Hood shows actual observed trigger types independently of inference mode. Execution records carry workspace, request/start timestamps and safe role labels. Original upload events supply the request time for direct queue waits. The command table preserves the initiating administrator account internally. Duplicate sightings show the linked canonical job, zero added inference and zero added expense. This includes a repeated discovery of known bytes, while multiple reads within the same operation share one observation. Matching business identifiers on different bytes still follow the existing review policy.

## Supported runtime settings

| Variable | Default | Effect |
| --- | --- | --- |
| MANUAL_TRIGGER_ENABLED | false | Set consistently on the web and worker. Enables administrator command admission and dispatch after relevant gates pass. |
| SCHEDULER_ENABLED | true | Worker discovery, scheduled batch submission and reports. Direct queue polling, polling already submitted batches, recovery and retention continue independently. |
| APP_TIMEZONE | Africa/Lagos | Operational day boundaries and dashboard timestamps. |
| DRIVE_SCAN_INTERVAL_MINUTES / GMAIL_SCAN_INTERVAL_MINUTES | 5 / 5 | Scheduled intake intervals in minutes. |
| PORTAL_POLL_SECONDS | 5 | Wait before the next direct queue pass. |
| BATCH_SUBMIT_INTERVAL_MINUTES / BATCH_POLL_INTERVAL_MINUTES | 60 / 5 | Native batch submission and polling intervals. |
| RETRY_INTERVAL_MINUTES | 30 | Eligible recovery cadence. Uncertain submissions are excluded from automatic resubmission. |
| RETENTION_CLEANUP_INTERVAL_SECONDS | 3600 | Reviewer PDF expiry and associated event cleanup cadence. |
| DAILY_REPORT_CRON | 55 23 * * * | Daily report in the operational timezone. |

Use the existing independent integration flags in the [release guide](RELEASE_INTEGRATION_VERIFICATION.md). Configure manual trigger and scheduler settings on the existing Compose services. This stage did not change Coolify or activate any remote integration.

## Verification

The regression tests exercise scheduled timers after a manual run, changes to interval configuration, repeated clicks, the cross-process worker lock path, authentication, shared job admission, upload-triggered direct work, duplicate reuse and restart without command replay. Browser checks at 390, 768 and 1440 pixels used a mocked worker to verify the Drive button, completion events and disabled Gmail controls. Native batch and Gmail live verification, provider costs, and Coolify deployment remain separate approval gates.

The complete regression suite reported 122 passed in 41.88 seconds. The worker lock test uses competing scheduler instances on the same host. Existing fenced claim and native batch recovery tests remain part of the suite.
