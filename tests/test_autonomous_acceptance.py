"""Acceptance checks for browser-independent worker and scheduler execution."""

import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient

from app import background_worker
from app.background_worker import PortalQueue, Scheduler, tasks_for
from app.bridge_client import BridgeClient, BridgeError, BridgeResult
from app.drive_client import FOLDER_NAMES
from app.drive_state import DriveState
from app.job_repository import InvoiceJobRepository
from app.portal import LOCAL_ORIGIN, create_portal
from app.runtime_settings import RuntimeSettings

PASSWORD = "local-test-only-password"
PDF = b"%PDF-1.4\nsynthetic administrator fixture\n%%EOF"
INBOX, PROCESSING, PROCESSED, REVIEW, FAILED, *_ = FOLDER_NAMES


class DriveDouble:
    root_id = "admin-root"

    def __init__(self):
        self.files = {}
        self.scans = 0

    def discover_invoices(self, folder):
        self.scans += 1
        return [self.metadata(key) for key, parent in self.files.items() if parent == folder]

    def metadata(self, file_id):
        return {"id": file_id, "name": file_id + ".pdf", "mimeType": "application/pdf",
                "modifiedTime": "v1", "parents": [self.files[file_id]]}

    def verify_workflow_folder(self, folder, name):
        assert folder == name

    def download(self, file_id):
        return PDF

    def move(self, file_id, source, target):
        assert self.files[file_id] in {source, target}
        self.files[file_id] = target


class BridgeDouble:
    model = "mock"

    def __init__(self, error=None):
        self.calls, self.error = 0, error

    def complete(self, document, mime_type):
        assert mime_type == "application/pdf"
        self.calls += 1
        if self.error:
            raise self.error
        return BridgeResult({}, 5, self.model, f"mock-request-{self.calls}", {}, "0.10")


def login(client, email):
    result = client.post("/portal/login", headers={"origin": LOCAL_ORIGIN},
                         json={"email": email, "password": PASSWORD})
    assert result.status_code == 204
    return {"origin": LOCAL_ORIGIN, "x-csrf-token": client.get("/portal/state").json()["csrf"]}


def test_worker_reads_mounted_key_and_fails_closed_if_it_is_missing(tmp_path, monkeypatch):
    import pytest

    key_file = tmp_path / "worker-key"
    key_file.write_text("mounted-mock-key\n")
    monkeypatch.setenv("WEKOYA_API_KEY_FILE", str(key_file))
    monkeypatch.setenv("WEKOYA_API_KEY", "obsolete-env-key")
    monkeypatch.setenv("WEKOYA_MODEL", "mock")

    def provider(request):
        assert request.headers["Authorization"] == "Bearer mounted-mock-key"
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]})

    with httpx.Client(transport=httpx.MockTransport(provider)) as http:
        BridgeClient.from_environment(http, "extract").complete(PDF, "application/pdf")
        key_file.unlink()
        with pytest.raises(ValueError, match="credential file is unavailable"):
            BridgeClient.from_environment(http, "extract")


def drive_setup(tmp_path, monkeypatch):
    drive = DriveDouble()
    state = tmp_path / "drive.json"
    journal = DriveState(state, drive.root_id)
    with journal.locked() as value:
        value["folders"] = {name: name for name in FOLDER_NAMES}
        journal.save()
    monkeypatch.setenv("DRIVE_STATE_FILE", str(state))
    monkeypatch.setenv("DRIVE_DISCOVERY_ENABLED", "true")
    monkeypatch.setenv("WORKER_DRIVE_INFERENCE_ENABLED", "true")
    monkeypatch.setenv("DRIVE_APPROVED_PDF_SHA256", hashlib.sha256(PDF).hexdigest())
    monkeypatch.setenv("ADMIN_SHARED_DRIVE_QUEUE", "true")
    monkeypatch.setattr(background_worker.DriveClient, "from_environment", lambda: drive)
    return drive, state


def test_manual_process_now_routes_shared_admin_and_scoped_reviewer_jobs(tmp_path, monkeypatch):
    from app.operator_requests import OperatorRequests
    from app.portal_accounts import PortalAccounts

    drive, state = drive_setup(tmp_path, monkeypatch)
    monkeypatch.setenv("WORKER_DIRECT_ENABLED", "true")
    monkeypatch.setenv("MANUAL_TRIGGER_ENABLED", "true")
    settings = RuntimeSettings(admin_password=PASSWORD, demo_password=PASSWORD, live_inference=True)
    app = create_portal(tmp_path, settings=settings)
    accounts = PortalAccounts(tmp_path / "accounts.sqlite")
    accounts.provision("other@example.test", PASSWORD, "reviewer")
    by_email = {a["email"]: dict(a) for a in accounts.workspaces()}
    admin, reviewer, other = (by_email[e] for e in (settings.admin_email, settings.demo_email, "other@example.test"))
    for account in (reviewer, other):
        path = tmp_path / account["workspace"] / "jobs.sqlite"
        path.parent.mkdir(exist_ok=True)
        InvoiceJobRepository(path).register_document(
            "portal", "upload", "1", PDF, filename="synthetic.pdf")
    drive.files["incoming"] = INBOX
    calls = []

    def provider(request):
        calls.append(request)
        return httpx.Response(200, json={"id": f"mock-{len(calls)}", "choices": [
            {"finish_reason": "stop", "message": {"content": "{}"}}
        ]})

    http = httpx.Client(transport=httpx.MockTransport(provider))
    bridge = BridgeClient(client=http, api_key="mock", base_url="https://bridge.example/v1",
                          model="mock", prompt="extract")
    tasks = tasks_for(tmp_path, settings, bridge)
    assert tasks["drive"][1]() == 1
    worker = Scheduler(tmp_path, tasks, scheduled=False, manual=True)
    ops = OperatorRequests(tmp_path / "operator.sqlite")
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        headers = login(client, settings.demo_email)
        # Seed an online heartbeat without running the normal queue poll first.
        (tmp_path / "worker-status.json").write_text(json.dumps({
            "heartbeat": int(worker.clock()), "fresh_seconds": 300, "manual_enabled": True,
            "operations": {"portal": {"enabled": True}},
            "tasks": {name: {"attempted_at": worker.clock()} for name in ("portal", "drive_queue")},
        }))
        assert client.post("/portal/admin/operations/drive", headers=headers).status_code == 403
        response = client.post("/portal/process-now", headers=headers)
        assert response.status_code == 202
        reference = response.json()["execution"]
        assert client.post("/portal/process-now", headers=headers).json() == {
            "execution": reference, "created": False}
        # A manual reviewer request can proceed while both automatic drains are not due.
        worker.tick()
        assert len(calls) == 1
        assert client.get("/portal/traces/" + reference).json()["operation"]["state"] == "completed"
        assert InvoiceJobRepository(tmp_path / other["workspace"] / "jobs.sqlite").trace_summary(1)["state"] == "queued"
        assert drive.files["incoming"] == INBOX
        admin_headers = login(client, settings.admin_email)
        response = client.post("/portal/process-now", headers=admin_headers)
        assert response.status_code == 202
        request = response.json()["execution"]
        worker.tick()
        assert ops.get(request, admin["workspace"])["state"] == "completed"
        assert drive.files["incoming"] == FAILED
        assert len(calls) == 2
        login(client, settings.demo_email)
        assert client.get("/portal/traces/" + request).status_code == 404
    http.close()
    assert InvoiceJobRepository(state.with_suffix(".sqlite")).trace_summary(1)["state"] == "routed"


def test_scheduled_drive_without_browser_and_later_admin_result(tmp_path, monkeypatch):
    drive, state = drive_setup(tmp_path, monkeypatch)
    drive.files["incoming"] = INBOX
    bridge = BridgeDouble()
    settings = RuntimeSettings(admin_password=PASSWORD, demo_password=PASSWORD)
    now = [1000]
    scheduler = Scheduler(tmp_path, tasks_for(tmp_path, settings, bridge), lambda: now[0])
    assert scheduler.tick()["tasks"]["drive"]["status"] == "ok"
    assert bridge.calls == 1 and drive.files["incoming"] == FAILED
    now[0] += 300
    scheduler.tick()
    assert bridge.calls == 1
    repo = InvoiceJobRepository(state.with_suffix(".sqlite"))
    assert any(e["metadata"].get("trigger") == "scheduled" for e in repo.events(job=1))
    app = create_portal(tmp_path, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as admin, TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        login(admin, settings.admin_email)
        login(reviewer, settings.demo_email)
        rows = admin.get("/portal/state").json()["records"]
        assert rows[0]["destination"] == FAILED
        assert admin.get("/portal/documents/drive-job:1").json()["download_available"] is True
        assert admin.get("/portal/documents/drive-job:1/pdf").content == PDF
        assert reviewer.get("/portal/documents/drive-job:1").status_code == 404
        assert reviewer.get("/portal/state").json()["records"] == []


def test_administrator_originals_and_csv_share_canonical_jobs(tmp_path, monkeypatch):
    import csv
    import io

    _, state = drive_setup(tmp_path, monkeypatch)
    repo = InvoiceJobRepository(state.with_suffix(".sqlite"))
    jobs = {}
    for source in ("drive", "gmail", "portal"):
        content = PDF.replace(b"%%EOF", source.encode() + b"\n%%EOF")
        name = source + "-synthetic"
        job, _ = repo.register_document(source, name, "1", content, filename=name + ".pdf")
        repo.discover("original-" + source, "v1", content)
        repo.save_administrator_drive_original(job, content)
        jobs[source] = (job, name if source == "portal" else f"drive-job:{job}", content)
    portal_job, _, portal_pdf = jobs["portal"]
    assert repo.register_document("portal", "duplicate", "1", portal_pdf, filename="copy.pdf")[0] == portal_job
    settings = RuntimeSettings(admin_password=PASSWORD, demo_password=PASSWORD)
    app = create_portal(tmp_path, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as admin, TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        login(admin, settings.admin_email)
        login(reviewer, settings.demo_email)
        for source, (job, document, content) in jobs.items():
            path = f"/portal/documents/{document}"
            detail = admin.get(path)
            assert detail.status_code == 200 and detail.json()["job_id"] == job
            if source != "portal":
                assert detail.json()["source"] == source
            assert admin.get(path + "/pdf").content == content
            assert admin.get(f"/portal/traces/job:{job}").status_code == 200
            assert reviewer.get(path + "/pdf").status_code == 404
        rows = list(csv.DictReader(io.StringIO(admin.get("/portal/report").text)))
        assert len(rows) == 3 and {int(row["Job"]) for row in rows} == {job for job, _, _ in jobs.values()}
        assert not list(csv.DictReader(io.StringIO(reviewer.get("/portal/report").text)))


def test_scheduled_gmail_skipped_attachment_does_not_block_handoff(tmp_path, monkeypatch):
    drive, state = drive_setup(tmp_path, monkeypatch)
    monkeypatch.setenv("GMAIL_ENABLED", "true")
    monkeypatch.setenv("DRIVE_DISCOVERY_ENABLED", "false")
    bridge = BridgeDouble()
    intake = Mock(stats={"messages": 1, "inspected": 2, "uploaded": 1, "skipped": 1})

    def receive(engine, adapter, journal, scheduled_at=None):
        assert scheduled_at is not None
        engine.receive("gmail", "message:pdf", "1", PDF)
        adapter.files["gmail-original"] = INBOX
        with journal.locked() as saved:
            saved["gmail_attachments"] = {
                "message:image": {"complete": True, "outcome": "INLINE_ATTACHMENT"},
                "message:pdf": {"complete": True, "file_id": "gmail-original"},
            }
            journal.save()
        return 1

    intake.ingest.side_effect = receive
    monkeypatch.setattr(background_worker.GmailIntake, "from_environment", lambda _: intake)
    settings = RuntimeSettings()
    result = Scheduler(tmp_path, tasks_for(tmp_path, settings, bridge), lambda: 1000).tick()
    assert result["tasks"]["gmail"]["status"] == "ok"
    assert bridge.calls == 1 and drive.files["gmail-original"] == FAILED
    assert InvoiceJobRepository(state.with_suffix(".sqlite")).first_source(1) == "gmail"


def test_offline_upload_processes_after_browser_closes_and_scheduler_disabled(tmp_path):
    settings = RuntimeSettings(live_inference=True, demo_password=PASSWORD)
    app = create_portal(tmp_path, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        headers = login(client, settings.demo_email)
        assert client.get("/portal/state").json()["records"] == []
        first = client.post("/portal/sample", headers=headers).json()["queued"][0]
        repeated = client.post("/portal/sample", headers=headers).json()["queued"][0]
        assert repeated["job_id"] == first["job_id"] and not repeated["new_job"]
        state = client.get("/portal/state").json()
        assert state["counts"]["queued"] == 1 and not state["limits"]["worker_online"]
    bridge = BridgeDouble()
    queue = PortalQueue(tmp_path, settings)
    worker = Scheduler(tmp_path, {"portal": (5, lambda: queue.process(bridge))}, scheduled=False)
    assert worker.tick()["tasks"]["portal"]["status"] == "ok"
    assert bridge.calls == 1
    with TestClient(app, base_url=LOCAL_ORIGIN) as reopened:
        login(reopened, settings.demo_email)
        result = reopened.get("/portal/state").json()
        assert result["counts"]["routed"] == 1 and result["limits"]["worker_online"]
        events = reopened.get(f"/portal/traces/job:{first['job_id']}").json()["events"]
        assert any(e["stage"] == "completed" for e in events)


def test_insufficient_credit_is_visible_and_never_resubmitted(tmp_path):
    settings = RuntimeSettings(live_inference=True, demo_password=PASSWORD)
    app = create_portal(tmp_path, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        headers = login(client, settings.demo_email)
        job = client.post("/portal/sample", headers=headers).json()["queued"][0]["job_id"]
        bridge = BridgeDouble(BridgeError("insufficient_balance", status=402))
        now = [1000]
        queue = PortalQueue(tmp_path, settings)
        tasks = {"portal": (5, lambda: queue.process(bridge))}
        assert Scheduler(tmp_path, tasks, lambda: now[0]).tick()["tasks"]["portal"]["status"] == "unavailable"
        now[0] += 5
        Scheduler(tmp_path, tasks, lambda: now[0]).tick()
        assert bridge.calls == 1
        data = client.get(f"/portal/traces/job:{job}").json()
        assert data["summary"]["state"] == "uncertain"
        assert any(e["code"] == "INSUFFICIENT_CREDITS" for e in data["events"])

def test_reviewer_batch_waits_for_next_scheduled_submission(tmp_path, monkeypatch):
    import httpx

    from app.bridge_client import BridgeClient

    monkeypatch.setenv("WORKER_BATCH_PDF_VERIFIED", "true")
    settings = RuntimeSettings(demo_password=PASSWORD, live_inference=True, batch_enabled=True,
                               batch_submit_minutes=1, batch_poll_minutes=1)
    fixture = Path(__file__).resolve().parents[1] / "evaluation/demo/clear-invoice.pdf"
    calls = []

    def provider(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            item = json.loads(request.content)["requests"][0]
            assert item["custom_id"] == "1"
            return httpx.Response(200, json={"id": "batch_scheduled"})
        if request.url.path.endswith("/results"):
            item = {"custom_id": "1", "response": {"request_id": "batch-item", "status_code": 200,
                "body": {"model": "mock", "choices": [{"finish_reason": "stop",
                    "message": {"content": "{}"}}], "wekoya": {"cost": "0.10"}}}}
            return httpx.Response(200, text=json.dumps(item))
        return httpx.Response(200, json={"status": "completed"})

    now = [1000]
    app = create_portal(tmp_path, settings=settings, clock=lambda: now[0])
    with httpx.Client(transport=httpx.MockTransport(provider)) as http:
        bridge = BridgeClient(client=http, api_key="mock", base_url="https://example.test/v1",
                              model="mock", prompt="extract")
        scheduler = Scheduler(tmp_path, tasks_for(tmp_path, settings, bridge), lambda: now[0])
        scheduler.tick()
        with TestClient(app, base_url=LOCAL_ORIGIN) as client:
            headers = login(client, settings.demo_email)
            assert client.get("/portal/config").json()["limits"]["batch_enabled"]
            reply = client.post("/portal/upload", headers=headers, data={"authorized": "yes", "mode": "batch"},
                                files={"files": ("demo.pdf", fixture.read_bytes(), "application/pdf")})
            assert reply.status_code == 200
        now[0] += 59
        scheduler.tick()
        assert not calls
        now[0] += 1
        scheduler.tick()
        assert [path for method, path in calls if method == "POST"] == ["/v1/batches"]
    with TestClient(app, base_url=LOCAL_ORIGIN) as reopened:
        login(reopened, settings.demo_email)
        assert reopened.get("/portal/state").json()["counts"]["routed"] == 1
        data = reopened.get("/portal/traces/job:1").json()
        assert data["summary"]["mode"] == "batch"
        assert any(row["stage"] == "batch_active" for row in data["events"])

def test_manual_drive_scan_works_with_automatic_scheduling_disabled(tmp_path, monkeypatch):
    from app.operator_requests import OperatorRequests

    drive, path = drive_setup(tmp_path, monkeypatch)
    drive.files["incoming"] = INBOX
    bridge = BridgeDouble()
    settings = RuntimeSettings()
    now = [1000]
    worker = Scheduler(tmp_path, tasks_for(tmp_path, settings, bridge), lambda: now[0],
                       scheduled=False, manual=True)
    assert not worker.tick()["scheduler_enabled"]
    assert bridge.calls == 0
    request, _ = OperatorRequests(tmp_path / "operator.sqlite").enqueue(
        "drive", {"workspace": "test-admin", "email": "admin@example.test"}, 1000,
    )
    now[0] += 5
    worker.tick()
    assert drive.files["incoming"] == FAILED and bridge.calls == 1
    repo = InvoiceJobRepository(path.with_suffix(".sqlite"))
    assert any(row["metadata"].get("trigger_id") == request for row in repo.events(job=1))
    assert OperatorRequests(tmp_path / "operator.sqlite").get(request, "test-admin")["state"] == "completed"
    rows = worker.scan_history.scans("test-admin", "drive", background_worker.stamp(), 25, 0)["records"]
    assert rows[0]["id"] == request
    assert rows[0]["counts"] == {"discovered": 1, "eligible": 1, "registered": 1,
                                  "duplicates": 0, "skipped": 0, "queued_candidates": 1, "transferred": 0}


def test_one_drive_scan_queues_three_documents_and_restart_drains_all(tmp_path, monkeypatch):
    drive, path = drive_setup(tmp_path, monkeypatch)
    drive.files.update({f"invoice-{i}": INBOX for i in range(3)})
    documents = {name: PDF.replace(b"%%EOF", name.encode() + b"\n%%EOF") for name in drive.files}
    monkeypatch.setattr(drive, "download", documents.__getitem__)
    monkeypatch.setenv("DRIVE_APPROVED_PDF_SHA256",
                       ",".join(hashlib.sha256(pdf).hexdigest() for pdf in documents.values()))
    bridge = BridgeDouble()
    tasks = tasks_for(tmp_path, RuntimeSettings(), bridge)
    assert tasks["drive"][1]() == 3
    repo = InvoiceJobRepository(path.with_suffix(".sqlite"))
    assert [row["state"] for row in repo.demo_snapshot()["jobs"]] == ["queued"] * 3
    assert bridge.calls == 0
    restarted = Scheduler(tmp_path, tasks_for(tmp_path, RuntimeSettings(), bridge),
                          lambda: 1000, scheduled=False)
    assert restarted.tick()["tasks"]["drive_queue"]["count"] == 3
    assert drive.scans == 1 and bridge.calls == 3
    assert set(drive.files.values()) == {FAILED}


def test_administrator_shared_drive_native_batch_routes_original(tmp_path, monkeypatch):
    import httpx

    from app.bridge_client import BridgeClient

    drive, path = drive_setup(tmp_path, monkeypatch)
    drive.files["original"] = INBOX
    monkeypatch.setenv("ADMIN_DRIVE_PROCESSING_MODE", "batch")
    monkeypatch.setenv("WORKER_BATCH_PDF_VERIFIED", "true")
    calls = []

    def provider(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            assert drive.files["original"] == PROCESSING
            assert json.loads(request.content)["requests"][0]["custom_id"] == "1"
            return httpx.Response(200, json={"id": "admin_batch"})
        if request.url.path.endswith("/results"):
            return httpx.Response(200, text=json.dumps({
                "custom_id": "1", "response": {"request_id": "admin-item", "status_code": 200,
                "body": {"model": "mock", "choices": [{"message": {"content": "{}"}}]}}}))
        return httpx.Response(200, json={"status": "completed"})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        bridge = BridgeClient(client=client, api_key="mock", base_url="https://example.test/v1",
                              model="mock", prompt="extract")
        settings = RuntimeSettings(batch_enabled=True, admin_password=PASSWORD)
        create_portal(tmp_path, settings=settings)
        tasks = tasks_for(tmp_path, settings, bridge)
        assert tasks["drive"][1]() == 1
        assert tasks["drive_queue"][1]() == 0 and calls == []
        assert tasks["batch_submit"][1]() == 1
        restarted = tasks_for(tmp_path, settings, bridge)
        assert restarted["batch_poll"][1]() == 1
        assert restarted["batch_poll"][1]() == 0
    assert drive.files["original"] == FAILED
    repo = InvoiceJobRepository(path.with_suffix(".sqlite"))
    assert repo.demo_snapshot()["jobs"][0]["state"] == "routed"
    assert [url for method, url in calls if method == "POST"] == ["/v1/batches"]
