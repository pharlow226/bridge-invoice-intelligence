import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.execution_events import source_execution
from app.execution_events import triggered
from app.job_repository import InvoiceJobRepository
from app.operator_requests import OperatorRequests
from app.portal import LOCAL_ORIGIN, create_portal
from app.runtime_settings import RuntimeSettings

PDF = (Path(__file__).resolve().parents[1] / "evaluation/demo/clear-invoice.pdf").read_bytes()


def test_concurrent_traces_order_and_allowlist(tmp_path):
    path = tmp_path / "jobs.sqlite"
    repo = InvoiceJobRepository(path)
    drive = source_execution("drive", "private drive ID")
    repo.trace(drive, "drive_read", source="drive",
               metadata={"authorization": "do not store", "filename": "private.pdf", "pages": 1})
    job = repo.discover("private drive ID", "1", PDF)
    gmail = source_execution("gmail", "message:attachment")
    repo.trace(gmail, "gmail_attachment", source="gmail")
    assert repo.register_document("gmail", "message:attachment", "1", PDF) == (job, False)
    with ThreadPoolExecutor(8) as threads:
        list(threads.map(lambda _: repo.trace("attempt", "recovery", job=job, once=True), range(12)))
    events = InvoiceJobRepository(path).events(job=job)
    assert [row["id"] for row in events] == sorted({row["id"] for row in events})
    assert [row["stage"] for row in events].count("recovery") == 1
    assert events[0]["metadata"] == {"pages": 1}
    assert not any(secret in json.dumps(events) for secret in ("private.pdf", "do not store", "private drive ID"))
    assert any(row["source"] == "gmail" and row["code"] == "DUPLICATE_CONTENT" for row in events)


def test_portal_history_cursor_sse_and_workspace_isolation(tmp_path):
    password = "browser-test-password"
    app = create_portal(tmp_path, settings=RuntimeSettings(demo_password=password), trace_stream_ticks=1)
    app.state.accounts.provision("second@example.test", password, "reviewer")
    origin = {"origin": LOCAL_ORIGIN}

    with TestClient(app, base_url=LOCAL_ORIGIN) as client, TestClient(app, base_url=LOCAL_ORIGIN) as other:
        assert client.get("/portal/traces").status_code == 401
        for browser, email in ((client, "demo@faloyesamuel.com"), (other, "second@example.test")):
            assert browser.post("/portal/login", headers=origin,
                                json={"email": email, "password": password}).status_code == 204
        headers = {**origin, "x-csrf-token": client.get("/portal/state").json()["csrf"]}
        ref = client.post("/portal/sample", headers=headers).json()["queued"][0]["execution"]
        history = client.get(f"/portal/traces/{ref}").json()["events"]
        assert [event["stage"] for event in history] == [
            "portal_upload", "validation_started", "file_validated", "upload_trigger", "fingerprint", "stored", "queue",
        ]
        assert other.get(f"/portal/traces/{ref}").status_code == 404
        assert other.get(f"/portal/traces/{ref}/stream").status_code == 404
        url = f"/portal/traces/{ref}/stream"
        cursor = history[2]["id"]
        response = client.get(url, headers={"Last-Event-ID": str(cursor)})
        assert response.headers["content-type"].startswith("text/event-stream")
        delivered = [int(line[4:]) for line in response.text.splitlines() if line.startswith("id: ")]
        assert delivered == [event["id"] for event in history[3:]]
        duplicate = client.post("/portal/sample", headers=headers).json()["queued"][0]["execution"]
        data = client.get(f"/portal/traces/{duplicate}").json()["events"]
        assert data[-1]["code"] == "DUPLICATE_CONTENT"
        assert all(event["stage"] != "bridge_start" for event in data)
        rejected = client.post("/portal/upload", headers=headers, data={"authorized": "yes"},
                               files={"files": ("private.pdf", b"invalid")})
        assert rejected.status_code == 422
        intake = next(row for row in client.get("/portal/traces").json()["traces"] if row["job"] is None)
        rejected_events = client.get(f"/portal/traces/{intake['execution']}").json()["events"]
        assert rejected_events[-1]["code"] == "INVALID_PDF"
        assert "private.pdf" not in json.dumps(rejected_events)


def test_operation_trace_aggregates_multiple_invoice_executions(tmp_path):
    path = tmp_path / "jobs.sqlite"
    repo = InvoiceJobRepository(path)
    operation = "op:manual-drive-run"
    first_job = repo.discover("drive-file-one", "1", PDF)
    second_job = repo.discover("drive-file-two", "1", PDF + b"\n% second invoice")
    repo.trace(operation, "manual_trigger", status="queued", source="shared")
    with triggered("manual", operation, role="admin", requested_at=1000):
        repo.trace("drive-file-one", "drive_scan", job=first_job, source="drive")
        repo.trace("drive-file-two", "drive_scan", job=second_job, source="drive")
    repo.trace("job-attempt-one", "finance", job=first_job, source="shared")
    repo.trace("job-attempt-two", "finance", job=second_job, source="shared")
    repo.trace(operation, "operation_finished", source="shared")

    events = repo.events(execution=operation)
    assert [row["stage"] for row in events] == [
        "manual_trigger", "drive_scan", "drive_scan", "finance", "finance", "operation_finished",
    ]
    assert {row["execution"] for row in events[1:3]} == {"drive-file-one", "drive-file-two"}
    assert all(row["metadata"].get("trigger_id") == operation for row in events[1:3])
    assert {row["job"] for row in events[3:5]} == {first_job, second_job}


def test_completed_scan_stays_live_until_correlated_jobs_are_terminal(tmp_path):
    password = "browser-test-password"
    settings = RuntimeSettings(admin_password=password, session_secret="s" * 40)
    app = create_portal(tmp_path, settings=settings, trace_stream_ticks=1)
    admin = next(row for row in app.state.accounts.workspaces() if row["role"] == "admin")
    workspace = admin["workspace"]
    repo_path = tmp_path / workspace / "jobs.sqlite"
    repo_path.parent.mkdir(parents=True, exist_ok=True)
    repo = InvoiceJobRepository(repo_path)
    requests = OperatorRequests(tmp_path / "operator.sqlite")
    operation, _ = requests.enqueue("drive", admin, 1000)
    first = repo.discover("drive-one", "1", PDF)
    second = repo.discover("drive-two", "1", PDF + b"\n% second")
    with triggered("manual", operation, role="admin", requested_at=1000):
        repo.trace("drive-one", "drive_scan", source="drive", job=first)
        repo.trace("drive-two", "drive_scan", source="drive", job=second)
    repo.trace("attempt-one", "finance", source="shared", job=first)
    repo.trace("attempt-two", "finance", source="shared", job=second)
    repo.trace("attempt-one", "bridge_start", source="shared", job=first)
    app.state.usage.record_admin_response(
        workspace=workspace, account=admin["email"], job=first, source="drive", mode="direct",
        receipt={"cost_ngn": "1.74", "request_id": "mock-request", "latency_ms": 10,
                 "usage": {"prompt_tokens": 817, "completion_tokens": 342, "total_tokens": 1159}},
        timestamp=1000,
    )
    requests.claim(1001)
    requests.finish(operation, 1002, state="completed", count=2)
    repo.trace(operation, "operation_finished", source="shared")

    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        origin = {"origin": LOCAL_ORIGIN}
        assert client.post("/portal/login", headers=origin,
                           json={"email": settings.admin_email, "password": password}).status_code == 204
        data = client.get(f"/portal/traces/{operation}").json()
        assert [event["stage"] for event in data["events"]].count("finance") == 2
        assert data["operation"]["pending_jobs"] == 2
        assert data["operation"]["terminal"] is False
        assert data["operation"]["inference_attempts"] == 1
        assert data["operation"]["priced_attempts"] == 1
        assert data["operation"]["reported_minor"] == 174
        assert data["operation"]["total_tokens"] == 1159
        stream = client.get(f"/portal/traces/{operation}/stream")
        assert "event: finished" not in stream.text
