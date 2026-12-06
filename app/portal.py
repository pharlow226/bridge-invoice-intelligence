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
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.job_repository import InvoiceJobRepository
from app.main import PUBLIC, app as public_app
from app.portal_accounts import PortalAccounts
from app.processing_engine import ProcessingEngine
from app.runtime_settings import RuntimeSettings, flag
from app.usage_ledger import UsageLedger

ROOT = Path(__file__).resolve().parents[1]
LOCAL_ORIGIN = "http://127.0.0.1:8766"
COOKIE = "invoice_session"
MAX_FILE = 5_000_000
MAX_FILES = 3
MAX_PAGES = 5
PARSER_SLOTS = threading.BoundedSemaphore(1)
PDF_CHECK = """
import sys
from pypdfium2 import PdfDocument, raw
with PdfDocument(sys.stdin.buffer.read()) as pdf:
    if not 0 < len(pdf) <= int(sys.argv[1]):
        sys.exit(1)
    if raw.FPDF_GetSecurityHandlerRevision(pdf.raw) >= 0:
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
    if result.returncode:
        raise HTTPException(422, f"Choose a readable, unencrypted PDF with up to {max_pages} pages.")


class Credentials(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class DemoControl(BaseModel):
    paused: bool


def create_portal(root: Path, origin=LOCAL_ORIGIN, *, sample_path=None, clock=time.time, settings=None, pilot_receipt=None):
    settings = settings or RuntimeSettings()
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
        return {"files": settings.max_files, "size": settings.max_file_bytes, "pages": settings.max_pages,
                "daily": settings.daily_files, "concurrent": settings.max_concurrent,
                "retention_hours": settings.retention_hours,
                "batch_enabled": settings.batch_enabled,
                "live_inference": bool(settings.live_inference and not usage.summary()["paused"]
                                       and worker_status()["ready"])}

    @portal.get("/portal/config")
    def runtime_configuration(request: Request):
        session = identity(request)
        return {"limits": configuration(session),
                "usage": usage.summary(session["email"]) if session["role"] == "reviewer" else None}

    @portal.get("/portal/state")
    def state(request: Request, offset: int = 0, q: str = "", status: str = ""):
        session = identity(request)
        records = jobs(session).portal_documents()
        counts = {key: 0 for key in ("queued", "claimed", "submitting", "uncertain", "extracted", "routed")}
        seen = set()
        known_costs = []
        for record in records:
            outcome = json.loads(record.pop("outcome_json") or "{}")
            record["destination"] = outcome.get("decision", {}).get("folder")
            record["invoice_number"] = (outcome.get("receipt", {}).get("extraction") or {}).get("invoice_number")
            if record["job_id"] in seen:
                continue
            counts[record["state"]] += 1
            seen.add(record["job_id"])
            if record["cost_ngn"] is not None:
                known_costs.append(Decimal(record["cost_ngn"]))
        visible = [row for row in records if (not status or row["state"] == status)
                   and q.casefold() in f'{row["filename"]} {row["invoice_number"] or ""}'.casefold()]
        return {"role": session["role"], "csrf": session["csrf"], "counts": counts,
                "reported_total_ngn": str(sum(known_costs)) if known_costs else None,
                "duplicate_sightings": len(records) - len(seen),
                "total": len(visible), "records": visible[max(0, offset):max(0, offset) + 25],
                "limits": configuration(session),
                "usage": usage.summary(session["email"]) if session["role"] == "reviewer" else None}

    @portal.get("/portal/documents/{doc_id}")
    def detail(request: Request, doc_id: str):
        repository = jobs(identity(request))
        document = next((d for d in repository.portal_documents() if d["document_id"] == doc_id), None)
        if document is None:
            raise HTTPException(404, "Invoice not found.")
        document["outcome"] = json.loads(document.pop("outcome_json") or "null")
        outcome = document["outcome"]
        if outcome and outcome.pop("provider_error", None):
            outcome["message"] = ("Processing could not finish. Check back later or contact the administrator. "
                                  "The original submission will not be retried automatically.")
        return document

    @portal.get("/portal/documents/{doc_id}/pdf")
    def pdf(request: Request, doc_id: str):
        content = jobs(identity(request)).portal_pdf(doc_id)
        if content is None:
            raise HTTPException(404, "Invoice not found.")
        return Response(content, media_type="application/pdf", headers={
            "Content-Disposition": 'attachment; filename="invoice.pdf"',
            "Content-Security-Policy": "sandbox; default-src 'none'",
        })

    def enqueue(session, documents, mode="direct"):
        engine = ProcessingEngine(jobs(session), lambda: int(clock()))
        return [{"job_id": job, "new_job": created}
                for name, content in documents
                for job, created in [engine.receive("portal", uuid4().hex, "1", content, filename=name, mode=mode)]]

    @portal.post("/portal/upload")
    async def upload(request: Request):
        session = identity(request, write=True)
        try:
            form_data = await request.form(max_files=settings.max_files, max_fields=2)
        except StarletteHTTPException as error:
            raise HTTPException(400, {"code": "UPLOAD_LIMIT", "message":
                                f"Choose up to {settings.max_files} PDFs per upload and try again."}) from error
        try:
            files = form_data.getlist("files")
            mode = form_data.get("mode", "direct")
            if mode not in ("direct", "batch") or (mode == "batch" and not settings.batch_enabled):
                raise HTTPException(400, {"code": "MODE_UNAVAILABLE", "message": "Choose direct processing."})
            if form_data.get("authorized") != "yes" or not 1 <= len(files) <= settings.max_files:
                raise HTTPException(400, f"Confirm authorization and choose up to {settings.max_files} PDFs.")
            documents = []
            for file in files:
                if not isinstance(file, UploadFile):
                    raise HTTPException(422, "Choose PDF files.")
                content = await file.read(settings.max_file_bytes + 1)
                if len(content) > settings.max_file_bytes:
                    raise HTTPException(413, "PDF exceeds the configured size limit.")
                await asyncio.to_thread(validate_pdf, content, settings.max_pages)
                filename = (file.filename or "invoice.pdf").replace("\\", "/").split("/")[-1]
                name = "".join(c for c in filename if c.isprintable())[:180] or "invoice.pdf"
                documents.append((name, content))
        finally:
            await form_data.close()
        return {"queued": await asyncio.to_thread(enqueue, session, documents, mode)}

    @portal.post("/portal/sample")
    def sample(request: Request):
        session = identity(request, write=True)
        path = sample_path or ROOT / "evaluation/demo/clear-invoice.pdf"
        document = path.read_bytes()
        if len(document) > settings.max_file_bytes:
            raise HTTPException(413, "Sample exceeds the configured size limit.")
        validate_pdf(document, settings.max_pages)
        return {"queued": enqueue(session, [("synthetic-rivermark.pdf", document)])}

    @portal.get("/portal/report")
    def report(request: Request):
        records = jobs(identity(request)).portal_documents()
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(("Filename", "Job", "State", "Reported cost NGN", "Received"))
        for row in records:
            name = row["filename"]
            if name.lstrip().startswith(("=", "+", "-", "@")):
                name = "'" + name
            writer.writerow((name, row["job_id"], row["state"], row["cost_ngn"], row["created_at"]))
        return Response(buffer.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="invoice-report.csv"'})

    @portal.get("/portal/settings")
    def operations_settings(request: Request):
        identity(request, admin=True)
        return worker_status()

    @portal.get("/portal/admin/usage")
    def admin_usage(request: Request, period: str = "all", model: str = "", source: str = "",
                    workspace: str = "", mode: str = "", role: str = ""):
        identity(request, admin=True)
        try:
            expenditure = usage.expenditure(period=period, model=model, source=source,
                                            workspace=workspace, mode=mode, role=role)
        except ValueError:
            raise HTTPException(422, "Invalid expenditure period.") from None
        return {"control": {"paused": usage.summary()["paused"]}, "currency": "NGN", **expenditure}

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
    parser.add_argument("--provision", choices=("admin", "reviewer"))
    parser.add_argument("--email")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig", interpolate=False)
    receipt = ROOT / "data/bridge-smoke-invoice-001.json"
    if args.host != "127.0.0.1" and not args.origin.startswith("https://"):
        parser.error("Public binding requires an HTTPS portal origin.")
    portal = create_portal(args.root, origin=args.origin, settings=RuntimeSettings.from_env(),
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
