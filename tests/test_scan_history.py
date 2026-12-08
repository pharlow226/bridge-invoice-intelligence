import sqlite3
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.background_worker import Scheduler
from app.execution_events import stamp
from app.operator_requests import OperatorRequests
from app.portal import LOCAL_ORIGIN, create_portal
from app.scan_history import RETENTION_MS, ScanHistory, attachment_decision, scan_counts


PASSWORD = "isolated-scan-fixture-password"


def test_scheduler_records_empty_failed_and_manual_scans_in_scope(tmp_path):
    app = create_portal(tmp_path)
    accounts = app.state.accounts
    for email, role in (("owner@example.test", "admin"), ("other@example.test", "admin"),
                        ("reviewer@example.test", "reviewer")):
        accounts.provision(email, PASSWORD, role)
    owner = next(row for row in accounts.workspaces() if row["email"] == "owner@example.test")

    def empty():
        scan_counts("drive", discovered=0, registered=0)
        return 0

    failed = Mock(side_effect=RuntimeError("private response text"))
    drive = Mock(side_effect=empty)
    scheduler = Scheduler(tmp_path, {"drive": (300, drive), "gmail": (300, failed)},
                          scan_admin_email=owner["email"], manual=True)
    operation, _ = scheduler.requests.enqueue("drive", owner, scheduler.clock())
    assert scheduler.tick()["tasks"]["gmail"]["status"] == "unavailable"
    assert drive.call_count == 2 and failed.call_count == 1

    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        scans = "/portal/ingestions/drive/scans?durable=true"
        assert client.get(scans).status_code == 401

        def login(email):
            assert client.post("/portal/login", headers={"origin": LOCAL_ORIGIN},
                               json={"email": email, "password": PASSWORD}).status_code == 204

        login(owner["email"])
        page = client.get(scans + "&limit=1").json()
        assert page["next_offset"] == 1 and page["recording_since_ms"] is not None
        manual = client.get(scans + "&trigger=manual").json()["records"][0]
        assert manual["id"] == operation and manual["counts"] == {"discovered": 0, "registered": 0}
        assert manual["status"] == "completed" and manual["duration_ms"] >= 0
        response = client.get("/portal/ingestions/gmail/scans?durable=true&status=failed")
        assert response.json()["records"][0]["reason"] == "SERVICE_UNAVAILABLE"
        assert "private response text" not in response.text
        login("other@example.test")
        assert client.get(scans).json()["records"] == []
        login("reviewer@example.test")
        assert client.get(scans).status_code == 403
        assert client.get("/portal/ingestions/gmail/skipped?durable=true").status_code == 403


def test_migration_repeat_restart_and_attachment_retention(tmp_path):
    path = tmp_path / "operator.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript("""CREATE TABLE operator_requests(
            id TEXT PRIMARY KEY, action TEXT NOT NULL, workspace TEXT NOT NULL, account TEXT NOT NULL,
            state TEXT NOT NULL, requested INTEGER NOT NULL, started INTEGER, finished INTEGER, count INTEGER
        ); INSERT INTO operator_requests VALUES
            ('op:legacy','gmail','admin','sample@example.test','completed',1,2,3,0);""")
    requests = OperatorRequests(path)
    history = ScanHistory(requests)
    assert requests.get("op:legacy", "admin")["state"] == "completed"
    with pytest.raises(KeyboardInterrupt), history.observe("op:interrupted", "admin", "gmail", "manual"):
        attachment_decision("INVALID_PDF", "skipped")
        raise KeyboardInterrupt()
    active = history.scans("admin", "gmail", stamp(), 25, 0)["records"][0]
    assert active["status"] == "running" and active["finished_ms"] is None
    Scheduler(tmp_path, {}).tick()
    with history.observe("op:interrupted", "other", "gmail", "manual"):
        attachment_decision("IRRELEVANT_PDF", "skipped")
    recovered = history.scans("admin", "gmail", stamp(), 25, 0)["records"][0]
    assert recovered["status"] == "interrupted" and recovered["finished_ms"] is None
    assert recovered["reason"] == "WORKER_INTERRUPTED" and recovered["counts"] is None
    rows = history.attachments("admin", stamp(), 25, 0, reason="INVALID_PDF")["records"]
    assert len(rows) == 1 and rows[0]["ordinal"] == 1
    assert history.attachments("other", stamp(), 25, 0)["records"] == []
    history.prune(stamp() + RETENTION_MS + 10000)
    with history.db() as db:
        assert db.execute("SELECT COUNT(*) FROM intake_attachment_observations").fetchone()[0] == 0
    assert requests.get("op:legacy", "admin")["state"] == "completed"


def test_concurrent_observations_keep_independent_counters(tmp_path):
    history = ScanHistory(OperatorRequests(tmp_path / "operator.sqlite"))

    def record(index):
        with history.observe(f"scheduled:{index}", "admin", "gmail", "scheduled"):
            scan_counts("gmail", discovered=index)
            attachment_decision("DUPLICATE_CONTENT", "duplicate")

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(record, range(12)))
    scans = history.scans("admin", "gmail", stamp(), 25, 0)["records"]
    assert sorted(row["counts"]["discovered"] for row in scans) == list(range(12))
    assert len(history.attachments("admin", stamp(), 25, 0)["records"]) == 12
