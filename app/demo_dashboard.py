"""Separate loopback-only demonstration dashboard. Run with python -m app.demo_dashboard."""

import json
import secrets
import time
from decimal import Decimal
from pathlib import Path
from threading import Lock

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.bridge_client import BridgeClient
from app.bridge_smoke import PROMPT, ROOT
from app.demo_worker import DemoRun, FAILED, REVIEW, STATE
from app.drive_client import DriveClient
from app.invoice_contract import CATEGORIES
from app.job_repository import InvoiceJobRepository
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import UsageLedger

HOST = "127.0.0.1"
PORT = 8765
ORIGIN = f"http://{HOST}:{PORT}"


def snapshot(jobs):
    data = jobs.demo_snapshot()
    counts = dict(Incoming=0, Processing=0, Processed=0, **{"Human Review": 0}, Failed=0)
    history = []
    costs = []
    intents = sum(event["event"] == "submission_intent" for event in data["events"])
    imported = 0
    completed = 0
    for row in data["jobs"]:
        outcome = json.loads(row["outcome_json"] or row["evidence_json"] or "{}")
        folder = outcome.get("decision", {}).get("folder")
        state = row["state"]
        status = "Incoming" if state == "queued" else "Processing"
        if state == "routed":
            status = {REVIEW: "Human Review", FAILED: "Failed"}.get(folder, "Processed")
        counts[status] += 1
        imported += bool(row["evidence_json"])
        completed += bool(row["outcome_json"] and "receipt" in outcome)
        if row["cost_ngn"] is not None:
            costs.append(Decimal(row["cost_ngn"]))
        history.append({"job": row["id"], "name": row["name"], "sha256": row["sha256"],
                        "state": state, "status": status, **outcome})
    events = [{key: e[key] for key in ("job_id", "event", "created_at")} for e in data["events"]]
    return {"counts": counts, "history": history, "events": events, "submission_intents": intents,
            "historical_receipts": imported, "completed_responses": completed,
            "reported_total_ngn": str(sum(costs)) if costs else None}


def create_dashboard(worker_factory=None, bridge_factory=None, repository=None, *, usage=None, admin_account=None):
    dashboard = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    dashboard.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST])
    nonce = secrets.token_urlsafe(32)
    gate = Lock()
    plan = None
    active = False

    def guard(request):
        if (request.headers.get("origin") not in (None, ORIGIN)
                or request.headers.get("x-demo-token") != nonce):
            raise HTTPException(403, "Open the local dashboard to continue.")

    def make_worker():
        return worker_factory() if worker_factory else DemoRun(
            DriveClient.from_environment(), usage=usage, admin_account=admin_account,
        )

    @dashboard.get("/", response_class=HTMLResponse)
    def index():
        html = Path(__file__).with_name("demo_dashboard.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("__LOCAL_TOKEN__", nonce), headers={
            "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
        })

    @dashboard.get("/status")
    def status(request: Request):
        guard(request)
        jobs = repository or InvoiceJobRepository(STATE.with_suffix(".sqlite"))
        return {"active": active, **snapshot(jobs)}

    @dashboard.post("/preview")
    def preview(request: Request):
        nonlocal plan
        guard(request)
        with gate:
            if active:
                raise HTTPException(409, "A run is active.")
            try:
                approved = make_worker().preview()
            except Exception as error:
                raise HTTPException(409, f"Drive preview stopped ({type(error).__name__}).") from None
            ticket = secrets.token_urlsafe(24)
            plan = (ticket, time.monotonic() + 120, approved)
            return {"ticket": ticket, "maximum_new_requests": len(approved)}

    @dashboard.post("/run")
    def run(request: Request, ticket: str, approve_live: bool = False):
        nonlocal plan, active
        guard(request)
        with gate:
            if active or plan is None or plan[0] != ticket or time.monotonic() >= plan[1]:
                raise HTTPException(409, "Preview again to get a new approval.")
            approved = plan[2]
            if approved and not approve_live:
                raise HTTPException(403, "Explicit approval is required for live inference.")
            plan = None
            active = True
        try:
            with httpx.Client(transport=httpx.HTTPTransport(retries=0), trust_env=False) as http:
                bridge = None
                if approved:
                    bridge = (bridge_factory(http) if bridge_factory else
                              BridgeClient.from_environment(http, PROMPT + json.dumps(CATEGORIES)))
                make_worker().run(approved, bridge)
        except Exception as error:
            raise HTTPException(409, f"Run stopped ({type(error).__name__}). Check job status before restarting.") from None
        finally:
            with gate:
                active = False
        return {"complete": True}

    return dashboard


def main():
    load_dotenv(ROOT / ".env", override=False, interpolate=False, encoding="utf-8-sig")
    portal_data = STATE.parent / "portal"
    portal_data.mkdir(parents=True, exist_ok=True)
    settings = RuntimeSettings.from_env()
    usage = UsageLedger(portal_data / "usage.sqlite", settings, time.time)
    uvicorn.run(create_dashboard(usage=usage, admin_account=settings.admin_email),
                host=HOST, port=PORT, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
