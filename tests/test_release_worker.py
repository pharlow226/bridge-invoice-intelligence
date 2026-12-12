import base64
import hashlib
import json
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from app.background_worker import PortalQueue, Scheduler, read_status
from app.bridge_client import BridgeClient, BridgeError, BridgeResult
from app.drive_state import DriveState
from app.gmail_intake import GmailIntake
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches
from app.processing_engine import ProcessingEngine
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import AdmissionDenied, UsageLedger

PDF = (Path(__file__).resolve().parents[1] / "evaluation/demo/clear-invoice.pdf").read_bytes()


def test_admin_reservation_is_atomic_across_modes_and_releases_only_confirmed_holds(tmp_path):
    now = datetime(2026, 12, 9, tzinfo=timezone.utc).timestamp()
    usage = UsageLedger(tmp_path / "usage.sqlite", RuntimeSettings(
        admin_daily_kobo=1000, admin_monthly_kobo=1500, admin_reserve_kobo=600), lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    jobs.register_document("portal", "one", "1", PDF)
    jobs.register_document("portal", "two", "1", PDF + b" ")

    def reserve(item):
        job, mode = item
        try:
            usage.reserve(attempt=f"admin:scope:{job}", workspace="scope", account="a", job=job,
                          model="model", source="portal", mode=mode)
            return "admitted"
        except AdmissionDenied as error:
            return error.code

    targets = [(1, "direct"), (2, "batch")]
    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(reserve, targets))
    assert sorted(results) == ["CONCURRENCY_LIMIT", "admitted"]
    winner = targets[results.index("admitted")]
    loser = targets[results.index("CONCURRENCY_LIMIT")]
    usage.recover_admin("scope", jobs)
    assert reserve(winner) == "admitted"
    fence = jobs.claim(winner[0], "owner", now, 1)
    assert jobs.start_submission(winner[0], "owner", fence, now)
    jobs.recover_expired(now + 2)
    usage.recover_admin("scope", jobs)
    assert reserve(winner) == "DUPLICATE_ATTEMPT"
    assert reserve(loser) == "CONCURRENCY_LIMIT"
    attempt = f"admin:scope:{winner[0]}"
    receipt = {"request_id": "receipt", "model": "model", "cost_ngn": None}
    usage.record_response(attempt, receipt)
    assert reserve(loser) == "BUDGET_LIMIT"
    usage.record_response(attempt, dict(receipt, cost_ngn="1.45"))
    usage.record_response(attempt, receipt)
    assert reserve(loser) == "admitted"
    assert usage.expenditure()["totals"]["reported_minor"] == 145


def test_admin_monthly_budget_and_daily_item_limit(tmp_path):
    now = [datetime(2026, 12, 9, tzinfo=timezone.utc).timestamp()]
    usage = UsageLedger(tmp_path / "usage.sqlite", RuntimeSettings(
        admin_daily_kobo=1000, admin_monthly_kobo=1000, admin_reserve_kobo=600,
        admin_daily_submissions=1), lambda: now[0])

    def reserve(job):
        usage.reserve(attempt=f"admin:scope:{job}", workspace="scope", account="a", job=job,
                      model="model", source="drive", mode="batch")

    reserve(1)
    usage.record_response("admin:scope:1", {"request_id": "one", "cost_ngn": "6.00"}, batch_id="batch")
    with pytest.raises(AdmissionDenied) as daily:
        reserve(2)
    assert daily.value.code == "DAILY_LIMIT"
    now[0] += 86400
    with pytest.raises(AdmissionDenied) as monthly:
        reserve(2)
    assert monthly.value.code == "BUDGET_LIMIT"
    now[0] = datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()
    reserve(2)


def test_gmail_provenance_resume_and_dedup(tmp_path):
    api = Mock()
    messages = api.users().messages()
    messages.list.return_value.execute.return_value = {"messages": [{"id": "message"}]}
    messages.get.return_value.execute.return_value = {"payload": {"parts": [
        {"filename": "supplier.pdf", "body": {"size": len(PDF), "attachmentId": "attachment"}}
    ]}}
    messages.attachments().get.return_value.execute.return_value = {
        "data": base64.urlsafe_b64encode(PDF).decode().rstrip("=")}
    drive = Mock()
    drive._reserve_id.return_value = "reserved"
    journal = DriveState(tmp_path / "drive.json", "root")
    with journal.locked() as state:
        state["folders"] = {"01_Incoming_Invoices": "inbox"}
        journal.save()
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    engine = ProcessingEngine(jobs, lambda: 100)
    drive.upload_smoke_pdf.side_effect = [TimeoutError, {"id": "reserved", "parents": ["inbox"], "modifiedTime": "rev"}]
    intake = GmailIntake(api, query="from:demo@example.test", labels=["INBOX"])
    try:
        intake.ingest(engine, drive, journal)
    except TimeoutError:
        pass
    assert intake.ingest(engine, drive, journal) == 1
    assert intake.ingest(engine, drive, journal) == 0
    assert drive._reserve_id.call_count == 1
    job, created = engine.receive("drive", "reserved", "rev", PDF)
    assert job == 1 and not created
    trace = jobs.events(job=job)
    assert {"gmail_query", "gmail_attachment", "validation_started", "file_validated", "fingerprint",
            "relevance", "drive_intent", "drive_link", "gmail_handoff"}.issubset(
                {event["stage"] for event in trace if event["source"] == "gmail"}
            )
    assert jobs.first_source(job) == "gmail"
    assert "from:demo@example.test" in messages.list.call_args.kwargs["q"]


def test_native_batch_restarts_and_handles_partial_results(tmp_path):
    clock = lambda: 100
    settings = RuntimeSettings(live_inference=True, batch_enabled=True, max_concurrent=2, global_max_concurrent=2)
    usage = UsageLedger(tmp_path / "usage.sqlite", settings, clock)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    first, _ = jobs.register_document("portal", "a", "1", PDF)
    second, _ = jobs.register_document("portal", "b", "1", PDF + b" ")
    post_count = 0
    def provider(request):
        nonlocal post_count
        if request.method == "POST":
            post_count += 1
            payload = json.loads(request.content)
            assert len(payload["requests"]) == 2
            assert payload["requests"][0]["body"]["messages"][1]["content"][1]["type"] == "file"
            return httpx.Response(200, json={"id": "batch_demo"})
        if request.url.path.endswith("/results"):
            item = {"custom_id": str(first), "response": {"status_code": 200, "request_id": "bridge-result",
                "body": {"model": "gemini-3.5-flash-lite", "choices": [{"finish_reason": "stop",
                    "message": {"content": "{}"}}], "usage": {"total_tokens": 10}, "wekoya": {"cost": "1.00"}}}}
            return httpx.Response(200, text=json.dumps(item))
        return httpx.Response(200, json={"status": "completed"})
    account = {"workspace": "a", "email": "demo", "role": "reviewer", "trusted_demo_context": True}
    with httpx.Client(transport=httpx.MockTransport(provider)) as http:
        bridge = BridgeClient(client=http, api_key="mock", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt="extract")
        batch = NativeBatches(tmp_path / "batch.sqlite", bridge, usage, clock)
        assert batch.submit(account, jobs, []) is None
        assert batch.submit(account, jobs, [(first, PDF), (second, PDF + b" ")]) == "batch_demo"
        with closing(batch.connect()) as batch_db:
            saved_intent = json.loads(batch_db.execute(
                "SELECT jobs_json FROM native_batches WHERE remote_id='batch_demo'").fetchone()[0])
        assert saved_intent[str(first)]["trusted_demo_context"] is True
        assert saved_intent[str(first)]["sha256"] == hashlib.sha256(PDF).hexdigest()
        restarted = NativeBatches(tmp_path / "batch.sqlite", bridge, usage, clock)
        assert restarted.poll({"a": jobs}) == 1
        assert restarted.poll({"a": jobs}) == 0
    assert post_count == 1
    assert [row["state"] for row in jobs.demo_snapshot()["jobs"]] == ["routed", "uncertain"]
    assert usage.expenditure(mode="batch")["totals"]["reported_minor"] == 100
    assert jobs.processing_outcome(first)["batch_id"] == "batch_demo"
    observed = jobs.events(job=first)
    assert [r["stage"] for r in observed if r["stage"].startswith("batch_")] == [
        "batch_eligible", "batch_prepare", "batch_submit", "batch_active", "batch_poll", "batch_reconcile",
    ]
    assert [r["stage"] for r in observed].count("completed") == 1
    assert any(r["metadata"].get("batch_id") == "batch_demo" for r in observed)
    assert any(r["stage"] == "batch_partial" for r in jobs.events(job=second))


def test_scheduler_restart_failure_isolation_and_retention(tmp_path):
    now = [1000]
    def broken():
        raise RuntimeError("private message")
    scheduler = Scheduler(tmp_path, {"gmail": (300, broken), "portal": (5, lambda: 2)}, lambda: now[0])
    assert scheduler.tick()["tasks"]["gmail"]["status"] == "unavailable"
    assert read_status(tmp_path, now[0])["ready"]
    now[0] += 60
    restarted = Scheduler(tmp_path, {"gmail": (300, lambda: 3), "portal": (5, lambda: 1)}, lambda: now[0])
    assert restarted.tick()["tasks"]["gmail"]["attempted_at"] == 1000
    assert read_status(tmp_path, now[0])["tasks"]["portal"]["count"] == 1
    queue = PortalQueue(tmp_path, RuntimeSettings(), lambda: 2_000_000_000)
    for role in ("admin", "reviewer"):
        queue.accounts.provision(role + "@example.test", "private-mock-account", role)
    for account in queue.accounts.workspaces():
        path = tmp_path / account["workspace"]
        path.mkdir()
        jobs = InvoiceJobRepository(path / "jobs.sqlite")
        jobs.register_document("portal","doc","1",PDF,filename="test.pdf")
    assert queue.retain() == 1
    for account, jobs in queue.jobs():
        assert (jobs.portal_pdf("doc") is not None) == (account["role"] == "admin")


def test_direct_and_batch_use_same_daily_quota(tmp_path):
    now = [0]
    from app.usage_ledger import AdmissionDenied
    ledger = UsageLedger(tmp_path / "usage.sqlite", RuntimeSettings(
        daily_files=1, live_inference=True, batch_enabled=True), lambda: now[0])
    def reserve(job, mode):
        ledger.reserve(attempt=f"id-{job}", workspace="demo", account="account",
                       job=job, source="portal", model="demo", mode=mode)
    reserve(1, "direct")
    ledger.record_response("id-1", {"request_id": "id", "cost_ngn": "1.50"})
    try:
        reserve(2, "batch")
    except AdmissionDenied as denied:
        assert denied.code == "DAILY_LIMIT"
    else:
        raise AssertionError("Quota admitted another document")
    now[0] = 23 * 3600
    reserve(2, "batch")
    assert ledger.summary("account")["remaining_documents"] == 0

def test_native_batch_transport_timeout_is_not_resubmitted(tmp_path):
    clock = lambda: 100
    usage = UsageLedger(tmp_path / "ledger.sqlite", RuntimeSettings(live_inference=True, batch_enabled=True), clock)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    job, _ = jobs.register_document("portal", "id", "1", PDF)
    requests = []
    def timeout(request):
        requests.append(request.method)
        raise httpx.ReadTimeout("mock uncertain result", request=request)
    account = {"workspace": "isolated", "email": "reviewer", "role": "reviewer"}
    with httpx.Client(transport=httpx.MockTransport(timeout)) as http:
        bridge = BridgeClient(client=http, api_key="mock", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt="extract")
        batches = NativeBatches(tmp_path / "batches.sqlite", bridge, usage, clock)
        assert batches.submit(account, jobs, [(job, PDF)]) is None
        reopened = NativeBatches(tmp_path / "batches.sqlite", bridge, usage, clock)
        assert reopened.poll({"isolated": jobs}) == 0
        assert reopened.submit(account, jobs, [(job, PDF)]) is None
    assert requests == ["POST"]
    assert jobs.demo_snapshot()["jobs"][0]["state"] == "uncertain"
    assert usage.summary("reviewer")["active"] == 1
