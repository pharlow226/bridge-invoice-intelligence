from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from fastapi.testclient import TestClient
from filelock import Timeout

from app.background_worker import PortalQueue, Scheduler, workspace_database
from app.bridge_client import BridgeResult
from app.execution_events import TRIGGER
from app.job_repository import InvoiceJobRepository
from app.operator_requests import OperatorRequests
from app.portal import LOCAL_ORIGIN, create_portal
from app.runtime_settings import RuntimeSettings

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "synthetic-test-admin-password"


def sign_in(client, email):
    assert client.post("/portal/login", headers={"origin": LOCAL_ORIGIN},
                       json={"email": email, "password": PASSWORD}).status_code == 204
    return {"origin": LOCAL_ORIGIN, "x-csrf-token": client.get("/portal/state").json()["csrf"]}


def test_manual_admin_actions_persist_and_scheduler_remains_due(tmp_path, monkeypatch):
    monkeypatch.setenv("MANUAL_TRIGGER_ENABLED", "true")
    now = [1000]
    contexts = []
    def drive():
        contexts.append(TRIGGER.get().copy())
        return 2
    settings = RuntimeSettings(admin_password=PASSWORD, demo_password=PASSWORD)
    app = create_portal(tmp_path, clock=lambda: now[0], settings=settings, trace_stream_ticks=1)
    scheduler = Scheduler(tmp_path, {"drive": (300, drive)}, lambda: now[0], manual=True)
    with TestClient(app, base_url=LOCAL_ORIGIN) as admin, TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        admin_headers = sign_in(admin, settings.admin_email)
        reviewer_headers = sign_in(reviewer, settings.demo_email)
        url = "/portal/admin/operations/drive"
        assert reviewer.post(url, headers=reviewer_headers).status_code == 403
        assert admin.post(url, headers=admin_headers).json()["detail"]["code"] == "WORKER_OFFLINE"
        first = scheduler.tick()
        assert first["operations"]["drive"]["next_at"] == 1300
        now[0] += 10
        response = admin.post(url, headers=admin_headers)
        assert response.status_code == 202
        execution = response.json()["execution"]
        repeated = admin.post(url, headers=admin_headers).json()
        assert repeated == {"execution": execution, "created": False}
        assert len(contexts) == 1
        after = scheduler.tick()
        assert after["operations"]["drive"]["next_at"] == 1300
        assert after["tasks"]["drive"]["attempted_at"] == 1000
        assert contexts[1]["trigger"] == "manual"
        assert contexts[1]["trigger_id"] == execution
        assert contexts[1]["initiator_role"] == "admin"
        data = admin.get(f"/portal/traces/{execution}").json()
        assert [row["stage"] for row in data["events"]] == [
            "manual_trigger", "operation_running", "operation_finished",
        ]
        assert reviewer.get(f"/portal/traces/{execution}").status_code == 404
        last = data["events"][0]["id"]
        stream = admin.get(f"/portal/traces/{execution}/stream", headers={"Last-Event-ID": str(last)})
        assert "event: finished" in stream.text and "operation_finished" in stream.text
        now[0] = 1300
        scheduler.tick()
        assert [context["trigger"] for context in contexts] == ["scheduled", "manual", "scheduled"]


def test_manual_request_and_scheduled_task_share_worker_lock(tmp_path):
    requests = OperatorRequests(tmp_path / "operator.sqlite")
    account = {"workspace": "space", "email": "administrator@example.test"}
    start = Event()
    release = Event()
    calls = []
    def scan():
        calls.append(TRIGGER.get()["trigger"])
        start.set()
        assert release.wait(5)
        return 1
    scheduler = Scheduler(tmp_path, {"gmail": (300, scan)}, lambda: 100, manual=True)
    requests.enqueue("gmail", account, 100)
    with ThreadPoolExecutor(2) as threads:
        future = threads.submit(scheduler.tick)
        assert start.wait(5)
        try:
            Scheduler(tmp_path, {"gmail": (1, scan)}, lambda: 100, manual=True).tick()
        except Timeout:
            pass
        else:
            raise AssertionError("Concurrent worker bypassed the shared lock")
        release.set()
        future.result()
    assert calls == ["manual", "scheduled"]


def test_interrupted_commands_are_not_replayed(tmp_path):
    account = {"workspace": "space", "email": "administrator@example.test"}
    requests = OperatorRequests(tmp_path / "operator.sqlite")
    execution, _ = requests.enqueue("batch_submit", account, 10)
    assert requests.claim(11)["id"] == execution
    called = []
    worker = Scheduler(tmp_path, {"batch_submit": (3600, lambda: called.append(1))},
                       lambda: 12, scheduled=False, manual=True)
    worker.tick()
    assert not called
    assert requests.get(execution, "space")["state"] == "interrupted"
    repo = InvoiceJobRepository(workspace_database(tmp_path, "space", "admin"))
    assert repo.events(execution=execution)[-1]["stage"] == "operation_interrupted"


def test_reviewer_upload_provenance_and_duplicate_does_not_spend_quota(tmp_path):
    settings = RuntimeSettings(demo_password=PASSWORD, live_inference=True)
    app = create_portal(tmp_path, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        headers = sign_in(client, settings.demo_email)
        first = client.post("/portal/sample", headers=headers).json()["queued"][0]
        second = client.post("/portal/sample", headers=headers).json()["queued"][0]
        assert first["job_id"] == second["job_id"] and not second["new_job"]
        class Bridge:
            model = "mock"
            calls = 0
            def complete(self, *_):
                self.calls += 1
                return BridgeResult({}, 10, self.model, "direct-id", {}, "0.01")
        bridge = Bridge()
        queue = PortalQueue(tmp_path, settings)
        assert queue.process(bridge) == 1
        assert queue.process(bridge) == 0
        assert bridge.calls == 1
        state = client.get("/portal/state").json()
        assert state["usage"]["documents_today"] == 1
        data = client.get(f"/portal/traces/job:{first['job_id']}").json()["events"]
        claim = next(row for row in data if row["stage"] == "claim")
        assert claim["metadata"]["trigger"] == "upload"
        assert claim["metadata"]["initiator_role"] == "reviewer"
        assert claim["metadata"]["queue_wait_ms"] >= 0
        duplicate = client.get(f"/portal/traces/{second['execution']}").json()["events"]
        assert duplicate[-1]["code"] == "DUPLICATE_CONTENT"

def test_scheduler_interval_change_uses_persisted_last_run(tmp_path):
    now = [1000]
    called = []
    Scheduler(tmp_path, {"drive": (300, lambda: called.append(now[0]))}, lambda: now[0]).tick()
    now[0] = 1100
    replacement = Scheduler(tmp_path, {"drive": (180, lambda: called.append(now[0]))}, lambda: now[0])
    assert replacement.tick()["operations"]["drive"]["next_at"] == 1180
    assert called == [1000]
    now[0] = 1180
    replacement.tick()
    assert called == [1000, 1180]
