# Execution inspector

Open **Under the Hood** on the authenticated portal, or select **Inspect execution** on an invoice. On desktop the drawer is 460 pixels wide. On mobile it fills the viewport and removes the covered dashboard from keyboard navigation. Escape closes it and the selection is retained.

## Evidence and delivery

The web and private worker share append-only execution events in each workspace database. SQLite IDs order the rows. Upload traces use generated document IDs before a job exists. Drive and Gmail use opaque source correlations. Intake events are attached to the resulting job in its registration transaction. Fenced claim IDs separate processing attempts. The same transaction writes the decision and its persistence marker, and terminal completion is written with the routed state.

The portal authorizes historical reads and SSE against the current workspace. Stream cursors use persisted event IDs. The connection periodically rechecks the session and ends on disconnection, terminal history or its bounded lifetime. The browser falls back to polling from its latest cursor. Replayed IDs are ignored. Reviewers cannot use a job or execution identifier to read another workspace. Administrators can view the authorized shared Drive/Gmail workspace when it is configured; private reviewer workspaces remain separate.

## What the timeline reports

- Portal submission, PDF checks, storage, fingerprint, duplicate skip and queue entry.
- Drive discovery, download and source verification. Gmail query, attachment download and Drive handoff. Scheduled paths identify the scheduler trigger.
- Fenced claims, reviewer admission, Bridge preparation and direct reply, deterministic schema and arithmetic checks, exception decisions, persistence, usage settlement, routing, completion and recovery.
- Native batch preparation, attempted submission, persisted remote identifier, polling, result correlation and partial/uncertain outcomes. An actual native batch/PDF run has yet to be authorized.
- Safe reasons for stopped and queued actions, including upload limits, busy processing, daily quotas, unavailable inference and insufficient credits. Duplicate intake explicitly shows that the sighting creates no additional inference.

Event fields use fixed labels, enumerated status and error codes, and a small typed metadata allowlist. Document bytes, content hash values, mailbox text, credentials, internal prompts, paths and exceptions do not enter the timeline. Known response measurements are displayed from the saved receipt. Local timings use instrumented operations. Stages without an observed duration omit it. Elapsed time is the observed event span and may include queue or provider wait. Earlier Arovia results can show their saved metrics in the administrator pilot database without a retroactive stage timeline. Reviewer retention removes older trace events when the corresponding original PDFs expire.

## Verification

The code was exercised against local SQLite with mocked integrations. Tests cover cursor resumption, ordered and idempotent writes, malformed uploads, cross-workspace access denial, metadata redaction, Drive/Gmail correlation, batch stage ordering and partial results. Browser checks at 390, 768 and 1440 CSS pixels checked drawer sizing, incoming SSE events, keyboard dismissal and saved replay. The first browser test used a strict locator that matched two real validation events after duplicate intake. The corrected check selected one expected row and used separate workspaces for each viewport. No billable requests were made.

The complete regression suite reported 117 passed in 36.06 seconds.
