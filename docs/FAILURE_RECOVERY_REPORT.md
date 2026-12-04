# Failure recovery report

The repository persists an intent before the worker can proceed with inference. A restarted repository recovers an expired claim from before intent, or quarantines an expired submission whose remote outcome is unknown. Timeout reporting can quarantine a submission immediately. An uncertain job cannot be claimed by another worker. A repeated completion cannot overwrite an extraction, and recording a Drive move is independent of acquisition and extraction.

Tests reopened the database after an expired pre-submission claim, simulated remote acceptance followed by a crash or a reported timeout, replayed a completion, and simulated a routing failure after extraction. These tests used local SQLite and mock calls. They demonstrate conservative local recovery and prove no remote deduplication guarantee. A response accepted remotely but lost before persistence remains unresolved.

Still required are operator reconciliation of uncertain outcomes, remote batch and item persistence, repeated native batch result retrieval tests, safe lease duration or renewal for external calls, authoritative failure and retry classification, durable routing intent and its ownership, and a full worker restart test. Neither live Bridge reconciliation nor automatic reprocessing has been enabled.
