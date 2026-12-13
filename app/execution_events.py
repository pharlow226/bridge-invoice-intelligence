"""Workspace-scoped persisted execution events with a fixed presentation vocabulary."""

import hashlib
import json
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar

# Rechecks have a scan-specific execution ID and keep the original document ID.
SCAN_RECHECK_SQL = "e.document IS NOT NULL AND e.execution != e.document"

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
    "scheduler_trigger": "Scheduled execution started", "manual_trigger": "Manual operation requested",
    "upload_trigger": "Upload requested processing", "operation_running": "Worker started the operation",
    "operation_finished": "Worker finished the operation", "operation_interrupted": "Worker interrupted the operation",

    "portal_upload": "Authenticated portal submission", "drive_read": "Drive file verified and downloaded",
    "drive_scan": "Drive inbox scanned", "drive_folder_check": "Drive workflow folders verified",
    "drive_auth_refresh": "Drive client initialized and OAuth refreshed",
    "drive_move_processing": "Original moved to the administrator Processing folder",
    "drive_verify_processing": "Processing copy downloaded and verified",
    "gmail_query": "Filtered Gmail inbox queried",
    "gmail_authenticated": "Read-only Gmail access succeeded", "gmail_message": "Gmail message discovered",
    "gmail_inspected": "Gmail attachment inspected", "gmail_skip": "Gmail attachment skipped",
    "relevance": "Local invoice relevance evaluated", "drive_intent": "Drive upload identifier saved",
    "drive_link": "Drive reference and source provenance linked",
    "reviewer_drive_uploaded": "PDF uploaded to the isolated reviewer Drive inbox",
    "drive_processing": "Original moved to the isolated Processing folder",
    "gmail_attachment": "Gmail attachment identified and downloaded", "gmail_handoff": "Attachment uploaded to Drive",
    "validation_started": "File validation started", "file_validated": "File validation completed",
    "fingerprint": "SHA-256 fingerprint generated", "duplicate": "Existing document matched; no new job created",
    "duplicate_check": "Workspace content identity checked",
    "stored": "Original document stored", "queue": "Job registered in the queue",
    "deferred": "Processing deferred until allowance or capacity is available",
    "claim": "Worker obtained an atomic claim", "quota": "Processing limits and budget checked",
    "bridge_prepared": "Bridge request prepared", "bridge_start": "Direct Bridge inference started",
    "bridge_reply": "Bridge replied", "schema": "Structured response checked",
    "finance": "Printed arithmetic checked", "exceptions": "Exception rules evaluated",
    "business_duplicate": "Business duplicate evaluation recorded", "decision": "Routing decision recorded",
    "persisted": "Extraction and decision committed", "expenditure": "Inference expenditure recorded",
    "routing": "Original document routed", "completed": "Processing completed",
    "revalidated": "Historical financial validation updated",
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
    "CONCURRENCY_LIMIT", "GLOBAL_CONCURRENCY_LIMIT", "BUDGET_LIMIT", "GLOBAL_BUDGET_LIMIT",
    "PLATFORM_CAPACITY", "INFERENCE_DISABLED", "DUPLICATE_ATTEMPT", "DUPLICATE_CONTENT",
    "DUPLICATE_INVOICE_NUMBER", "INSUFFICIENT_CREDITS", "SERVICE_UNAVAILABLE",
    "UNSUPPORTED_ATTACHMENT", "INLINE_ATTACHMENT", "SENDER_FILTER", "IRRELEVANT_PDF",
    "RELEVANCE_REVIEW", "GMAIL_ALREADY_SEEN", "MULTIPLE_INVOICES_REVIEW", "ENCRYPTED_PDF_REVIEW",
    "INVALID_AI_RESPONSE", "UNCERTAIN_API_SUBMISSION", "ROUTING_FAILED", "TRY_LATER",
}
TRIGGER = ContextVar("execution_trigger", default=None)


@contextmanager
def triggered(kind, execution, *, role=None, requested_at=None, started_at=None):
    context = {"trigger": kind, "trigger_id": execution, "initiator_role": role,
               "requested_at": requested_at, "execution_started_at": started_at,
               "queue_wait_ms": max(0, started_at - requested_at)
               if started_at is not None and requested_at is not None else None}
    token = TRIGGER.set(context)
    try:
        yield
    finally:
        TRIGGER.reset(token)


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
    values = data or {}
    if values.get("internal_transfer") is True:
        clean["internal_transfer"] = True
    if values.get("trigger") in ("scheduled", "manual", "upload"):
        clean["trigger"] = values["trigger"]
    if values.get("initiator_role") in ("admin", "reviewer"):
        clean["initiator_role"] = values["initiator_role"]
    if values.get("relevance") in ("likely", "irrelevant", "uncertain", "multiple"):
        clean["relevance"] = values["relevance"]
    if values.get("mode") in ("direct", "batch"):
        clean["mode"] = values["mode"]
    if values.get("synthetic_demo_authorization") == "admin_sha256_allowlist":
        clean["synthetic_demo_authorization"] = values["synthetic_demo_authorization"]
    if safe_identifier(values.get("trigger_id")):
        clean["trigger_id"] = values["trigger_id"]
    for key in ("requested_at", "execution_started_at", "queue_wait_ms"):
        if type(values.get(key)) is int and 0 <= values[key] <= 10**14:
            clean[key] = values[key]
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
                code if code in CODES else None, json.dumps(safe_metadata({**(TRIGGER.get() or {}), **(metadata or {})})),
                f"{execution}:{stage}:{code or ''}" if once else None))


def safe_identifier(value):
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,180}", value):
        return value
    return None
