"""Workspace-scoped persisted execution events with a fixed presentation vocabulary."""

import hashlib
import json
import re
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS execution_events(
 id INTEGER PRIMARY KEY AUTOINCREMENT, execution TEXT NOT NULL, job INTEGER,
 document TEXT, source TEXT NOT NULL, stage TEXT NOT NULL, status TEXT NOT NULL,
 started_ms INTEGER, completed_ms INTEGER, duration_ms INTEGER, code TEXT, metadata TEXT NOT NULL,
 event_key TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS execution_event_job ON execution_events(job,id);
CREATE INDEX IF NOT EXISTS execution_event_trace ON execution_events(execution,id);
"""
LABELS = {
    "scheduler_trigger": "Scheduled intake started",
    "portal_upload": "Authenticated portal submission", "drive_read": "Drive file verified and downloaded",
    "drive_scan": "Drive inbox scanned", "gmail_query": "Filtered Gmail inbox queried",
    "gmail_attachment": "Gmail attachment identified and downloaded", "gmail_handoff": "Attachment uploaded to Drive",
    "validation_started": "File validation started", "file_validated": "File validation completed",
    "fingerprint": "SHA-256 fingerprint generated", "duplicate": "Existing document matched; no new job created",
    "stored": "Original document stored", "queue": "Job registered in the queue",
    "claim": "Worker obtained an atomic claim", "quota": "Reviewer document quota checked",
    "bridge_prepared": "Bridge request prepared", "bridge_start": "Direct Bridge inference started",
    "bridge_reply": "Bridge replied", "schema": "Structured response checked",
    "finance": "Printed arithmetic checked", "exceptions": "Exception rules evaluated",
    "business_duplicate": "Business duplicate evaluation recorded", "decision": "Routing decision recorded",
    "persisted": "Extraction and decision committed", "expenditure": "Inference expenditure recorded",
    "routing": "Original document routed", "completed": "Processing completed",
    "recovery": "Interrupted work checked", "failure": "Execution stopped",
    "batch_eligible": "Document eligible for native batch", "batch_prepare": "Native batch payload prepared",
    "batch_submit": "Native batch submission started", "batch_active": "Remote batch ID persisted; awaiting results",
    "batch_poll": "Remote batch status checked", "batch_reconcile": "Native batch item reconciled",
    "batch_partial": "Native batch ended without this item", "batch_failed": "Native batch acceptance is uncertain",
}
SOURCE = {"portal", "drive", "gmail", "shared"}
STATUSES = {"completed", "running", "queued", "skipped", "failed", "awaiting"}
CODES = {
    "UPLOAD_LIMIT", "SIZE_LIMIT", "PAGE_LIMIT", "INVALID_PDF", "INVALID_UPLOAD", "DAILY_LIMIT",
    "CONCURRENCY_LIMIT", "INFERENCE_DISABLED", "DUPLICATE_ATTEMPT", "DUPLICATE_CONTENT",
    "DUPLICATE_INVOICE_NUMBER", "INSUFFICIENT_CREDITS", "SERVICE_UNAVAILABLE",
    "INVALID_AI_RESPONSE", "UNCERTAIN_API_SUBMISSION", "ROUTING_FAILED", "TRY_LATER",
}
SAFE_DESTINATIONS = {"03_Processed", "04_Human_Review", "05_Failed"}


def source_execution(source, external_id):
    return external_id if source == "portal" else hashlib.sha256(
        f"{source}:{external_id}".encode()
    ).hexdigest()


def stamp():
    return time.time_ns() // 1_000_000


def safe_metadata(data):
    clean = {key: value for key, value in (data or {}).items()
             if key in {"count", "pages", "max_bytes", "max_files", "limit", "token_input", "token_output"}
             and type(value) is int and 0 <= value <= 1_000_000_000}
    destination = (data or {}).get("destination")
    if isinstance(destination, str) and destination in SAFE_DESTINATIONS:
        clean["destination"] = destination
    if type((data or {}).get("passed")) is bool:
        clean["passed"] = data["passed"]
    batch_id = (data or {}).get("batch_id")
    if isinstance(batch_id, str) and re.fullmatch(r"batch[_-][A-Za-z0-9_-]{1,120}", batch_id):
        clean["batch_id"] = batch_id
    return clean


def insert(db, execution, stage, *, job=None, document=None, source="shared", status="completed",
           started=None, duration=None, code=None, metadata=None, once=False):
    if stage not in LABELS or source not in SOURCE or status not in STATUSES:
        raise ValueError("Invalid execution event vocabulary")
    end = stamp() if status not in {"running", "awaiting"} else None
    if duration is None and started is not None and end is not None:
        duration = max(0, end - started)
    db.execute("""INSERT OR IGNORE INTO execution_events
                  (execution,job,document,source,stage,status,started_ms,completed_ms,duration_ms,code,metadata,event_key)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
               (execution, job, document, source, stage, status, started or stamp(), end, duration,
                code if code in CODES else None, json.dumps(safe_metadata(metadata)),
                f"{execution}:{stage}:{code or ''}" if once else None))


def safe_identifier(value):
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,180}", value):
        return value
    return None
