import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.execution_events import source_execution
from app.job_repository import InvoiceJobRepository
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
