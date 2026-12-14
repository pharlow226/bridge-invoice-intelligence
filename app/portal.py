"""Local authenticated portal. Deployment and billable execution are separate stages."""

import argparse
import asyncio
import csv
import getpass
import hashlib
import hmac
import io
import json
import os
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.invoice_interpretation import interpret_invoice
from app.execution_events import safe_identifier, stamp, triggered
from app.finding_registry import recommended_actions_from_findings
from app.job_repository import InvoiceJobRepository
from app.main import PUBLIC, app as public_app
from app.operator_requests import ACTIONS, REVIEWER_PROCESS, OperatorRequests
from app.portal_accounts import PortalAccounts
from app.portal_analytics import WorkspaceAnalytics, usage_breakdown, usage_totals
from app.provider_account import account_snapshot
from app.processing_engine import ProcessingEngine
from app.reviewer_drive_storage import ReviewerDriveStorage
from app.runtime_settings import RuntimeSettings, flag
from app.scan_history import ScanHistory
from app.usage_ledger import UsageLedger, sanitize_deferral

ROOT = Path(__file__).resolve().parents[1]
LOCAL_ORIGIN = "http://127.0.0.1:8766"
COOKIE = "invoice_session"
MAX_FILE = 5_000_000
MAX_FILES = 3
MAX_PAGES = 5
PARSER_SLOTS = threading.BoundedSemaphore(1)
PDF_CHECK = """
import sys
from pypdfium2 import PdfDocument, PdfiumError, raw
try:
    document = PdfDocument(sys.stdin.buffer.read())
except PdfiumError as error:
    sys.exit(4 if error.err_code == raw.FPDF_ERR_PASSWORD else 1)
with document as pdf:
    if not len(pdf):
        sys.exit(1)
    if len(pdf) > int(sys.argv[1]):
        sys.exit(3)
    if raw.FPDF_GetSecurityHandlerRevision(pdf.raw) >= 0:
        sys.exit(4)
    try:
        for index in range(len(pdf)):
            pdf[index].close()
    except PdfiumError:
        sys.exit(1)
"""


def validate_pdf(content, max_pages=MAX_PAGES):
    if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
        raise HTTPException(422, "Choose a valid PDF.")
    if not PARSER_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "PDF validation is busy. Try again shortly.")
    try:
        result = subprocess.run([sys.executable, "-c", PDF_CHECK, str(max_pages)],
                                input=content, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=8, check=False)
    except subprocess.TimeoutExpired:
        raise HTTPException(422, "PDF validation timed out.") from None
    finally:
        PARSER_SLOTS.release()
    if result.returncode == 3:
        raise HTTPException(422, {"code": "PAGE_LIMIT", "message": f"Choose a PDF with up to {max_pages} pages."})
    if result.returncode == 4:
        raise HTTPException(422, {"code": "ENCRYPTED_PDF_REVIEW", "message": "Choose an unencrypted PDF."})
    if result.returncode:
        raise HTTPException(422, f"Choose a readable, unencrypted PDF with up to {max_pages} pages.")


class Credentials(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class DemoControl(BaseModel):
    paused: bool


def create_portal(root: Path, origin=LOCAL_ORIGIN, *, sample_path=None, clock=time.time, settings=None, pilot_receipt=None, trace_stream_ticks=15, reviewer_storage=None):
    settings = settings or RuntimeSettings()
    storage_factory = reviewer_storage or (
        ReviewerDriveStorage.configured if flag(os.environ, "REVIEWER_DRIVE_ENABLED") else None
    )

    def expired(session, record):
        if session["role"] != "reviewer":
            return False
        if record.get("filename") == "Expired document" or record.get("portal_filename") == "Expired document":
            return True
        outcome_raw = record.get("outcome_json")
        if isinstance(outcome_raw, str):
            try:
                if json.loads(outcome_raw).get("retention_expired"):
                    return True
            except ValueError:
                pass
        elif isinstance(record.get("outcome"), dict) and record["outcome"].get("retention_expired"):
            return True
        if record.get("first_received"):
            return ReviewerDriveStorage.expired(record, clock(), settings.retention_hours)
        return False

    def expires_at_ms_for(session, first_received):
        if session["role"] != "reviewer" or not first_received:
            return None
        received = datetime.fromisoformat(first_received).replace(tzinfo=timezone.utc)
        return int((received + timedelta(hours=settings.retention_hours)).timestamp() * 1000)
    root.mkdir(parents=True, exist_ok=True)
    accounts = PortalAccounts(root / "accounts.sqlite", clock, session_secret=settings.session_secret,
                              session_hours=settings.session_hours)
    secure = origin.startswith("https://")
    host = origin.split("://", 1)[1].split(":", 1)[0]
    if not secure and origin != LOCAL_ORIGIN:
        raise ValueError("HTTP is supported only for local development")
    if secure and len(settings.session_secret) < 32:
        raise ValueError("Secure portal requires SESSION_SECRET")
    if settings.admin_email.casefold() == settings.demo_email.casefold():
        raise ValueError("Administrator and reviewer identities must differ")
    if settings.admin_password:
        accounts.provision(settings.admin_email, settings.admin_password, "admin", rotate=True)
    if settings.demo_password:
        accounts.provision(settings.demo_email, settings.demo_password, "reviewer", rotate=True)
    usage = UsageLedger(root / "usage.sqlite", settings, clock)
    if pilot_receipt is not None:
        from app.stage5c import RECEIPT_SHA256

        receipt_bytes = pilot_receipt.read_bytes()
        if hashlib.sha256(receipt_bytes).hexdigest() != RECEIPT_SHA256:
            raise ValueError("Historical pilot receipt hash does not match")
        usage.record_admin_response(workspace="local-drive-pilot", account=settings.admin_email, job=1,
                                    source="drive", mode="direct", receipt=json.loads(receipt_bytes),
                                    timestamp=int(datetime(2026, 12, 6, tzinfo=ZoneInfo("Africa/Lagos")).timestamp()))
    portal = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    portal.add_middleware(TrustedHostMiddleware, allowed_hosts=[host])
    portal.state.accounts = accounts
    portal.state.usage = usage
    requests = OperatorRequests(root / "operator.sqlite")
    scans = ScanHistory(requests)

    def worker_status():
        from app.background_worker import read_status

        return read_status(root, clock())

    @portal.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return Response('{"detail":"Invalid request fields."}', 422, media_type="application/json")

    @portal.exception_handler(StarletteHTTPException)
    async def restriction(request, error):
        detail = error.detail
        if not isinstance(detail, dict):
            code = {400: "INVALID_UPLOAD", 403: "ACCESS_DENIED", 413: "SIZE_LIMIT",
                    422: "INVALID_PDF", 429: "TRY_LATER"}.get(error.status_code, "REQUEST_FAILED")
            detail = {"code": code, "message": detail}
        return Response(json.dumps({"detail": detail}), error.status_code, media_type="application/json")

    @portal.middleware("http")
    async def guard_body(request, call_next):
        if request.method == "POST":
            if request.headers.get("origin") != origin:
                return Response('{"detail":"Invalid request origin."}', 403, media_type="application/json")
            limit = (settings.max_file_bytes * settings.max_files + 32_768
                     if request.url.path == "/portal/upload" else 4096)
            buffer = bytearray()
            async for chunk in request.stream():
                if len(buffer) + len(chunk) > limit:
                    if request.url.path == "/portal/upload":
                        try:
                            session = identity(request, write=True)
                        except HTTPException:
                            pass
                        else:
                            repo = await asyncio.to_thread(jobs, session)
                            await asyncio.to_thread(repo.trace, uuid4().hex, "failure", source="portal",
                                                    status="failed", code="SIZE_LIMIT",
                                                    metadata={"max_bytes": limit})
                    return Response('{"detail":{"code":"SIZE_LIMIT","message":"Reduce the number or size of PDFs and try again."}}', 413,
                                    media_type="application/json")
                buffer.extend(chunk)
            request._body = bytes(buffer)
        response = await call_next(request)
        if request.url.path.startswith("/portal"):
            response.headers.update({"Cache-Control": "no-store", "X-Frame-Options": "DENY",
                                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
        return response

    def identity(request, *, write=False, admin=False):
        token = request.cookies.get(COOKIE)
        session = accounts.session(token)
        if session is None:
            raise HTTPException(401, "Sign in to continue.")
        if session["role"] == "reviewer" and not settings.enabled:
            raise HTTPException(403, "Reviewer access is disabled.")
        if write and not hmac.compare_digest(request.headers.get("x-csrf-token", ""), session["csrf"]):
            raise HTTPException(403, "Invalid form token.")
        if admin and session["role"] != "admin":
            raise HTTPException(403, "Administrator access required.")
        return session

    def jobs(session):
        if session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
            return InvoiceJobRepository(Path(os.environ["DRIVE_STATE_FILE"]).with_suffix(".sqlite"))
        workspace = root / session["workspace"]
        workspace.mkdir(exist_ok=True)
        return InvoiceJobRepository(workspace / "jobs.sqlite")

    @portal.get("/", response_class=HTMLResponse)
    def home():
        html = (PUBLIC / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace('>Explore the workflow</a>', '>Explore the workflow</a>'
                                         '<a class="button secondary" href="/portal">Try Live Demo</a>', 1))

    @portal.get("/portal", response_class=HTMLResponse)
    def page():
        html = Path(__file__).with_name("portal.html").read_text(encoding="utf-8")
        return HTMLResponse(html)

    @portal.post("/portal/login")
    def login(request: Request, credentials: Credentials):
        token, throttled = accounts.sign_in(credentials.email, credentials.password,
                                            request.client.host if request.client else "unknown")
        if throttled:
            raise HTTPException(429, "Too many sign-in attempts. Try again later.")
        if token is None:
            raise HTTPException(401, "Email or password is incorrect.")
        session = accounts.session(token)
        if session is None:
            raise HTTPException(401, "Sign in to continue.")
        if session["role"] == "reviewer" and not settings.enabled:
            accounts.logout(token)
            raise HTTPException(403, "Reviewer access is disabled.")
        if previous := request.cookies.get(COOKIE):
            accounts.logout(previous)
        response = Response(status_code=204)
        response.set_cookie(COOKIE, token, max_age=accounts.session_seconds, httponly=True, secure=secure,
                            samesite="strict", path="/portal")
        return response

    @portal.post("/portal/logout")
    def logout(request: Request):
        identity(request, write=True)
        accounts.logout(request.cookies[COOKIE])
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/portal", secure=secure, httponly=True, samesite="strict")
        return response

    def configuration(session):
        runtime = worker_status()
        base = {
            "files": settings.max_files, "size": settings.max_file_bytes, "pages": settings.max_pages,
            "daily": settings.daily_files, "concurrent": settings.max_concurrent,
            "retention_hours": settings.retention_hours, "timezone": settings.timezone,
            "worker_online": bool(runtime.get("online")),
            "scheduler_enabled": bool(runtime.get("scheduler_enabled")),
            "batch_enabled": bool(settings.batch_enabled and runtime.get("scheduler_enabled")
                                  and runtime.get("operations", {}).get("batch_submit", {}).get("enabled")),
            "live_inference": bool(settings.live_inference and not usage.summary()["paused"]
                                   and runtime["ready"]),
        }
        if session["role"] == "reviewer":
            base.update({
                "daily_budget_minor": settings.demo_daily_kobo,
                "monthly_budget_minor": settings.demo_monthly_kobo,
                "reservation_minor": settings.demo_reserve_kobo,
            })
        elif session["role"] == "admin":
            base.update({
                "admin_daily_budget_minor": settings.admin_daily_kobo,
                "admin_monthly_budget_minor": settings.admin_monthly_kobo,
                "admin_daily_submissions": settings.admin_daily_submissions,
                "admin_max_concurrent": settings.admin_max_concurrent,
                "admin_reservation_minor": settings.admin_reserve_kobo,
                "global_daily_budget_minor": settings.global_daily_kobo,
                "global_monthly_budget_minor": settings.global_monthly_kobo,
                "global_max_concurrent": settings.global_max_concurrent,
            })
        return base

    def workspace_deferrals(session):
        raw = analytics(session, include_expired=False).deferrals()
        return {job_id: sanitize_deferral(row, session["role"]) for job_id, row in raw.items()}

    def reviewer_usage_view(session):
        summary = usage.summary(session["email"], workspace=session["workspace"])
        deferred = workspace_deferrals(session)
        summary["deferred_jobs"] = len(deferred)
        if deferred:
            summary["deferral"] = next(iter(deferred.values()))
        else:
            denial = usage.check_admission(
                workspace=session["workspace"], role="reviewer", mode="direct",
            )
            summary["deferral"] = (
                denial.public_for("reviewer")
                if denial is not None and denial.code != "INFERENCE_DISABLED"
                else None
            )
        return summary

    def admin_deferred_summary():
        total = 0
        admin_count = 0
        reviewer_count = 0
        by_reason = {}
        seen_paths = set()
        for account in accounts.workspaces():
            role = account["role"]
            shared = role == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
            path = (Path(os.environ["DRIVE_STATE_FILE"]).with_suffix(".sqlite") if shared
                    else root / account["workspace"] / "jobs.sqlite")
            key = (role, str(path))
            if key in seen_paths:
                continue
            seen_paths.add(key)
            cutoff = None
            if role == "reviewer":
                cutoff = (datetime.fromtimestamp(clock(), timezone.utc)
                          - timedelta(hours=settings.retention_hours)).strftime("%Y-%m-%d %H:%M:%S")
            counts = WorkspaceAnalytics(
                path, shared=shared, cutoff=cutoff,
                journal=Path(os.environ["DRIVE_STATE_FILE"]) if shared else None,
            ).deferred_counts()
            total += counts["total"]
            if role == "admin":
                admin_count += counts["total"]
            else:
                reviewer_count += counts["total"]
            for reason_code, count in counts["by_reason"].items():
                by_reason[reason_code] = by_reason.get(reason_code, 0) + count
        return {
            "total": total, "admin": admin_count, "reviewer": reviewer_count,
            "by_reason": dict(sorted(by_reason.items())),
        }

    @portal.get("/portal/config")
    def runtime_configuration(request: Request):
        session = identity(request)
        return {"limits": configuration(session),
                "usage": reviewer_usage_view(session) if session["role"] == "reviewer" else None}

    def dashboard_documents(session, repository):
        records = repository.portal_documents()
        if session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
            portal_jobs = {row["job_id"] for row in records}
            drive_rows = [row for row in repository.administrator_drive_documents()
                          if row["source"] != "portal" or row["job_id"] not in portal_jobs]
            canonical_drive_jobs = {row["job_id"] for row in drive_rows}
            records = [row for row in records if row["job_id"] not in canonical_drive_jobs] + drive_rows
        return records

    @portal.get("/portal/state")
    def state(request: Request, offset: int = 0, q: str = "", status: str = "", destination: str = "",
              source: str = "", view: str = "", sort: str = ""):
        session = identity(request)
        shared_admin = session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
        workspace_analytics = analytics(session, include_expired=False)
        raw_records = workspace_analytics.inventory()
        expired_documents = workspace_analytics.expired_count() if session["role"] == "reviewer" else 0
        ledger_costs = usage.workspace_job_costs(
            role=session["role"], workspace=session["workspace"], shared_admin=shared_admin,
        )
        deferred_map = workspace_deferrals(session)
        counts = {key: 0 for key in ("queued", "claimed", "submitting", "uncertain", "extracted", "routed")}
        known_costs = []
        records = []
        for record in raw_records:
            if expired(session, record):
                continue
            cost_entry = ledger_costs.get(record["job_id"])
            if cost_entry is not None:
                if cost_entry["reported_ngn"] is not None:
                    record["cost_ngn"] = cost_entry["reported_ngn"]
                record["reported_minor"] = cost_entry["reported_minor"]
                record["estimated_minor"] = cost_entry["estimated_minor"]
            else:
                record["reported_minor"] = None
                record["estimated_minor"] = None
            record["deferral"] = (
                deferred_map.get(record["job_id"]) if record["state"] == "queued" else None
            )
            first_received = record.pop("first_received", None)
            if session["role"] == "reviewer":
                record["expires_at_ms"] = expires_at_ms_for(session, first_received)
            record["total"] = record.pop("amount")
            record["normalized_total"] = record.pop("normalized_amount", None)
            record["formatted_total"] = record.pop("formatted_amount", None)
            counts[record["state"]] += 1
            if record["cost_ngn"] is not None:
                known_costs.append(Decimal(record["cost_ngn"]))
            records.append(record)

        def matches_view(row):
            if view == "queue":
                return row["state"] in {"queued", "claimed", "submitting", "extracted"}
            if view == "scheduled":
                return row["mode"] == "batch"
            if view == "attention":
                return row["destination"] == "04_Human_Review" or row["state"] == "uncertain"
            if view == "failed":
                return row["destination"] == "05_Failed"
            if view == "duplicates":
                return bool(row["duplicate_sightings"])
            return True

        visible = [row for row in records if (not status or row["state"] == status)
                   and (not destination or row["destination"] == destination)
                   and (not source or row["source"] == source) and matches_view(row)
                   and q.casefold() in f'{row["filename"]} {row["invoice_number"] or ""} {row["supplier_name"] or ""} {row.get("purchase_order_number") or ""} {row.get("payment_reference") or ""}'.casefold()]
        if sort == "processed_at_desc":
            visible.sort(key=lambda r: (r["processed_at_ms"] is None, -(r["processed_at_ms"] or 0), -r["job_id"]))
        elif sort == "processed_at_asc":
            visible.sort(key=lambda r: (r["processed_at_ms"] is None, r["processed_at_ms"] or 0, r["job_id"]))
        usage_view = reviewer_usage_view(session) if session["role"] == "reviewer" else None
        if usage_view is not None:
            usage_view["active_documents"] = len(records)
            usage_view["expired_documents"] = expired_documents
        return {"role": session["role"], "csrf": session["csrf"], "counts": counts,
                "reported_total_ngn": str(sum(known_costs)) if known_costs else None,
                "duplicate_sightings": sum(row["duplicate_sightings"] for row in records),
                "active_documents": len(records),
                "expired_documents": expired_documents,
                "total": len(visible), "records": visible[max(0, offset):max(0, offset) + 25],
                "limits": configuration(session),
                "usage": usage_view}

    def check_trace_retention(repo, session, job=None, rows=()):
        if session["role"] != "reviewer":
            return
        if job is not None:
            item = next((d for d in repo.portal_documents() if d["job_id"] == job), None)
            if item is not None and not expired(session, item):
                return
        elif rows:
            oldest = min(row["started_ms"] for row in rows) / 1000
            if oldest > clock() - settings.retention_hours * 3600:
                return
        raise HTTPException(404, "Execution not found in this workspace.")

    def trace_selection(repo, ref, session):
        workspace = session["workspace"]
        if ref.startswith("op:") and requests.get(ref, workspace) is None:
            raise HTTPException(404, "Execution not found in this workspace.")
        if ref.startswith("job:") and ref[4:].isdigit() and len(ref) < 22:
            job = int(ref[4:])
            summary = repo.trace_summary(job)
            if summary:
                check_trace_retention(repo, session, job)
                return {"job": job}, summary
        elif safe_identifier(ref):
            matching = repo.events(execution=ref)
            if matching:
                if ref.startswith("op:"):
                    return {"execution": ref}, None
                job = matching[-1]["job"]
                check_trace_retention(repo, session, job, matching)
                return {"execution": ref}, repo.trace_summary(job) if job else None
        raise HTTPException(404, "Execution not found in this workspace.")

    def operation_snapshot(repo, ref, session):
        saved = requests.get(ref, session["workspace"])
        if saved is None:
            raise HTTPException(404, "Execution not found in this workspace.")
        events = repo.events(execution=ref)
        job_ids = repo.operation_job_ids(ref)
        terminal_jobs = {"routed", "uncertain"}
        pending = sum((repo.trace_summary(job) or {}).get("state") not in terminal_jobs for job in job_ids)
        finished_event = any(row["stage"] in {"operation_finished", "operation_interrupted"} for row in events)
        inference_jobs = {row["job"] for row in events if row["job"] is not None
                          and row["stage"] in {"bridge_start", "batch_reconcile"}}
        shared_admin = session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
        job_costs = usage.workspace_job_costs(role=session["role"], workspace=session["workspace"],
                                              shared_admin=shared_admin)
        measured = [job_costs[job] for job in inference_jobs if job in job_costs]
        reported = [row["reported_minor"] for row in measured if row["reported_minor"] is not None]
        token_values = [row["total_tokens"] for row in measured if row["total_tokens"] is not None]
        return {key: saved[key] for key in ("action", "state", "requested", "started", "finished", "count")} | {
            "worker_online": worker_status().get("online", False),
            "pending_jobs": pending,
            "terminal": saved["state"] in {"completed", "failed", "interrupted"} and pending == 0 and finished_event,
            "inference_attempts": len(inference_jobs),
            "priced_attempts": len(reported),
            "reported_minor": sum(reported) if reported else None,
            "token_attempts": len(token_values),
            "total_tokens": sum(token_values) if token_values else None,
        }

    def summary_view(summary, *, session=None, job_id=None):
        if summary is None:
            return None
        outcome = json.loads(summary["outcome"] or "{}")
        receipt = outcome.get("receipt", {})
        decision = outcome.get("decision", {})
        invoice = json.loads(summary["extraction_json"] or "{}")
        usage_data = receipt.get("usage") or {}
        from app.usage_ledger import reported_or_estimated

        mode = "batch" if outcome.get("batch_id") else summary["mode"]
        reported, estimated = reported_or_estimated(receipt, mode)
        resolved_job = job_id if job_id is not None else summary.get("job_id")
        if session is not None and resolved_job is not None:
            shared_admin = session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
            ledger_cost = usage.job_expenditure(
                role=session["role"], workspace=session["workspace"], job=resolved_job,
                shared_admin=shared_admin, attempt=outcome.get("billing_attempt"),
                request_id=receipt.get("request_id"), batch_id=outcome.get("batch_id"),
            )
            if ledger_cost is not None:
                if ledger_cost["reported_minor"] is not None:
                    reported, estimated = ledger_cost["reported_minor"], None
                elif reported is None and ledger_cost["estimated_minor"] is not None:
                    estimated = ledger_cost["estimated_minor"]
        invoice_number = invoice.get("invoice_number")
        if isinstance(invoice_number, str) and safe_identifier(invoice_number.replace("/", "-")) is None:
            invoice_number = None
        from app.finding_registry import recommended_actions_from_findings
        finding_rows = decision.get("findings") or []
        codes = decision.get("reason_codes") or []
        checks = decision.get("check_states")
        reasons = [item.get("label") for item in finding_rows if isinstance(item, dict) and item.get("label")]
        if not reasons and decision.get("folder") == "04_Human_Review":
            reasons = recommended_actions_from_findings([], codes)
        if decision.get("folder") == "04_Human_Review" and decision.get("document_classification") in {"SYNTHETIC", "SAMPLE"}:
            policy_reason = "The active synthetic document safety policy requires Human Review."
            if not any("synthetic document safety policy" in reason.lower() for reason in reasons):
                reasons.insert(0, policy_reason)
        validation = ("Failed" if isinstance(checks, dict) and "failed" in checks.values()
                      else "Uncheckable" if not isinstance(checks, dict) or "uncheckable" in checks.values()
                      else "Passed")
        if "INVALID_AI_RESPONSE" in codes:
            validation = "Uncheckable"
        return {"state": summary["state"], "sources": summary["sources"], "mode": mode,
                "invoice_number": invoice_number if isinstance(invoice_number, str) else None,
                "model": safe_identifier(receipt.get("model")),
                "request_id": safe_identifier(receipt.get("request_id")),
                "batch_id": safe_identifier(outcome.get("batch_id")),
                "input_tokens": usage_data.get("prompt_tokens"), "output_tokens": usage_data.get("completion_tokens"),
                "reported_minor": reported, "estimated_minor": estimated, "latency_ms": receipt.get("latency_ms"),
                "destination": safe_identifier(decision.get("folder")),
                "reason_codes": [code for code in codes if safe_identifier(code)],
                "review_reasons": reasons, "financial_validation": validation,
                "document_classification": decision.get("document_classification") or "UNKNOWN",
                "arithmetic_passed": all(decision["arithmetic"].values()) if decision.get("arithmetic") else None}

    def analytics(session, *, include_expired=False):
        shared = session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
        path = (Path(os.environ["DRIVE_STATE_FILE"]).with_suffix(".sqlite") if shared
                else root / session["workspace"] / "jobs.sqlite")
        cutoff = None
        if not include_expired and session["role"] == "reviewer":
            cutoff = (datetime.fromtimestamp(clock(), timezone.utc)
                      - timedelta(hours=settings.retention_hours)).strftime("%Y-%m-%d %H:%M:%S")
        return WorkspaceAnalytics(path, shared=shared, cutoff=cutoff,
                                  journal=Path(os.environ["DRIVE_STATE_FILE"]) if shared else None)

    def analytics_usage(session, **filters):
        if session["role"] == "reviewer":
            filters.update(workspace=session["workspace"], role="reviewer")
        try:
            return usage.expenditure(**filters)["expenditure"]
        except ValueError:
            raise HTTPException(422, "Invalid reporting period or date range.") from None

    @portal.get("/portal/analytics/overview")
    def analytics_overview(request: Request):
        session = identity(request)
        rows = analytics_usage(session)
        overview = analytics(session).overview(rows)
        if session["role"] == "admin":
            overview["usage_breakdown"] = usage_breakdown(rows)
        return overview

    @portal.get("/portal/analytics/expenditure")
    def analytics_expenditure(request: Request, period: str = "all", model: str = "", source: str = "",
                              workspace: str = "", mode: str = "", role: str = "",
                              start: date | None = None, end: date | None = None):
        session = identity(request)
        rows = analytics_usage(session, period=period, model=model, source=source, workspace=workspace,
                               mode=mode, role=role, start_date=start, end_date=end)
        return {"currency": "NGN", "totals": usage_totals(rows), "expenditure": rows}

    @portal.get("/portal/analytics/invoices")
    def analytics_invoices(request: Request, limit: int = Query(25, ge=1, le=100),
                           offset: int = Query(0, ge=0, le=100000), q: str = Query("", max_length=256),
                           source: str = "", status: str = "", destination: str = "", sort: str = ""):
        return analytics(identity(request)).invoices(limit, offset, q, source, status, destination, sort=sort)

    @portal.get("/portal/duplicates")
    def duplicate_activity(request: Request, limit: int = Query(25, ge=1, le=100),
                           offset: int = Query(0, ge=0, le=100000), q: str = Query("", max_length=256),
                           source: str = "", category: str = ""):
        return analytics(identity(request)).duplicates(limit, offset, q, source, category)

    @portal.get("/portal/uploads/history")
    def upload_history(request: Request, limit: int = Query(25, ge=1, le=100),
                       offset: int = Query(0, ge=0, le=100000)):
        return analytics(identity(request)).uploads(limit, offset)

    @portal.get("/portal/executions/active")
    def active_executions(request: Request, limit: int = Query(100, ge=1, le=100),
                          offset: int = Query(0, ge=0, le=100000)):
        return analytics(identity(request)).active(limit, offset)

    @portal.get("/portal/executions/history")
    def execution_history(request: Request, limit: int = Query(25, ge=1, le=100),
                          offset: int = Query(0, ge=0, le=100000), q: str = Query("", max_length=256),
                          source: str = "", mode: str = "", outcome: str = "", status: str = "",
                          start_ms: int | None = Query(None, ge=0, le=2**63 - 1),
                          end_ms: int | None = Query(None, ge=0, le=2**63 - 1)):
        session = identity(request)
        return analytics(session).history(limit, offset, q, source, mode, outcome, start_ms, end_ms,
                                          requests.path if session["role"] == "admin" else None,
                                          session["workspace"], status=status)

    @portal.get("/portal/ingestions/{source}/scans")
    def scan_history(request: Request, source: str, limit: int = Query(25, ge=1, le=100),
                     offset: int = Query(0, ge=0, le=10000), durable: bool = False,
                     status: str = "", trigger: str = ""):
        session = identity(request, admin=True)
        if source not in {"gmail", "drive"}:
            raise HTTPException(404, "Ingestion channel not found.")
        if durable:
            return scans.scans(session["workspace"], source, int(clock() * 1000), limit, offset, status, trigger)
        result = analytics(session).scans(requests.path, session["workspace"], source, limit, offset)
        task = worker_status().get("tasks", {}).get(source, {})
        if task.get("attempted_at") is not None:
            result["latest_automatic"] = {
                "started_ms": task["attempted_at"] * 1000,
                "status": "completed" if task.get("status") == "ok" else "unavailable",
                "recorded_result_count": task.get("count"),
                **{key: task.get("counts", {}).get(key)
                   for key in ("inspected", "eligible", "skipped", "duplicates", "uploaded")},
            }
        return result

    @portal.get("/portal/ingestions/gmail/skipped")
    def skipped_attachments(request: Request, limit: int = Query(25, ge=1, le=100),
                            offset: int = Query(0, ge=0, le=100000), durable: bool = False,
                            scan: str = Query("", max_length=180), reason: str = Query("", max_length=80)):
        session = identity(request, admin=True)
        if durable:
            return scans.attachments(session["workspace"], int(clock() * 1000), limit, offset, scan, reason)
        return analytics(session).gmail_skipped(limit, offset)

    @portal.get("/portal/traces")
    def traces(request: Request):
        session = identity(request)
        return {"traces": [row for row in jobs(session).trace_list()
                           if not row["execution"].startswith("op:")
                           or requests.get(row["execution"], session["workspace"])]}

    @portal.get("/portal/traces/{ref}")
    def trace_history(request: Request, ref: str, after: int = 0):
        session = identity(request)
        repo = jobs(session)
        selector, summary = trace_selection(repo, ref, session)
        operation = None
        if ref.startswith("op:"):
            operation = operation_snapshot(repo, ref, session)
        rows = repo.events(**selector, after=min(max(0, after), 2**63 - 1))
        trace_job = selector.get("job") or (rows[-1]["job"] if rows else None)
        return {"events": analytics(session).annotate_intake(rows),
                "summary": summary_view(summary, session=session, job_id=trace_job), "operation": operation}

    @portal.get("/portal/traces/{ref}/stream")
    async def trace_stream(request: Request, ref: str, after: int = 0):
        session = identity(request)
        repo = jobs(session)
        selector, _ = trace_selection(repo, ref, session)
        cursor = request.headers.get("last-event-id", "")
        supplied = int(cursor) if cursor.isdigit() and len(cursor) < 19 else 0
        token = request.cookies.get(COOKIE)

        async def events():
            position = min(max(0, after, supplied), 2**63 - 1)
            # Bounded streams reconnect with the last persisted event ID.
            for _ in range(trace_stream_ticks):
                current = await asyncio.to_thread(accounts.session, token)
                if (await request.is_disconnected() or current is None
                        or current["workspace"] != session["workspace"]):
                    return
                try:
                    _, summary = await asyncio.to_thread(trace_selection, repo, ref, session)
                except HTTPException:
                    return
                rows = await asyncio.to_thread(repo.events, **selector, after=position)
                rows = await asyncio.to_thread(analytics(session).annotate_intake, rows)
                for row in rows:
                    position = row["id"]
                    yield f"id: {position}\nevent: stage\ndata: {json.dumps(row)}\n\n"
                if rows:
                    trace_job = selector.get("job") or rows[-1]["job"]
                    yield f"event: summary\ndata: {json.dumps(summary_view(summary, session=session, job_id=trace_job))}\n\n"
                    trace_terminal = (summary and summary["state"] in {"routed", "uncertain"}
                                      or selector.get("execution") and rows[-1]["status"] in {"failed", "skipped"})
                    if len(rows) < 200 and not ref.startswith("op:") and trace_terminal:
                        yield "event: finished\ndata: {}\n\n"
                        return
                elif position:
                    yield ": heartbeat\n\n"
                if ref.startswith("op:"):
                    operation = await asyncio.to_thread(operation_snapshot, repo, ref, session)
                    if operation["terminal"] and len(rows) < 200:
                        yield "event: finished\ndata: {}\n\n"
                        return
                await asyncio.sleep(1)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})

    @portal.get("/portal/documents/{doc_id}")
    def detail(request: Request, doc_id: str):
        session = identity(request)
        repository = jobs(session)
        document = next((d for d in dashboard_documents(session, repository) if d["document_id"] == doc_id), None)
        if document is None and session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
            document = next((d for d in repository.portal_documents() if d["document_id"] == doc_id), None)
        if document is None or expired(session, document):
            raise HTTPException(404, "Invoice not found.")
        document["download_available"] = bool(document.pop("original_available", 0)) if doc_id.startswith(
            "drive-job:") else True
        document.pop("sha256", None)
        first_received = document.pop("first_received", None)
        document["outcome"] = json.loads(document.pop("outcome_json") or "null")
        outcome = document["outcome"]
        if outcome and outcome.pop("provider_error", None):
            outcome["message"] = ("Processing could not finish. Check back later or contact the administrator. "
                                  "The original submission will not be retried automatically.")
        deferral = (sanitize_deferral(repository.deferral(document["job_id"]), session["role"])
                    if document["state"] == "queued" else None)
        document["deferral"] = deferral
        shared_admin = session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
        receipt_meta = (outcome or {}).get("receipt") or {}
        ledger_cost = usage.job_expenditure(
            role=session["role"], workspace=session["workspace"], job=document["job_id"],
            shared_admin=shared_admin, attempt=(outcome or {}).get("billing_attempt"),
            request_id=receipt_meta.get("request_id") or document.get("request_id"),
            batch_id=(outcome or {}).get("batch_id"),
        )
        if ledger_cost is not None and ledger_cost.get("reported_ngn") is not None:
            document["cost_ngn"] = ledger_cost["reported_ngn"]
        supplement = (
            repository.merged_evidence_supplement(document["job_id"])
            if hasattr(repository, "merged_evidence_supplement")
            else repository.latest_discount_supplement(document["job_id"])
        )
        public_supplement = (
            {k: supplement[k] for k in (
                "source", "page", "supporting_text", "verification_method",
                "correction_version", "recorded_at", "discounts", "discount_total",
                "tax_components", "tax_status", "purchase_order_number", "payment_reference",
                "document_classification_evidence", "date_disambiguation", "sources",
            ) if k in supplement}
            if supplement else None
        )
        revalidation_meta = (outcome or {}).get("revalidation")
        timestamps = analytics(session).job_timestamps(document["job_id"])
        if session["role"] == "reviewer":
            timestamps["expires_at_ms"] = expires_at_ms_for(session, first_received)
        document["timestamps"] = timestamps
        document["interpretation"] = interpret_invoice(
            outcome, document["state"], document.get("mode"),
            deferral=deferral, ledger_cost=ledger_cost,
            supplement=public_supplement, revalidation=revalidation_meta,
            timestamps=timestamps,
        )
        history = analytics(session).intake_history(document["job_id"])
        view = document["interpretation"]
        view["intake_history"] = history
        view["sources"] = sorted({history["original_source"], *(
            row["source"] for row in history["counts"] if row["category"] == "duplicate"
        )} - {"unattributed"})
        view["duplicate_events"] = sum(row["count"] for row in history["counts"] if row["category"] == "duplicate")
        view["scan_rechecks"] = sum(row["count"] for row in history["counts"] if row["category"] == "recheck")
        if outcome:
            receipt = outcome.get("receipt") or {}
            decision = outcome.get("decision") or {}
            document["outcome"] = {
                "receipt": {key: receipt[key] for key in
                            ("extraction", "model", "request_id", "usage", "latency_ms", "cost_ngn")
                            if key in receipt and not (key == "extraction" and "INVALID_AI_RESPONSE" in (decision.get("reason_codes") or []))},
                "decision": {key: decision[key] for key in
                             ("folder", "validation_version", "contract_version", "arithmetic",
                              "check_states", "discount_status", "normalized", "normalized_dates",
                              "purchase_order_number", "payment_reference", "tax_status",
                              "subtotal_equals_total", "document_classification", "classification_evidence",
                              "synthetic_policy", "synthetic_demo_authorization", "payment_restriction", "review_priority",
                              "findings", "reason_codes", "reasons") if key in decision},
            }
            if "original_decision" in outcome:
                orig = outcome["original_decision"]
                document["outcome"]["original_decision"] = {
                    key: orig[key] for key in ("folder", "arithmetic", "reason_codes", "reasons") if key in orig
                }
            if revalidation_meta:
                document["outcome"]["revalidation"] = {
                    key: revalidation_meta[key] for key in ("validation_version", "revalidated_at")
                    if key in revalidation_meta
                }
            if public_supplement:
                document["outcome"]["supplement"] = public_supplement
        return document

    @portal.get("/portal/documents/{doc_id}/pdf")
    def pdf(request: Request, doc_id: str, preview: bool = False):
        session = identity(request)
        repository = jobs(session)
        if session["role"] == "reviewer":
            item = next((d for d in repository.portal_documents() if d["document_id"] == doc_id), None)
            if item is None or expired(session, item):
                raise HTTPException(404, "Invoice not found.")
            if storage_factory:
                try:
                    content = storage_factory(root, session["workspace"]).download(item)
                except Exception:
                    raise HTTPException(503, "Reviewer storage temporarily unavailable.") from None
            else:
                content = repository.portal_pdf(doc_id)
        else:
            content = repository.portal_pdf(doc_id)
            if content is None and session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                content = repository.administrator_drive_original(doc_id)
        if not content:
            raise HTTPException(404, "Invoice not found.")
        disposition = "inline" if preview else "attachment"
        return Response(content, media_type="application/pdf", headers={
            "Content-Disposition": f'{disposition}; filename="invoice.pdf"',
            "Content-Security-Policy": "sandbox; default-src 'none'",
        })

    def enqueue(session, documents, mode="direct"):
        engine = ProcessingEngine(jobs(session), lambda: int(clock()))
        results = []
        for trace, name, content in documents:
            with triggered("upload", "upload:" + trace, role=session["role"], requested_at=stamp()):
                engine.jobs.trace(trace, "upload_trigger", source="portal", status="queued",
                                  metadata={"mode": mode})
                job, created = engine.receive("portal", trace, "1", content, filename=name, mode=mode)
            results.append({"job_id": job, "new_job": created, "execution": trace, "filename": name})
        if any(not item["new_job"] for item in results):
            canonical = {row["job_id"]: row for row in analytics(session).inventory()}
            for item in results:
                row = canonical.get(item["job_id"])
                if item["new_job"] or row is None:
                    continue
                item["existing"] = {"document_id": row["document_id"], "source": row["source"],
                                    "state": row["state"], "destination": row["destination"], "mode": row["mode"],
                                    "supplier_name": row["supplier_name"], "invoice_number": row["invoice_number"]}
        return results

    @portal.post("/portal/upload")
    async def upload(request: Request):
        session = identity(request, write=True)
        repo = jobs(session)
        trace = uuid4().hex
        try:
            form_data = await request.form(max_files=settings.max_files, max_fields=2)
        except StarletteHTTPException as error:
            repo.trace(trace, "failure", source="portal", status="failed", code="UPLOAD_LIMIT",
                       metadata={"max_files": settings.max_files})
            raise HTTPException(400, {"code": "UPLOAD_LIMIT", "message":
                                f"Choose up to {settings.max_files} PDFs per upload and try again."}) from error
        try:
            files = form_data.getlist("files")
            mode = form_data.get("mode", "direct")
            if mode not in ("direct", "batch") or (mode == "batch" and not configuration(session)["batch_enabled"]):
                raise HTTPException(400, {"code": "MODE_UNAVAILABLE", "message": "Choose direct processing."})
            if form_data.get("authorized") != "yes" or not 1 <= len(files) <= settings.max_files:
                raise HTTPException(400, f"Confirm authorization and choose up to {settings.max_files} PDFs.")
            documents = []
            rejected = []
            first_error = None
            for file in files:
                trace = uuid4().hex
                started = stamp()
                repo.trace(trace, "portal_upload", source="portal")
                repo.trace(trace, "validation_started", source="portal", status="running", started=started)
                filename = ((file.filename if isinstance(file, UploadFile) else None) or "invoice.pdf")
                filename = filename.replace("\\", "/").split("/")[-1]
                name = "".join(c for c in filename if c.isprintable())[:180] or "invoice.pdf"
                try:
                    if not isinstance(file, UploadFile):
                        raise HTTPException(422, "Choose PDF files.")
                    content = await file.read(settings.max_file_bytes + 1)
                    if len(content) > settings.max_file_bytes:
                        raise HTTPException(413, "PDF exceeds the configured size limit.")
                    await asyncio.to_thread(validate_pdf, content, settings.max_pages)
                except HTTPException as error:
                    first_error = first_error or error
                    code = error.detail.get("code") if isinstance(error.detail, dict) else None
                    repo.trace(trace, "failure", source="portal", status="failed",
                               code=code or ("SIZE_LIMIT" if error.status_code == 413 else "INVALID_PDF"))
                    rejected.append({"filename": name, "status": error.status_code, "detail": error.detail})
                    continue
                repo.trace(trace, "file_validated", source="portal", started=started)
                documents.append((trace, name, content))
            if not documents and first_error:
                raise first_error
        except HTTPException as error:
            code = (error.detail.get("code") if isinstance(error.detail, dict) else None) or (
                "SIZE_LIMIT" if error.status_code == 413 else "TRY_LATER" if error.status_code == 429
                else "INVALID_PDF" if error.status_code == 422 else "INVALID_UPLOAD"
            )
            repo.trace(trace, "failure", source="portal", status="failed", code=code,
                       metadata={"max_bytes": settings.max_file_bytes, "limit": settings.max_pages})
            raise
        finally:
            await form_data.close()
        result = {"queued": await asyncio.to_thread(enqueue, session, documents, mode)}
        if rejected:
            result["rejected"] = rejected
        return result

    @portal.post("/portal/sample")
    def sample(request: Request):
        session = identity(request, write=True)
        path = sample_path or ROOT / "evaluation/demo/clear-invoice.pdf"
        document = path.read_bytes()
        if len(document) > settings.max_file_bytes:
            raise HTTPException(413, "Sample exceeds the configured size limit.")
        repo = jobs(session)
        trace, started = uuid4().hex, stamp()
        repo.trace(trace, "portal_upload", source="portal")
        repo.trace(trace, "validation_started", source="portal", status="running", started=started)
        validate_pdf(document, settings.max_pages)
        repo.trace(trace, "file_validated", source="portal", started=started)
        return {"queued": enqueue(session, [(trace, "synthetic-rivermark.pdf", document)])}

    @portal.get("/portal/report")
    def report(request: Request):
        session = identity(request)
        shared_admin = session["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
        workspace_analytics = analytics(session, include_expired=False)
        repository = jobs(session)
        records = [row for row in workspace_analytics.inventory()
                   if not expired(session, row)]
        ledger_costs = usage.workspace_job_costs(
            role=session["role"], workspace=session["workspace"], shared_admin=shared_admin,
        )
        wat = ZoneInfo(settings.timezone)

        def fmt_wat_ms(ms):
            if ms is None:
                return ""
            return datetime.fromtimestamp(ms / 1000, tz=wat).strftime("%d %b %Y, %I:%M %p WAT")

        def processing_label(row):
            if row.get("state") == "routed":
                return {"03_Processed": "Processed", "04_Human_Review": "Needs Review",
                        "05_Failed": "Failed"}.get(row.get("destination"), "Routed")
            return {"queued": "Pending", "claimed": "Processing", "submitting": "Processing",
                    "extracted": "Processing", "uncertain": "Needs reconciliation"}.get(row.get("state"), row.get("state", ""))

        def required_next_action(row):
            try:
                outcome = repository.processing_outcome(row["job_id"])
            except (KeyError, ValueError):
                outcome = None
            if isinstance(outcome, dict):
                supplement = (
                    repository.merged_evidence_supplement(row["job_id"])
                    if hasattr(repository, "merged_evidence_supplement")
                    else repository.latest_discount_supplement(row["job_id"])
                )
                public_supplement = (
                    {key: supplement[key] for key in (
                        "source", "page", "supporting_text", "verification_method",
                        "correction_version", "recorded_at", "discounts", "discount_total",
                        "tax_components", "tax_status", "purchase_order_number", "payment_reference",
                        "document_classification_evidence", "date_disambiguation", "sources",
                    ) if key in supplement}
                    if supplement else None
                )
                interpretation = interpret_invoice(
                    outcome, row["state"], row.get("mode"), supplement=public_supplement,
                    revalidation=outcome.get("revalidation"),
                    timestamps=workspace_analytics.job_timestamps(row["job_id"]),
                )
                actions = interpretation.get("next_actions") or []
                if actions:
                    return "; ".join(actions)
            if row.get("state") == "routed" and row.get("destination") == "04_Human_Review":
                actions = recommended_actions_from_findings(None, row.get("reason_codes"))
                return "; ".join(actions) if actions else "Review the saved findings and check the original PDF."
            return "Check the execution history for the most recent update."

        def fmt_wat_sec(sec):
            if sec is None:
                return ""
            return datetime.fromtimestamp(sec, tz=wat).strftime("%d %b %Y, %I:%M %p WAT")

        def csv_safe(val):
            if val is None:
                return ""
            s = str(val)
            if s.lstrip().startswith(("=", "+", "-", "@")):
                return "'" + s
            return s

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(("Filename", "Job", "State", "Reported cost NGN", "Received", "Processed at (WAT)",
                         "Revalidated at (WAT)", "Original source",
                         "Duplicate submissions", "Internal Drive transfers", "Routine scan rechecks",
                         "Purchase order", "Payment reference", "Processing status", "Financial validation",
                         "Document classification", "Reason for review", "Required next action"))
        for row in records:
            name = csv_safe(row["filename"])
            cost_entry = ledger_costs.get(row["job_id"])
            cost_value = (
                cost_entry["reported_ngn"] if (cost_entry and cost_entry["reported_ngn"] is not None)
                else row["cost_ngn"]
            )
            writer.writerow((
                name, row["job_id"], row["state"], cost_value, row["created_at"],
                fmt_wat_ms(row.get("processed_at_ms")),
                fmt_wat_sec(row.get("revalidated_at")),
                row["source"], row["duplicate_sightings"], row["internal_transfers"], row["scan_rechecks"],
                csv_safe(row.get("purchase_order_number")),
                csv_safe(row.get("payment_reference")),
                processing_label(row),
                csv_safe(row.get("financial_validation")),
                csv_safe(row.get("document_classification")),
                csv_safe("; ".join(row.get("review_reasons") or [])),
                csv_safe(required_next_action(row)),
            ))
        return Response(buffer.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="invoice-report.csv"'})

    @portal.get("/portal/settings")
    def operations_settings(request: Request):
        identity(request, admin=True)
        return worker_status()

    @portal.get("/portal/admin/operations")
    def operations(request: Request):
        session = identity(request, admin=True)
        runtime = worker_status()
        summary = usage.summary()
        return {"runtime": runtime, "requests": requests.recent(session["workspace"]),
                "manual_enabled": flag(os.environ, "MANUAL_TRIGGER_ENABLED"),
                "actions": ACTIONS, "active_jobs": summary["active"],
                "global_active_jobs": summary["global_active"],
                "global_max_concurrent": settings.global_max_concurrent,
                "synthetic_policy": settings.synthetic_policy,
                "timezone": settings.timezone}

    @portal.post("/portal/admin/operations/{action}", status_code=202)
    def request_operation(request: Request, action: str):
        session = identity(request, write=True, admin=True)
        if action not in ACTIONS:
            raise HTTPException(404, "Operation not found.")
        return enqueue_operation(session, action)

    @portal.post("/portal/process-now", status_code=202)
    def process_now(request: Request):
        session = identity(request, write=True)
        return enqueue_operation(session, REVIEWER_PROCESS if session["role"] == "reviewer" else "portal")

    def enqueue_operation(session, action):
        runtime = worker_status()
        if not flag(os.environ, "MANUAL_TRIGGER_ENABLED") or (
            runtime.get("online") and not runtime.get("manual_enabled")
        ):
            raise HTTPException(409, {"code": "MANUAL_DISABLED", "message": "Manual operations are disabled."})
        if not runtime.get("online"):
            raise HTTPException(409, {"code": "WORKER_OFFLINE", "message": "The private worker is offline. Refresh its status."})
        if not runtime.get("operations", {}).get("portal" if action == REVIEWER_PROCESS else action, {}).get("enabled"):
            raise HTTPException(409, {"code": "INTEGRATION_UNAVAILABLE",
                                      "message": "This integration is unavailable on the private worker."})
        if action in {"portal", REVIEWER_PROCESS}:
            records = [row for row in analytics(session, include_expired=False).inventory()
                       if row["mode"] == "direct" and not expired(session, row)]
            if not any(row["state"] == "queued" for row in records):
                active = next((row for row in records if row["state"] in {"claimed", "submitting"}), None)
                if active:
                    return {"execution": f"job:{active['job_id']}", "created": False}
        execution, created = requests.enqueue(action, session, clock())
        if execution is None:
            raise HTTPException(409, {"code": "ALREADY_RUNNING", "message": "This operation is already queued or running."})
        if created:
            with triggered("manual", execution, role=session["role"], requested_at=stamp()):
                jobs(session).trace(execution, "manual_trigger", status="queued", once=True)
        return {"execution": execution, "created": created}

    @portal.get("/portal/admin/usage")
    def admin_usage(request: Request, period: str = "all", model: str = "", source: str = "",
                    workspace: str = "", mode: str = "", role: str = "",
                    start: date | None = None, end: date | None = None):
        identity(request, admin=True)
        try:
            expenditure = usage.expenditure(period=period, model=model, source=source,
                                            workspace=workspace, mode=mode, role=role,
                                            start_date=start, end_date=end)
        except ValueError:
            raise HTTPException(422, "Invalid expenditure period.") from None
        return {"control": {"paused": usage.summary()["paused"]}, "currency": "NGN", **expenditure,
                "usage_breakdown": usage_breakdown(expenditure["expenditure"]),
                "protection": usage.protection_snapshot(deferred=admin_deferred_summary())}

    @portal.get("/portal/admin/wekoya-account")
    def wekoya_account(request: Request):
        identity(request, admin=True)
        return JSONResponse(account_snapshot(root, clock()), headers={"Cache-Control": "no-store"})

    @portal.post("/portal/admin/demo-control")
    def demo_control(request: Request, command: DemoControl):
        identity(request, write=True, admin=True)
        usage.pause(command.paused)
        return {"paused": command.paused}

    portal.mount("/", public_app)
    return portal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(os.getenv("PORTAL_DATA_DIR") or ROOT / "data/portal"))
    parser.add_argument("--origin", default=LOCAL_ORIGIN)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--auth-file", type=Path)
    parser.add_argument("--provision", choices=("admin", "reviewer"))
    parser.add_argument("--email")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig", interpolate=False)
    receipt = ROOT / "data/bridge-smoke-invoice-001.json"
    if args.host != "127.0.0.1" and not args.origin.startswith("https://"):
        parser.error("Public binding requires an HTTPS portal origin.")
    settings = RuntimeSettings.from_env()
    if args.auth_file is not None:
        settings = settings.with_portal_auth(args.auth_file)
    portal = create_portal(args.root, origin=args.origin, settings=settings,
                           pilot_receipt=receipt if receipt.is_file() else None)
    if args.provision:
        if not args.email:
            parser.error("--email is required when provisioning")
        password = getpass.getpass("New portal password: ")
        portal.state.accounts.provision(args.email, password, args.provision)
        print("Local account provisioned.")
    else:
        uvicorn.run(portal, host=args.host, port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
