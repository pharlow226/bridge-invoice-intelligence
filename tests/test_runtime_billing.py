import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.bridge_client import BridgeResult
from app.job_repository import InvoiceJobRepository
from app.portal import LOCAL_ORIGIN, create_portal
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import AdmissionDenied, UsageLedger, estimate_minor

RECEIPT = {"cost_ngn": "1.74", "request_id": "req", "latency_ms": 2601,
           "usage": {"prompt_tokens": 817, "completion_tokens": 342, "total_tokens": 1159}}


@pytest.fixture
def ledger(tmp_path):
    settings = RuntimeSettings(live_inference=True, batch_enabled=True)
    now = [0]
    return UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now[0]), now


def reserve(ledger, n, mode="direct", account="reviewer", workspace="local"):
    ledger.reserve(attempt=f"attempt-{n}", workspace=workspace, account=account, job=n, mode=mode,
                   source="portal", model="model")


def test_budget_concurrency_mixed_modes_and_replay(ledger):
    ledger, _ = ledger
    def claim(n):
        try:
            reserve(ledger, n, "direct" if n % 2 else "batch")
            return n
        except AdmissionDenied:
            return None

    with ThreadPoolExecutor(10) as pool:
        admitted = [value for value in pool.map(claim, range(10)) if value is not None]
    n, = admitted
    receipt = dict(RECEIPT)
    ledger.record_response(f"attempt-{n}", receipt, batch_id="batch" if n % 2 == 0 else None)
    ledger.record_response(f"attempt-{n}", receipt, batch_id="batch" if n % 2 == 0 else None)
    assert ledger.summary()["reported"] == 174
    assert ledger.summary()["input_tokens"] == 817
    assert ledger.expenditure(source="portal")["expenditure"][0]["known_requests"] == 1
    assert ledger.expenditure(source="gmail")["expenditure"] == []
    with pytest.raises(AdmissionDenied):
        reserve(ledger, n)


def test_uncertain_holds_survive_restart_and_pause(ledger):
    ledger, now = ledger
    reserve(ledger, 1)
    assert ledger.change_pending("attempt-1", uncertain=True)
    now[0] += 86400
    reopened = UsageLedger(ledger.path, ledger.settings, lambda: now[0])
    assert reopened.summary()["active"] == 1
    with pytest.raises(AdmissionDenied):
        reserve(reopened, 2, "batch")
    reopened.record_response("attempt-1", {"cost_ngn": "10", "request_id": "after-timeout"})
    reopened.pause(True)
    with pytest.raises(AdmissionDenied):
        reserve(reopened, 2)
    assert reopened.summary()["reported"] == 1000
    reopened.pause(False)
    reserve(reopened, 2, "batch")


def test_expenditure_limits_enforce_workspace_and_global_budgets(ledger):
    ledger, _ = ledger
    reserve(ledger, 1)
    ledger.record_response("attempt-1", {"cost_ngn": "105", "request_id": "expensive"})
    with pytest.raises(AdmissionDenied) as denied:
        reserve(ledger, 2, "batch", account="other", workspace="other-ws")
    assert denied.value.code == "BUDGET_LIMIT"
    assert denied.value.scope == "global"
    assert denied.value.reason_code == "GLOBAL_DAILY_BUDGET_LIMIT"
    assert denied.value.trace_code_for("admin") == "GLOBAL_BUDGET_LIMIT"
    assert ledger.summary()["reported"] == 10500


def test_per_account_document_limits_and_unknown_cost(ledger):
    ledger, _ = ledger
    for n in range(5):
        reserve(ledger, n)
        ledger.record_response(f"attempt-{n}", {"request_id": f"req-{n}"})
    assert ledger.summary("reviewer")["remaining_documents"] == 0
    with pytest.raises(AdmissionDenied):
        reserve(ledger, 10)
    reserve(ledger, 11, account="other", workspace="other-ws")


def test_configuration_rotation_admin_role_and_kill_switch(tmp_path):
    settings = RuntimeSettings.from_env({"ADMIN_PASSWORD": "admin-test-credential", "DEMO_PASSWORD": "demo-test-credential",
                                         "SESSION_SECRET": "s" * 40, "DEMO_MAX_FILES_PER_UPLOAD": "2"})
    root = tmp_path / "portal"
    headers = {"origin": LOCAL_ORIGIN}
    app = create_portal(root, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        assert client.post("/portal/login", headers=headers, json={
            "email": settings.demo_email, "password": settings.demo_password,
        }).status_code == 204
        assert client.get("/portal/state").json()["limits"]["files"] == 2
        assert client.get("/portal/admin/usage").status_code == 403
        assert client.post("/portal/login", headers=headers, json={
            "email": settings.admin_email, "password": settings.admin_password,
        }).status_code == 204
        csrf = client.get("/portal/state").json()["csrf"]
        assert client.post("/portal/admin/demo-control", headers={**headers, "x-csrf-token": csrf},
                           json={"paused": True}).status_code == 200
        assert client.get("/portal/admin/usage").json()["control"]["paused"]

    with TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        assert reviewer.post("/portal/login", headers=headers, json={
            "email": settings.demo_email, "password": settings.demo_password,
        }).status_code == 204
        cookie = reviewer.cookies.get("invoice_session")
        assert app.state.accounts.session(cookie) is not None
    app2 = create_portal(root, settings=replace(settings, demo_password="rotated-demo-test-credential"))
    assert app2.state.accounts.session(cookie) is None
    assert app2.state.usage.summary()["paused"]
    stored = (root / "accounts.sqlite").read_bytes()
    assert not any(secret.encode() in stored for secret in (settings.admin_password, settings.demo_password))


def test_web_auth_file_rotates_both_existing_accounts_without_recreating_workspaces(tmp_path):
    root = tmp_path / "portal"
    original = RuntimeSettings(admin_password="original-admin-fixture", demo_password="original-demo-fixture",
                               session_secret="a" * 40)
    old_app = create_portal(root, settings=original)
    accounts = [dict(row) for row in old_app.state.accounts.workspaces()]
    headers = {"origin": LOCAL_ORIGIN}
    with TestClient(old_app, base_url=LOCAL_ORIGIN) as client:
        assert client.post("/portal/login", headers=headers, json={
            "email": original.demo_email, "password": original.demo_password,
        }).status_code == 204
        old_cookie = client.cookies.get("invoice_session")
    path = tmp_path / "auth.json"
    path.write_text(json.dumps({"ADMIN_PASSWORD": "replacement-admin-fixture",
                                "DEMO_PASSWORD": "replacement-demo-fixture", "SESSION_SECRET": "b" * 40}))
    new = RuntimeSettings().with_portal_auth(path)
    app = create_portal(root, settings=new)
    assert [dict(row) for row in app.state.accounts.workspaces()] == accounts
    assert app.state.accounts.session(old_cookie) is None
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        for email, before, after in ((new.admin_email, original.admin_password, new.admin_password),
                                      (new.demo_email, original.demo_password, new.demo_password)):
            assert client.post("/portal/login", headers=headers, json={
                "email": email, "password": before,
            }).status_code == 401
            assert client.post("/portal/login", headers=headers, json={
                "email": email, "password": after,
            }).status_code == 204
    path.unlink()
    with pytest.raises(ValueError, match="web authentication file"):
        new.with_portal_auth(path)


def test_guarded_engine_records_usage_and_never_submits_twice(ledger, tmp_path):
    ledger, _ = ledger
    engine = ProcessingEngine(InvoiceJobRepository(tmp_path / "jobs.sqlite"), lambda: 0)
    document = b"%PDF-1.4\nSynthetic\n%%EOF"
    job, _ = engine.receive("portal", "demo", "1", document)
    fence = engine.jobs.claim(job, "worker", 0, 30)

    class Bridge:
        model = "model"
        calls = 0

        def complete(self, *_):
            self.calls += 1
            return BridgeResult({}, 100, "model", "unique", {"total_tokens": 50}, "0.30")

    bridge = Bridge()
    admission = ReviewerAdmission(ledger, "id", "local", "reviewer", "portal")
    engine.submit(job, "worker", fence, document, bridge, admission=admission)
    with pytest.raises(AdmissionDenied):
        engine.submit(job, "worker", fence, document, bridge, admission=admission)
    assert bridge.calls == 1
    assert ledger.summary()["reported"] == 30
    assert engine.jobs.processing_outcome(job)["billing_attempt"] == "id"

def test_admin_reporting_deduplicates_pilot_and_separates_estimates(ledger):
    ledger, now = ledger
    now[0] = 12 * 86400
    pilot = {**RECEIPT, "model": "gemini-3.5-flash-lite"}
    for _ in range(2):
        ledger.record_admin_response(workspace="pilot", account="admin", job=1, source="drive",
                                     mode="direct", receipt=pilot, timestamp=3 * 86400)
    reserve(ledger, 2)
    ledger.record_response("attempt-2", {**pilot, "request_id": "reviewer-req", "cost_ngn": None})
    all_time = ledger.expenditure()["totals"]
    assert all_time["reported_minor"] == 174
    assert all_time["estimated_minor"] == 173
    assert all_time["known_requests"] == 2
    assert all_time["input_tokens"] == 1634
    assert all_time["output_tokens"] == 684
    assert all_time["average_latency_ms"] == 2601
    assert all_time["average_reported_minor"] == 174
    for period in ("today", "week"):
        assert ledger.expenditure(period=period)["totals"]["known_requests"] == 1
    assert ledger.expenditure(period="month")["totals"]["known_requests"] == 2
    assert ledger.expenditure(role="admin", source="drive", mode="direct")["totals"]["reported_minor"] == 174
    assert ledger.expenditure(role="reviewer")["totals"]["reported_minor"] == 0
    assert ledger.summary("reviewer")["estimated"] == 173


def test_no_wallet_route_and_reviewers_cannot_read_global_expenditure(tmp_path):
    settings = RuntimeSettings(admin_password="admin-test-credential", demo_password="demo-test-credential")
    portal = create_portal(tmp_path / "portal", settings=settings)
    portal.state.usage.record_admin_response(workspace="pilot", account=settings.admin_email, job=1,
                                             source="drive", mode="direct", receipt=RECEIPT, timestamp=0)
    headers = {"origin": LOCAL_ORIGIN}
    with TestClient(portal, base_url=LOCAL_ORIGIN) as client:
        assert client.post("/portal/login", headers=headers, json={
            "email": settings.demo_email, "password": settings.demo_password,
        }).status_code == 204
        assert client.get("/portal/admin/usage").status_code == 403
        assert client.get("/portal/state").json()["usage"]["reported"] is None
        assert client.post("/portal/login", headers=headers, json={
            "email": settings.admin_email, "password": settings.admin_password,
        }).status_code == 204
        result = client.get("/portal/admin/usage")
        assert result.json()["totals"]["reported_minor"] == 174
        assert "wallet" not in result.text
        assert client.post("/portal/admin/wallet", headers=headers).status_code == 404
