from concurrent.futures import ThreadPoolExecutor
import csv
import io
import json
import sqlite3
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.execution_events import triggered
from app.job_repository import InvoiceJobRepository
from app.operator_requests import OperatorRequests
from app.portal import LOCAL_ORIGIN, create_portal
from app.portal_analytics import WorkspaceAnalytics
from app.runtime_settings import RuntimeSettings


def session(app, client, name, role="reviewer"):
    email = f"{name}@example.test"
    app.state.accounts.provision(email, "isolated-test-password", role)
    result = client.post("/portal/login", headers={"origin": LOCAL_ORIGIN},
                         json={"email": email, "password": "isolated-test-password"})
    assert result.status_code == 204
    with app.state.accounts.connect() as db:
        workspace = db.execute("SELECT workspace FROM accounts WHERE email=?", (email,)).fetchone()[0]
    return {"workspace": workspace, "email": email, "role": role}


def route(repo, job, folder, total=None, currency=None):
    fence = repo.claim(job, "fixture", 100, 60)
    assert repo.start_submission(job, "fixture", fence, 101)
    extraction = {"supplier_name": "Synthetic supplier", "invoice_number": f"INV-{job}",
                  "invoice_date": "2026-12-08", "due_date": "2026-12-10", "total": total, "currency": currency}
    assert repo.record_extraction(job, "fixture", fence, 102, extraction, outcome={
        "receipt": {"extraction": extraction}, "decision": {"folder": folder},
    })
    assert repo.mark_routed(job)


def test_provenance_classifies_historic_and_new_transfers_with_concurrent_duplicates(tmp_path):
    path = tmp_path / "jobs.sqlite"
    journal = tmp_path / "drive.json"
    repo = InvoiceJobRepository(path)
    legacy, _ = repo.register_document("portal", "legacy", "1", b"legacy", filename="legacy.pdf")
    repo.discover("legacy-handoff", "1", b"legacy")
    journal.write_text(json.dumps({"content_handoffs": {str(legacy): "legacy-handoff"}}))
    with triggered("scheduled", "scan:historical"):
        repo.discover("legacy-handoff", "1", b"legacy")
    repo.register_document("gmail", "legacy-mail", "1", b"legacy")
    gmail, _ = repo.register_document("gmail", "original-mail", "1", b"gmail")
    repo.discover("gmail-transfer", "1", b"gmail", transfer=True)
    with triggered("scheduled", "internal:retry"):
        repo.discover("gmail-transfer", "1", b"gmail", transfer=True)
    drive = repo.discover("original-drive", "1", b"drive")
    with ThreadPoolExecutor(max_workers=4) as pool:
        duplicates = list(pool.map(lambda i: repo.register_document(
            "portal", f"parallel-{i}", "1", b"drive", filename=f"{i}.pdf"), range(4)))
    assert duplicates == [(drive, False)] * 4
    analytics = WorkspaceAnalytics(path, shared=True, journal=journal)
    assert analytics.intake_history(legacy) == {"original_source": "portal", "counts": [
        {"category": "duplicate", "source": "gmail", "count": 1},
        {"category": "recheck", "source": "drive", "count": 1},
        {"category": "transfer", "source": "drive", "count": 1},
    ]}
    assert analytics.intake_history(gmail) == {"original_source": "gmail", "counts": [
        {"category": "transfer", "source": "drive", "count": 1},
    ]}
    assert analytics.intake_history(drive) == {"original_source": "drive", "counts": [
        {"category": "duplicate", "source": "portal", "count": 4},
    ]}
    metrics = analytics.overview([])["totals"]
    assert (metrics["unique"], metrics["duplicate_sightings"], metrics["internal_transfers"],
            metrics["scan_rechecks"]) == (3, 5, 2, 1)
    assert len(analytics.duplicates(20, 0, "", "", "transfer")["records"]) == 2


def test_admin_dashboard_aggregates_scope_and_provenance(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_SHARED_DRIVE_QUEUE", "true")
    monkeypatch.setenv("DRIVE_STATE_FILE", str(tmp_path / "drive.json"))
    repo = InvoiceJobRepository(tmp_path / "drive.sqlite")
    first, _ = repo.register_document("gmail", "mail", "1", b"gmail")
    assert repo.register_document("drive", "handoff", "1", b"gmail") == (first, False)
    other, _ = repo.register_document("portal", "manual", "1", b"manual", filename="manual.pdf")
    usd, _ = repo.register_document("drive", "usd", "1", b"usd")
    review, _ = repo.register_document("drive", "review", "1", b"review")
    failed, _ = repo.register_document("drive", "failed", "1", b"failed")
    route(repo, first, "03_Processed", "0.10", "NGN")
    route(repo, other, "03_Processed", "0.20", "NGN")
    route(repo, usd, "03_Processed", "999999999999999999999999.999", "USD")
    route(repo, review, "04_Human_Review", "15.20", "NGN")
    route(repo, failed, "05_Failed")
    app = create_portal(tmp_path / "portal")
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        assert client.get("/portal/analytics/overview").status_code == 401
        session(app, client, "admin", "admin")
        with patch("app.bridge_client.BridgeClient.complete", side_effect=AssertionError("No inference")):
            overview = client.get("/portal/analytics/overview").json()
        assert overview["totals"]["unique"] == 5
        assert overview["totals"]["values"] == {"processed": {"NGN": "0.30", "USD": "999999999999999999999999.999"},
                                                 "review": {"NGN": "15.20"}}
        assert [overview["totals"][key] for key in ("processed", "review", "failed")] == [3, 1, 1]
        assert overview["channels"]["gmail"]["unique"] == 1
        assert overview["channels"]["drive"]["unique"] == 3
        assert overview["channels"]["drive"]["duplicate_sightings"] == 1
        rows = client.get("/portal/duplicates?source=drive&q=INV-1").json()["records"]
        assert [(row["original_source"], row["encounter_source"]) for row in rows] == [("gmail", "drive")]
        assert "external_id" not in rows[0]
        invoices = client.get("/portal/analytics/invoices?q=INV-1").json()["records"]
        assert invoices[0]["invoice_date"] == "2026-12-08"


def test_canonical_inventory_matches_production_shape_in_both_workspaces(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_SHARED_DRIVE_QUEUE", "true")
    monkeypatch.setenv("DRIVE_STATE_FILE", str(tmp_path / "drive.json"))
    root = tmp_path / "portal"
    app = create_portal(root)
    with TestClient(app, base_url=LOCAL_ORIGIN) as admin, TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        session(app, admin, "admin", "admin")
        account = session(app, reviewer, "reviewer")
        shared = InvoiceJobRepository(tmp_path / "drive.sqlite")
        admin_job, _ = shared.register_document("portal", "admin-first", "1", b"shared", filename="original.pdf")
        for i in range(4):
            assert shared.register_document("portal", f"replay-{i}", "1", b"shared",
                                            filename="alternate.pdf") == (admin_job, False)
        shared.register_document("drive", "handoff", "1", b"shared")
        shared.register_document("gmail", "replayed-mail", "1", b"shared")
        for i in range(31):
            trigger = "manual" if i < 2 else "scheduled"
            with triggered(trigger, f"scan-{i}"):
                assert shared.register_document("drive", "handoff", "1", b"shared") == (admin_job, False)
        route(shared, admin_job, "03_Processed", "53750", "NGN")
        for i, amount in enumerate(("64800", "59125", "117165")):
            content = f"email-{i}".encode()
            job, _ = shared.register_document("gmail", f"mail-{i}", "1", content)
            shared.register_document("drive", f"file-{i}", "1", content)
            if i == 1:
                shared.register_document("portal", "secondary-portal", "1", content, filename="secondary.pdf")
            if i == 2:
                shared.register_document("drive", "secondary-drive", "1", content)
            route(shared, job, "04_Human_Review", amount, "NGN")
        directory = root / account["workspace"]
        directory.mkdir(exist_ok=True)
        personal = InvoiceJobRepository(directory / "jobs.sqlite")
        for number, count in enumerate((4, 2)):
            content = b"shared" if number == 0 else b"reviewer-other"
            for i in range(count):
                job, _ = personal.register_document("portal", f"reviewer-{number}-{i}", "1", content,
                                                    filename=f"reviewer-{number}.pdf")
            route(personal, job, "03_Processed", "25", "NGN")
        with patch("app.bridge_client.BridgeClient.complete", side_effect=AssertionError("No inference")):
            for client, expected, uploads in ((admin, [4, 3, 2, 1], 6), (reviewer, [2, 1], 6)):
                rows = client.get("/portal/state").json()
                assert [row["job_id"] for row in rows["records"]] == expected
                assert rows["total"] == len(expected)
                assert [row["job_id"] for row in client.get("/portal/state?offset=1").json()["records"]] == expected[1:]
                assert [row["job_id"] for row in client.get("/portal/analytics/invoices").json()["records"]] == expected
                assert [int(row["Job"]) for row in csv.DictReader(io.StringIO(client.get("/portal/report").text))] == expected
                report_rows = list(csv.DictReader(io.StringIO(client.get("/portal/report").text)))
                assert len(client.get("/portal/uploads/history").json()["records"]) == uploads
            assert admin.get("/portal/state?source=portal&q=original").json()["total"] == 1
            assert admin.get("/portal/state?source=portal&q=alternate").json()["total"] == 0
            assert admin.get("/portal/state?source=gmail&destination=04_Human_Review").json()["total"] == 3
            assert admin.get("/portal/state?source=drive").json()["total"] == 0
            assert reviewer.get("/portal/state?source=portal&view=duplicates").json()["total"] == 2
            assert reviewer.get("/portal/documents/admin-first").status_code == 404
            assert admin.get("/portal/documents/reviewer-0-0").status_code == 404
            overview = admin.get("/portal/analytics/overview").json()["totals"]
            assert (overview["unique"], overview["processed"], overview["review"]) == (4, 1, 3)
            assert overview["values"]["processed"] == {"NGN": "53750"}
            assert overview["values"]["review"] == {"NGN": "241090"}
            assert (overview["duplicate_sightings"], overview["scan_rechecks"]) == (11, 31)
            events = admin.get("/portal/duplicates?category=recheck&limit=40").json()["records"]
            assert [row["category"] for row in events] == ["recheck"] * 31
            assert reviewer.get("/portal/duplicates?category=recheck").json()["records"] == []
            assert len(reviewer.get("/portal/duplicates?category=duplicate").json()["records"]) == 4
            assert admin.get("/portal/admin/usage").json()["totals"]["known_requests"] == 0


def test_review_context_and_csv_are_workspace_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_SHARED_DRIVE_QUEUE", "true")
    monkeypatch.setenv("DRIVE_STATE_FILE", str(tmp_path / "drive.json"))
    app = create_portal(tmp_path)
    with TestClient(app, base_url=LOCAL_ORIGIN) as admin, TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        admin_scope = session(app, admin, "admin-context", "admin")
        reviewer_scope = session(app, reviewer, "reviewer-context")
        for client, scope, filename, label in (
            (admin, admin_scope, "admin-synthetic.pdf", "Administrator synthetic finding"),
            (reviewer, reviewer_scope, "reviewer-synthetic.pdf", "Reviewer synthetic finding"),
        ):
            path = (tmp_path / "drive.sqlite" if scope["role"] == "admin"
                    else tmp_path / scope["workspace"] / "jobs.sqlite")
            path.parent.mkdir(parents=True, exist_ok=True)
            repo = InvoiceJobRepository(path)
            job, _ = repo.register_document("portal", filename, "1", filename.encode(), filename=filename)
            fence = repo.claim(job, "fixture", 100, 60)
            assert repo.start_submission(job, "fixture", fence, 101)
            extraction = {"supplier_name": "Fixture supplier", "invoice_number": filename,
                          "currency": "NGN", "subtotal": "100", "tax": "7.5", "tax_rate": "7.5%", "total": "107.5"}
            assert repo.record_extraction(job, "fixture", fence, 102, extraction, outcome={
                "receipt": {"extraction": extraction}, "decision": {
                    "folder": "04_Human_Review", "document_classification": "SYNTHETIC",
                    "reason_codes": ["SYNTHETIC_DOCUMENT"],
                    "findings": [{"code": "SYNTHETIC_DOCUMENT_CLASSIFICATION", "label": label}],
                    "check_states": {"total_matches": "passed"},
                },
            })
            assert repo.mark_routed(job)
            state_row = client.get("/portal/state", params={"q": filename}).json()["records"][0]
            assert state_row["financial_validation"] == "Passed"
            assert state_row["document_classification_label"] == "Synthetic"
            assert state_row["review_reasons"] == ["The active synthetic document safety policy requires Human Review.", label]
            report_response = client.get("/portal/report")
            assert report_response.status_code == 200
            assert "text/csv" in report_response.headers["content-type"]
            assert 'attachment; filename="invoice-report.csv"' == report_response.headers["content-disposition"]
            csv_row = next(row for row in csv.DictReader(io.StringIO(report_response.text))
                           if row["Filename"] == filename)
            assert csv_row["Processing status"] == "Needs Review"
            assert csv_row["Financial validation"] == "Passed"
            assert csv_row["Reason for review"] == "The active synthetic document safety policy requires Human Review.; " + label
            assert csv_row["Required next action"] == (
                "Confirm demonstration context before allowing synthetic documents into an accounting workflow."
            )
            detail = client.get("/portal/documents/" + state_row["document_id"]).json()
            assert csv_row["Required next action"] == "; ".join(detail["interpretation"]["next_actions"])
        assert admin.get("/portal/state", params={"q": "reviewer-synthetic.pdf"}).json()["records"] == []
        assert reviewer.get("/portal/state", params={"q": "admin-synthetic.pdf"}).json()["records"] == []


def test_reviewer_discovery_pagination_and_isolation(tmp_path):
    app = create_portal(tmp_path)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client, TestClient(app, base_url=LOCAL_ORIGIN) as second:
        own = session(app, client, "reviewer")
        session(app, second, "other")
        path = tmp_path / own["workspace"] / "jobs.sqlite"
        path.parent.mkdir()
        repo = InvoiceJobRepository(path)
        for number in range(29):
            repo.register_document("portal", f"doc-{number}", "1", str(number).encode(),
                                   filename=f"fixture-{number}.pdf")
        batch, _ = repo.register_document("portal", "batch", "1", b"batch", filename="batch.pdf", mode="batch")
        fence = repo.claim(batch, "worker", 100, 90)
        assert repo.start_submission(batch, "worker", fence, 101)
        repo.trace(f"job:{batch}:{fence}", "batch_active", job=batch, status="awaiting")
        assert len(client.get("/portal/state").json()["records"]) == 25
        assert client.get("/portal/analytics/overview").json()["totals"]["unique"] == 30
        first = client.get("/portal/executions/active?limit=25").json()
        tail = client.get("/portal/executions/active", params={"offset": first["next_offset"]}).json()
        assert len(first["records"]) == 25 and len(tail["records"]) == 5
        assert any(row["execution_state"] == "awaiting_batch" for row in first["records"])
        history = client.get("/portal/executions/history?q=batch.pdf&mode=batch&limit=1").json()
        assert history["records"][0]["stage"] == "batch_active"
        ref = history["records"][0]["execution"]
        assert client.get(f"/portal/traces/{ref}").status_code == 200
        assert second.get(f"/portal/traces/{ref}").status_code == 404
        assert second.get("/portal/executions/active").json()["records"] == []
        assert second.get("/portal/analytics/overview").json()["totals"]["unique"] == 0
        assert second.get("/portal/ingestions/gmail/scans").status_code == 403
        assert client.get("/portal/executions/active?limit=101").status_code == 422


def test_expenditure_separates_estimates_unpriced_and_workspace(tmp_path):
    app = create_portal(tmp_path)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client, TestClient(app, base_url=LOCAL_ORIGIN) as other:
        own = session(app, client, "reviewer")
        second = session(app, other, "second")
        with app.state.usage.connect() as db:
            for workspace, job, mode, reported, estimate in (
                (own["workspace"], 1, "direct", 174, None),
                (own["workspace"], 2, "batch", None, 87),
                (second["workspace"], 1, "direct", 167, None),
            ):
                db.execute("""INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,day,
                    created_at,state,estimate,reported,estimated_cost,role,input_tokens,output_tokens,total_tokens)
                    VALUES (?,?,?,?,?,'portal',?,'2026-12-08',1,?,0,?,?,'reviewer',100,10,110)""",
                           (f"{workspace}:{job}", workspace, own["email"], job, "fixture-model", mode,
                            "reported" if reported is not None else "unpriced", reported, estimate))
        data = client.get("/portal/analytics/expenditure", params={"workspace": second["workspace"]}).json()
        assert data["totals"] == {"reported_minor": 174, "estimated_minor": 87, "input_tokens": 200,
                                   "output_tokens": 20, "total_tokens": 220, "direct_items": 1,
                                   "batch_items": 1, "unpriced_items": 1}
        assert {row["mode"] for row in data["expenditure"]} == {"batch", "direct"}
        assert other.get("/portal/analytics/expenditure").json()["totals"]["reported_minor"] == 167
        assert client.get("/portal/analytics/expenditure?start=2026-12-09").json()["totals"]["reported_minor"] is None
        assert "usage_breakdown" not in data
        overview = client.get("/portal/analytics/overview").json()
        assert "usage_breakdown" not in overview
        assert overview["totals"]["usage"] == data["totals"]
        assert client.get("/portal/admin/usage").status_code == 403


def test_admin_expenditure_breakdown_uses_one_ledger_scope(tmp_path):
    app = create_portal(tmp_path)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        assert client.get("/portal/analytics/overview").status_code == 401
        assert client.get("/portal/admin/usage").status_code == 401
        admin = session(app, client, "admin", "admin")
        with app.state.usage.connect() as db:
            db.executemany("""INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,
                day,created_at,state,estimate,reported,estimated_cost,role,total_tokens,request_id)
                VALUES (?,?,?,?, 'fixture-model', 'portal', ?, '2026-12-08',1,?,0,?,?,?,?,?)""", [
                ("admin-direct", admin["workspace"], admin["email"], 1, "direct",
                 "reported", 231, None, "admin", 221, "fixture-a"),
                ("admin-batch", admin["workspace"], admin["email"], 2, "batch",
                 "unpriced", None, 81, "admin", 115, "fixture-b"),
                ("reviewer-direct", "other", "other@example.test", 1, "direct",
                 "reported", 102, None, "reviewer", 123, "fixture-c"),
                ("reviewer-zero", "other", "other@example.test", 2, "direct",
                 "reported", 0, None, "reviewer", 10, "fixture-d"),
                ("reviewer-pending", "other", "other@example.test", 3, "direct",
                 "uncertain", None, None, "reviewer", None, None),
            ])
        overview = client.get("/portal/analytics/overview").json()
        usage = client.get("/portal/admin/usage").json()
        scopes = overview["usage_breakdown"]
        assert usage["usage_breakdown"] == scopes
        assert scopes["platform"] == overview["totals"]["usage"]
        assert scopes["platform"] == {
            "reported_minor": 333, "estimated_minor": 81, "input_tokens": None, "output_tokens": None,
            "total_tokens": 469, "direct_items": 3, "batch_items": 1, "unpriced_items": 1,
        }
        assert (scopes["admin"]["reported_minor"], scopes["admin"]["total_tokens"],
                scopes["admin"]["unpriced_items"]) == (231, 336, 1)
        assert (scopes["reviewer"]["reported_minor"], scopes["reviewer"]["total_tokens"],
                scopes["reviewer"]["unpriced_items"]) == (102, 133, 0)
        batch = client.get("/portal/admin/usage?mode=batch").json()["usage_breakdown"]
        assert batch["platform"] == batch["admin"]
        assert batch["platform"]["reported_minor"] is None
        assert batch["reviewer"]["direct_items"] == batch["reviewer"]["batch_items"] == 0


def test_scan_coverage_and_concurrent_read_during_claim(tmp_path):
    app = create_portal(tmp_path)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        admin = session(app, client, "admin", "admin")
        assert client.get("/portal/ingestions/gmail/scans").json()["records"] == []
        assert client.get("/portal/ingestions/gmail/skipped").json()["records"] == []
        requests = OperatorRequests(tmp_path / "operator.sqlite")
        operation, _ = requests.enqueue("gmail", admin, 10)
        requests.claim(11)
        requests.finish(operation, 13, state="completed", count=2)
        rows = client.get("/portal/ingestions/gmail/scans").json()["records"]
        assert rows == [{"started_ms": 11000, "trigger": "manual", "status": "completed",
                         "duration_ms": 2000, "recorded_result_count": 2}]
        path = tmp_path / admin["workspace"] / "jobs.sqlite"
        path.parent.mkdir()
        repo = InvoiceJobRepository(path)
        job, _ = repo.register_document("portal", "doc", "1", b"queued", filename="queued.pdf")
        with triggered("scheduled", "scheduled:fixture"):
            repo.trace("synthetic-scan", "gmail_query", source="gmail", started=15000)
            repo.trace("synthetic-message", "gmail_skip", source="gmail", code="SENDER_FILTER", started=15001)
            repo.trace("synthetic-attachment", "gmail_skip", source="gmail", code="SIZE_LIMIT", started=15002)
        observed = client.get("/portal/ingestions/gmail/scans").json()["records"][0]
        assert observed == {"started_ms": 15000, "trigger": "scheduled", "status": "observed",
                            "duration_ms": None, "discovered": None}
        assert client.get("/portal/ingestions/gmail/skipped").json()["records"] == [
            {"started_ms": 15002, "trigger": "scheduled", "code": "SIZE_LIMIT"}
        ]
        with sqlite3.connect(path) as writer, ThreadPoolExecutor(max_workers=2) as pool:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("UPDATE invoice_jobs SET state='claimed' WHERE id=?", (job,))
            future = pool.submit(client.get, "/portal/analytics/overview")
            assert future.result(timeout=3).json()["totals"]["queued"] == 1
            writer.commit()
        assert client.get("/portal/analytics/overview").json()["totals"]["active"] == 1


def test_retention_blocks_expired_analytics_but_preserves_usage(tmp_path):
    from datetime import datetime, timezone

    current = datetime(2026, 12, 8, 12, tzinfo=timezone.utc).timestamp()
    app = create_portal(tmp_path, settings=RuntimeSettings(retention_hours=24),
                        clock=lambda: current, reviewer_storage=object())
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        identity = session(app, client, "reviewer")
        path = tmp_path / identity["workspace"] / "jobs.sqlite"
        path.parent.mkdir()
        repo = InvoiceJobRepository(path)
        job, _ = repo.register_document("portal", "doc", "1", b"old", filename="sensitive.pdf")
        route(repo, job, "03_Processed", "50.00", "NGN")
        with sqlite3.connect(path) as writer:
            writer.execute("UPDATE portal_documents SET created_at='2026-12-07 12:00:00'")
        with app.state.usage.connect() as ledger:
            ledger.execute("""INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,day,
                created_at,state,estimate,reported,role)
                VALUES ('retained-usage',?,?,?,'fixture','portal','direct','2026-12-07',1,'reported',0,5,'reviewer')""",
                           (identity["workspace"], identity["email"], job))
        totals = client.get("/portal/analytics/overview").json()["totals"]
        assert totals["values"]["processed"] == {}
        assert totals["usage"]["reported_minor"] == 5
        for route_path in ("analytics/invoices", "executions/history", "executions/active", "duplicates"):
            assert client.get(f"/portal/{route_path}").json()["records"] == []
