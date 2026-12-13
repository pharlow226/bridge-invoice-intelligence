"""Comprehensive regression, concurrency, recovery, and isolation tests for global expenditure safeguards."""

import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.background_worker import PortalQueue
from app.bridge_client import BridgeClient, BridgeError, BridgeResult
from app.demo_worker import DemoRun
from app.drive_state import DriveState
from app.invoice_interpretation import interpret_invoice
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches
from app.portal import LOCAL_ORIGIN, create_portal
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import AdmissionDenied, PLATFORM_CAPACITY_MESSAGE, UsageLedger

ROOT = Path(__file__).resolve().parents[1]
PDF = (ROOT / "evaluation/demo/clear-invoice.pdf").read_bytes()
VALID_EXTRACTION = {
    "document_type": "invoice",
    "supplier_name": "Acme Industrial Ltd",
    "invoice_number": "INV-SAFE-001",
    "invoice_date": "2026-12-09",
    "due_date": "2026-12-23",
    "currency": "NGN",
    "subtotal": 10000.0,
    "tax_amount": 750.0,
    "total_amount": 10750.0,
    "line_items": [{"description": "Maintenance", "quantity": 1, "unit_price": 10000.0, "amount": 10000.0}],
    "category": "services",
    "requires_human_review": False,
    "confidence_note": "Clear synthetic invoice.",
    "is_invoice": True,
    "missing_fields": [],
    "ambiguous_fields": [],
}


def wat(year, month, day, hour=12, minute=0, second=0):
    """Return UNIX timestamp for a WAT (UTC+1) wall-clock moment."""
    return int(datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc).timestamp()) - 3600


def bridge_for(transport):
    return BridgeClient(
        client=transport,
        api_key="synthetic-private-key",
        base_url="https://bridge.example/v1",
        model="gemini-3.5-flash-lite",
        prompt="extract",
    )


def portal_settings(**overrides):
    defaults = dict(
        admin_password="admin-test-credential-1234",
        demo_password="reviewer-test-credential-1234",
        session_secret="s" * 40,
        live_inference=True,
        batch_enabled=True,
    )
    defaults.update(overrides)
    return RuntimeSettings(**defaults)


def login(client, email, password):
    response = client.post(
        "/portal/login",
        headers={"origin": LOCAL_ORIGIN},
        json={"email": email, "password": password},
    )
    assert response.status_code == 204
    return client.get("/portal/state").json()["csrf"]


@pytest.mark.parametrize("policy", ["review", "allow_demo"])
def test_admin_operations_reports_active_synthetic_policy_for_channel_notice(tmp_path, policy):
    settings = portal_settings(synthetic_policy=policy)
    app = create_portal(tmp_path / policy, settings=settings)
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        login(client, settings.admin_email, settings.admin_password)
        assert client.get("/portal/admin/operations").json()["synthetic_policy"] == policy
        html = client.get("/portal").text
        assert 'data.synthetic_policy==="review"' in html
        assert "Synthetic or demonstration invoices identified by the active document safety policy" in html


# ---------------------------------------------------------------------------
# 1. Configuration defaults & validation
# ---------------------------------------------------------------------------

def test_default_production_safeguard_settings_and_env_overrides():
    defaults = RuntimeSettings.from_env({})
    assert defaults.global_daily_kobo == 10000
    assert defaults.global_monthly_kobo == 100000
    assert defaults.global_max_concurrent == 1
    assert defaults.admin_daily_kobo == 5000
    assert defaults.admin_monthly_kobo == 50000
    assert defaults.admin_daily_submissions == 10
    assert defaults.admin_max_concurrent == 1
    assert defaults.admin_reserve_kobo == 700
    assert defaults.demo_daily_kobo == 3500
    assert defaults.demo_monthly_kobo == 35000
    assert defaults.daily_files == 5
    assert defaults.max_concurrent == 1
    assert defaults.demo_reserve_kobo == 700

    custom = RuntimeSettings.from_env({
        "GLOBAL_DAILY_BUDGET_NGN": "120",
        "GLOBAL_MONTHLY_BUDGET_NGN": "1200",
        "GLOBAL_MAX_CONCURRENT_JOBS": "2",
        "ADMIN_DAILY_BUDGET_NGN": "60",
        "ADMIN_MONTHLY_BUDGET_NGN": "600",
        "ADMIN_DAILY_SUBMISSION_LIMIT": "12",
        "ADMIN_MAX_CONCURRENT_JOBS": "2",
        "ADMIN_RESERVATION_NGN": "8",
        "DEMO_DAILY_BUDGET_NGN": "40",
        "DEMO_MONTHLY_BUDGET_NGN": "400",
        "DEMO_MAX_FILES_PER_DAY": "6",
        "DEMO_MAX_CONCURRENT_JOBS": "2",
        "DEMO_RESERVATION_NGN": "6",
    })
    assert (custom.global_daily_kobo, custom.global_monthly_kobo, custom.global_max_concurrent) == (12000, 120000, 2)
    assert (custom.admin_daily_kobo, custom.admin_monthly_kobo, custom.admin_reserve_kobo) == (6000, 60000, 800)
    assert (custom.demo_daily_kobo, custom.demo_monthly_kobo, custom.demo_reserve_kobo) == (4000, 40000, 600)


@pytest.mark.parametrize("bad_env", [
    {"GLOBAL_DAILY_BUDGET_NGN": "0"},
    {"GLOBAL_DAILY_BUDGET_NGN": "-10"},
    {"GLOBAL_DAILY_BUDGET_NGN": "abc"},
    {"GLOBAL_MONTHLY_BUDGET_NGN": "50", "GLOBAL_DAILY_BUDGET_NGN": "100"},
    {"GLOBAL_MAX_CONCURRENT_JOBS": "0"},
    {"ADMIN_DAILY_BUDGET_NGN": "0"},
    {"ADMIN_MONTHLY_BUDGET_NGN": "20", "ADMIN_DAILY_BUDGET_NGN": "50"},
    {"ADMIN_RESERVATION_NGN": "51", "ADMIN_DAILY_BUDGET_NGN": "50"},
    {"ADMIN_RESERVATION_NGN": "25", "GLOBAL_DAILY_BUDGET_NGN": "20", "ADMIN_DAILY_BUDGET_NGN": "50"},
    {"DEMO_DAILY_BUDGET_NGN": "0"},
    {"DEMO_MONTHLY_BUDGET_NGN": "10", "DEMO_DAILY_BUDGET_NGN": "35"},
    {"DEMO_RESERVATION_NGN": "36", "DEMO_DAILY_BUDGET_NGN": "35"},
    {"DEMO_RESERVATION_NGN": "0"},
])
def test_invalid_or_inconsistent_safeguard_settings_fail_fast(bad_env):
    with pytest.raises(ValueError):
        RuntimeSettings.from_env(bad_env)


def test_direct_runtime_settings_rejects_inconsistent_values():
    with pytest.raises(ValueError):
        RuntimeSettings(global_daily_kobo=0)
    with pytest.raises(ValueError):
        RuntimeSettings(global_daily_kobo=5000, global_monthly_kobo=4000)
    with pytest.raises(ValueError):
        RuntimeSettings(demo_daily_kobo=3500, demo_monthly_kobo=3000)


# ---------------------------------------------------------------------------
# 2. Real multi-connection, multi-thread & multi-process atomic contention
# ---------------------------------------------------------------------------

def test_cross_role_concurrent_submissions_share_single_global_slot(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, batch_enabled=True, global_max_concurrent=1)
    db_path = tmp_path / "usage.sqlite"
    UsageLedger(db_path, settings, lambda: now)

    barrier = threading.Barrier(2)

    def race(role):
        # Each thread uses its own UsageLedger instance & independent SQLite connection.
        ledger = UsageLedger(db_path, settings, lambda: now)
        barrier.wait(timeout=5)
        try:
            attempt = f"admin:ws-admin:1" if role == "admin" else "portal:ws-rev:1"
            ledger.reserve(
                attempt=attempt,
                workspace=f"ws-{role}",
                account=f"{role}@example.test",
                job=1,
                model="gemini-3.5-flash-lite",
                source="portal",
                mode="direct",
                role=role,
            )
            return (role, "admitted", None, None)
        except AdmissionDenied as denied:
            return (role, denied.code, denied.scope, denied.reason_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(race, ["admin", "reviewer"]))

    admitted = [o for o in outcomes if o[1] == "admitted"]
    denied = [o for o in outcomes if o[1] != "admitted"]
    assert len(admitted) == 1
    assert len(denied) == 1
    assert denied[0][1] == "CONCURRENCY_LIMIT"
    assert denied[0][2] == "global"
    assert denied[0][3] == "GLOBAL_CONCURRENCY_LIMIT"

    ledger = UsageLedger(db_path, settings, lambda: now)
    snap = ledger.protection_snapshot()
    assert snap["global"]["active_slots"] == 1
    assert snap["global"]["outstanding_reservations_minor"] == 700


def test_cross_role_race_for_last_global_budget_reservation_is_atomic(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    # Allow concurrent slots=2 so the race specifically tests the final ₦7 global budget boundary.
    settings = RuntimeSettings(
        live_inference=True,
        global_daily_kobo=1400,
        global_monthly_kobo=10000,
        global_max_concurrent=2,
        admin_daily_kobo=5000,
        admin_max_concurrent=2,
        admin_reserve_kobo=700,
        demo_daily_kobo=3500,
        max_concurrent=2,
        demo_reserve_kobo=700,
    )
    db_path = tmp_path / "usage.sqlite"
    seed = UsageLedger(db_path, settings, lambda: now)
    # Pre-spend ₦7 so exactly ₦7 remains globally across both roles.
    seed.reserve(
        attempt="admin:ws-admin:1", workspace="ws-admin", account="admin@example.test",
        job=1, model="m", source="portal", mode="direct", role="admin",
    )
    seed.record_response("admin:ws-admin:1", {"request_id": "seed-1", "cost_ngn": "7.00"})

    barrier = threading.Barrier(2)

    def contend(role):
        ledger = UsageLedger(db_path, settings, lambda: now)
        barrier.wait(timeout=5)
        try:
            ledger.reserve(
                attempt=f"admin:ws-admin:2" if role == "admin" else "portal:ws-rev:2",
                workspace=f"ws-{role}",
                account=f"{role}@example.test",
                job=2,
                model="m",
                source="portal",
                mode="direct",
                role=role,
            )
            return (role, "admitted", None)
        except AdmissionDenied as denied:
            return (role, denied.reason_code, denied.scope)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(contend, ["admin", "reviewer"]))

    assert sum(1 for o in outcomes if o[1] == "admitted") == 1
    losers = [o for o in outcomes if o[1] != "admitted"]
    assert len(losers) == 1
    assert losers[0][1] == "GLOBAL_DAILY_BUDGET_LIMIT"
    assert losers[0][2] == "global"


def test_cross_process_sqlite_atomic_admission_under_wal_contention(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    db_path = tmp_path / "shared-usage.sqlite"
    UsageLedger(db_path, RuntimeSettings(live_inference=True, global_max_concurrent=1), lambda: now)

    script = "\n".join([
        "import json, sys",
        "from pathlib import Path",
        "from app.runtime_settings import RuntimeSettings",
        "from app.usage_ledger import AdmissionDenied, UsageLedger",
        "role = sys.argv[1]",
        "ledger = UsageLedger(Path(sys.argv[2]), RuntimeSettings(live_inference=True, global_max_concurrent=1), lambda: int(sys.argv[3]))",
        "attempt = 'admin:ws-admin:1' if role == 'admin' else 'portal:ws-rev:1'",
        "try:",
        "    ledger.reserve(attempt=attempt, workspace='ws-' + role, account=role, job=1, model='m', source='portal', mode='direct', role=role)",
        "    print(json.dumps({'role': role, 'result': 'admitted'}))",
        "except AdmissionDenied as e:",
        "    print(json.dumps({'role': role, 'result': e.reason_code, 'scope': e.scope}))",
    ])
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", script, role, str(db_path), str(now)],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for role in ("admin", "reviewer")
    ]
    results = []
    for proc in procs:
        out, err = proc.communicate(timeout=30)
        assert proc.returncode == 0, err
        results.append(json.loads(out.strip()))

    assert sum(1 for r in results if r["result"] == "admitted") == 1
    denied = [r for r in results if r["result"] != "admitted"]
    assert len(denied) == 1
    assert denied[0]["result"] == "GLOBAL_CONCURRENCY_LIMIT"
    assert denied[0]["scope"] == "global"


def test_concurrent_duplicate_submissions_reserve_and_bill_at_most_once(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, global_max_concurrent=2, max_concurrent=2)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    job, _ = jobs.register_document("portal", "doc-1", "1", PDF)

    barrier = threading.Barrier(4)

    def attempt_reserve(idx):
        barrier.wait(timeout=5)
        try:
            ledger.reserve(
                attempt=f"portal:ws:{job}:{idx}",
                workspace="ws",
                account="rev@example.test",
                job=job,
                model="m",
                source="portal",
                mode="direct",
                role="reviewer",
            )
            return "admitted"
        except AdmissionDenied as denied:
            return denied.code

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(attempt_reserve, range(4)))
    assert outcomes.count("admitted") == 1
    assert outcomes.count("DUPLICATE_ATTEMPT") == 3


def test_reserve_batch_all_or_nothing_rollback_and_global_concurrency_cap(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    # Global concurrency=1 prevents any multi-item batch from admitting >1 item.
    strict = UsageLedger(
        tmp_path / "strict.sqlite",
        RuntimeSettings(live_inference=True, batch_enabled=True, admin_max_concurrent=3, global_max_concurrent=1),
        lambda: now,
    )
    items = [
        {"attempt": "admin:ws:1", "job": 1, "source": "portal"},
        {"attempt": "admin:ws:2", "job": 2, "source": "portal"},
    ]
    with pytest.raises(AdmissionDenied) as denied:
        strict.reserve_batch(items, role="admin", workspace="ws", account="admin", model="m", allow_partial=False)
    assert denied.value.reason_code == "GLOBAL_CONCURRENCY_LIMIT"
    assert strict.protection_snapshot()["global"]["active_slots"] == 0

    # Partial admission under global_max_concurrent=1 admits exactly 1 item and defers the rest.
    admitted, deferred, reason, duplicates = strict.reserve_batch(
        items, role="admin", workspace="ws", account="admin", model="m", allow_partial=True,
    )
    assert [i["job"] for i in admitted] == [1]
    assert [i["job"] for i in deferred] == [2]
    assert reason.reason_code == "GLOBAL_CONCURRENCY_LIMIT"
    assert duplicates == []
    assert strict.protection_snapshot()["global"]["active_slots"] == 1

    # Multi-item batch with allow_partial=False rolls back cleanly if item 2 is already a duplicate or exceeds budget.
    budget_tight = UsageLedger(
        tmp_path / "tight.sqlite",
        RuntimeSettings(
            live_inference=True, batch_enabled=True,
            global_daily_kobo=1200, admin_daily_kobo=1200, admin_reserve_kobo=700,
            global_max_concurrent=3, admin_max_concurrent=3,
        ),
        lambda: now,
    )
    with pytest.raises(AdmissionDenied) as budget_denied:
        budget_tight.reserve_batch(items, role="admin", workspace="ws", account="admin", model="m", allow_partial=False)
    assert budget_denied.value.reason_code == "ADMIN_DAILY_BUDGET_LIMIT"
    assert budget_tight.protection_snapshot()["global"]["active_slots"] == 0
    assert budget_tight.protection_snapshot()["global"]["outstanding_reservations_minor"] == 0


# ---------------------------------------------------------------------------
# 3. Financial boundaries, over-reservation settlement, and WAT rollover
# ---------------------------------------------------------------------------

def test_exact_daily_and_monthly_boundaries_and_actual_exceeding_reservation(tmp_path):
    now = [wat(2026, 12, 9, 10, 0, 0)]
    settings = RuntimeSettings(
        live_inference=True,
        global_daily_kobo=2100,
        global_monthly_kobo=2800,
        admin_daily_kobo=2100,
        admin_monthly_kobo=2800,
        admin_reserve_kobo=700,
    )
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now[0])

    # Reserve ₦7 (700), settle actual ₦12 (1200) -> exceeds reservation, reduces remaining immediately to ₦9 (900).
    ledger.reserve(attempt="admin:ws:1", workspace="ws", account="a", job=1, model="m", source="portal", mode="direct")
    ledger.record_response("admin:ws:1", {"request_id": "r1", "cost_ngn": "12.00"})
    snap = ledger.protection_snapshot()
    assert snap["global"]["outstanding_reservations_minor"] == 0
    assert snap["global"]["daily_reported_minor"] == 1200
    assert snap["global"]["daily_remaining_minor"] == 900

    # Second item needs ₦7 (1200 + 700 = 1900 <= 2100) -> admitted; settle at ₦2.00 -> daily reported = 1400 (exact 700 left).
    ledger.reserve(attempt="admin:ws:2", workspace="ws", account="a", job=2, model="m", source="portal", mode="direct")
    ledger.record_response("admin:ws:2", {"request_id": "r2", "cost_ngn": "2.00"})
    assert ledger.protection_snapshot()["global"]["daily_remaining_minor"] == 700

    # Exact boundary: 1400 + 700 == 2100 -> allowed!
    ledger.reserve(attempt="admin:ws:3", workspace="ws", account="a", job=3, model="m", source="portal", mode="direct")
    ledger.record_response("admin:ws:3", {"request_id": "r3", "cost_ngn": "7.01"})

    # 1 kobo over daily limit (2101 + 700 > 2100) -> denied.
    with pytest.raises(AdmissionDenied) as denied:
        ledger.reserve(attempt="admin:ws:4", workspace="ws", account="a", job=4, model="m", source="portal", mode="direct")
    assert denied.value.reason_code == "ADMIN_DAILY_BUDGET_LIMIT"

    # Next WAT day: daily resets, monthly has 2800 - 2101 = 699 remaining (< 700 reservation -> denied by monthly!).
    now[0] = wat(2026, 12, 10, 0, 0, 1)
    with pytest.raises(AdmissionDenied) as monthly_denied:
        ledger.reserve(attempt="admin:ws:4", workspace="ws", account="a", job=4, model="m", source="portal", mode="direct")
    assert monthly_denied.value.reason_code == "ADMIN_MONTHLY_BUDGET_LIMIT"

    # Next WAT month: monthly resets -> admitted cleanly!
    now[0] = wat(2027, 1, 1, 0, 0, 1)
    ledger.reserve(attempt="admin:ws:4", workspace="ws", account="a", job=4, model="m", source="portal", mode="direct")


def test_workspace_vs_global_allowance_exhaustion_both_directions(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    # Case A: Reviewer workspace exhausted (₦35) while global (₦100) and admin (₦50) remain available.
    ledger = UsageLedger(tmp_path / "case_a.sqlite", RuntimeSettings(live_inference=True), lambda: now)
    for i in range(1, 5):
        ledger.reserve(attempt=f"rev:ws-r:{i}", workspace="ws-r", account="r", job=i, model="m", source="portal", mode="direct")
        ledger.record_response(f"rev:ws-r:{i}", {"request_id": f"rr-{i}", "cost_ngn": "8.00"})
    # 4 * 800 = 3200 kobo spent; remaining reviewer daily = 300 < 700 -> reviewer blocked by workspace budget.
    with pytest.raises(AdmissionDenied) as rev_denied:
        ledger.reserve(attempt="rev:ws-r:5", workspace="ws-r", account="r", job=5, model="m", source="portal", mode="direct")
    assert rev_denied.value.reason_code == "REVIEWER_DAILY_BUDGET_LIMIT"
    assert rev_denied.value.scope == "workspace"
    # Admin can still proceed under global ₦100!
    ledger.reserve(attempt="admin:ws-a:1", workspace="ws-a", account="a", job=1, model="m", source="portal", mode="direct")

    # Case B: Global exhausted while reviewer workspace still has full ₦35 allowance.
    tight = UsageLedger(
        tmp_path / "case_b.sqlite",
        RuntimeSettings(
            live_inference=True,
            global_daily_kobo=2000,
            global_monthly_kobo=10000,
            admin_daily_kobo=5000,
            demo_daily_kobo=3500,
        ),
        lambda: now,
    )
    tight.reserve(attempt="admin:ws-a:1", workspace="ws-a", account="a", job=1, model="m", source="portal", mode="direct")
    tight.record_response("admin:ws-a:1", {"request_id": "ga-1", "cost_ngn": "14.00"})
    # Global has 600 kobo remaining (< 700), reviewer workspace has 3500 remaining -> global block!
    with pytest.raises(AdmissionDenied) as glob_denied:
        tight.reserve(attempt="rev:ws-r:1", workspace="ws-r", account="r", job=1, model="m", source="portal", mode="direct")
    assert glob_denied.value.reason_code == "GLOBAL_DAILY_BUDGET_LIMIT"
    assert glob_denied.value.scope == "global"
    # Sanitized for reviewer must hide global budget details!
    pub = glob_denied.value.public_for("reviewer")
    assert pub["code"] == "PLATFORM_CAPACITY"
    assert pub["message"] == PLATFORM_CAPACITY_MESSAGE
    assert glob_denied.value.trace_code_for("reviewer") == "PLATFORM_CAPACITY"
    assert glob_denied.value.trace_code_for("admin") == "GLOBAL_BUDGET_LIMIT"


def test_wat_day_and_month_rollover_preserves_unresolved_commitments_and_historical_attribution(tmp_path):
    # 2026-12-31 23:59:59 WAT
    now = [wat(2026, 12, 31, 23, 59, 59)]
    settings = RuntimeSettings(
        live_inference=True, batch_enabled=True,
        global_daily_kobo=1400, global_monthly_kobo=1400,
        global_max_concurrent=2, admin_max_concurrent=2,
        admin_daily_kobo=1400, admin_monthly_kobo=1400, admin_reserve_kobo=700,
    )
    ledger = UsageLedger(tmp_path / "rollover.sqlite", settings, lambda: now[0])
    # Item 1 settled on Dec 31 (₦5.00), Item 2 reserved on Dec 31 (₦7.00, pending batch).
    ledger.reserve(attempt="admin:ws:1", workspace="ws", account="a", job=1, model="m", source="portal", mode="direct")
    ledger.record_response("admin:ws:1", {"request_id": "dec-1", "cost_ngn": "5.00"})
    ledger.reserve(attempt="admin:ws:2", workspace="ws", account="a", job=2, model="m", source="portal", mode="batch")

    # Cross into 2027-01-01 00:00:00 WAT (both day AND month rollover!).
    now[0] = wat(2027, 1, 1, 0, 0, 0)
    snap = ledger.protection_snapshot()
    assert snap["day"] == "2027-01-01"
    assert snap["month"] == "2027-01"
    # Settled Dec 31 charge does not count in Jan 1 daily or monthly reported,
    # BUT pending Dec 31 reservation STILL holds ₦7 and 1 active slot across rollover!
    assert snap["global"]["daily_reported_minor"] == 0
    assert snap["global"]["monthly_reported_minor"] == 0
    assert snap["global"]["outstanding_reservations_minor"] == 700
    assert snap["global"]["daily_committed_minor"] == 700
    assert snap["global"]["monthly_committed_minor"] == 700
    assert snap["global"]["active_slots"] == 1

    # Settle Item 2 on Jan 1 at ₦0.87 (batch).
    ledger.record_response("admin:ws:2", {"request_id": "dec-2", "cost_ngn": "0.87"}, batch_id="batch-dec")
    after = ledger.protection_snapshot()
    # Reservation released; charge stays attributed to original submission WAT day 2026-12-31.
    assert after["global"]["outstanding_reservations_minor"] == 0
    assert after["global"]["active_slots"] == 0
    assert after["global"]["daily_reported_minor"] == 0
    assert after["global"]["monthly_reported_minor"] == 0
    assert ledger.expenditure(period="all")["totals"]["reported_minor"] == 587
    # Dec 31 query finds both Dec 31 attempts accurately.
    from datetime import date
    dec_exp = ledger.expenditure(start_date=date(2026, 12, 31), end_date=date(2026, 12, 31))
    assert dec_exp["totals"]["reported_minor"] == 587


# ---------------------------------------------------------------------------
# 4. Settlement, failure, pre-execution rejection, and restart recovery
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status_code", [400, 401, 402, 403, 422, 429])
def test_post_dispatch_http_4xx_and_429_fail_closed_and_retain_uncertain_hold(tmp_path, status_code):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, batch_enabled=True)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    engine = ProcessingEngine(jobs, lambda: now)
    job, _ = engine.receive("portal", f"rej-{status_code}", "1", PDF)
    fence = jobs.claim(job, "worker", now, 60)

    def reject(request):
        return httpx.Response(status_code, json={"error": {"message": f"HTTP {status_code}"}})

    with httpx.Client(transport=httpx.MockTransport(reject)) as http:
        admission = ReviewerAdmission(ledger, f"portal:ws:{job}", "ws", "rev@example.test", "portal", role="reviewer")
        outcome = engine.submit(job, "worker", fence, PDF, bridge_for(http), admission=admission)

    # Post-dispatch HTTP 4xx/429 without verified zero-billing proof MUST fail closed:
    # job quarantined (no blind auto-retry) AND ledger retains uncertain hold & slot across restart!
    assert outcome["quarantined"] is True
    assert "rejected_before_billing" not in outcome
    assert jobs.trace_summary(job)["state"] == "uncertain"
    snap = ledger.protection_snapshot()
    assert snap["global"]["active_slots"] == 1
    assert snap["global"]["uncertain_slots"] == 1
    assert snap["global"]["uncertain_commitments_minor"] == 700
    ledger.recover_workspace("ws", jobs, role="reviewer")
    assert ledger.protection_snapshot()["global"]["uncertain_slots"] == 1


def test_local_pre_dispatch_rejection_releases_reservation_and_billed_http_error_settles_cost(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    engine = ProcessingEngine(jobs, lambda: now)

    # Case 1: Proven local pre-dispatch rejection (zero HTTP request sent) releases reservation safely.
    j1, _ = engine.receive("portal", "pre-dispatch", "1", PDF)
    f1 = jobs.claim(j1, "worker", now, 60)
    http_calls = []

    class PreDispatchRejectBridge:
        model = "gemini-3.5-flash-lite"

        def complete(self, document, media_type):
            raise BridgeError("unsupported_or_empty_document")

    adm1 = ReviewerAdmission(ledger, f"portal:ws:{j1}", "ws", "rev@example.test", "portal", role="reviewer")
    out1 = engine.submit(j1, "worker", f1, PDF, PreDispatchRejectBridge(), admission=adm1)
    assert out1["quarantined"] is True
    assert out1["rejected_before_billing"] is True
    assert http_calls == []
    assert ledger.protection_snapshot()["global"]["active_slots"] == 0
    assert ledger.protection_snapshot()["evidence"]["released_attempts"] == 1

    # Case 2: Post-dispatch HTTP error WITH explicit provider cost_ngn settles reported charge & quarantines job.
    j2, _ = engine.receive("portal", "billed-422", "1", PDF + b" ")
    f2 = jobs.claim(j2, "worker", now, 60)

    def billed_422(request):
        return httpx.Response(422, json={
            "id": "req-billed-err",
            "model": "gemini-3.5-flash-lite",
            "usage": {"prompt_tokens": 200, "completion_tokens": 0, "total_tokens": 200},
            "wekoya": {"cost": "0.15", "currency": "NGN"},
        })

    with httpx.Client(transport=httpx.MockTransport(billed_422)) as http:
        adm2 = ReviewerAdmission(ledger, f"portal:ws:{j2}", "ws", "rev@example.test", "portal", role="reviewer")
        out2 = engine.submit(j2, "worker", f2, PDF + b" ", bridge_for(http), admission=adm2)
    assert out2["quarantined"] is True
    assert jobs.trace_summary(j2)["state"] == "uncertain"
    snap2 = ledger.protection_snapshot()
    assert snap2["global"]["active_slots"] == 0
    assert snap2["global"]["daily_reported_minor"] == 15


def test_uncertain_network_timeout_retains_hold_and_never_auto_resubmits(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    engine = ProcessingEngine(jobs, lambda: now)
    job, _ = engine.receive("portal", "timeout-1", "1", PDF)
    fence = jobs.claim(job, "worker", now, 60)

    def timeout(request):
        raise httpx.ReadTimeout("simulated network timeout", request=request)

    with httpx.Client(transport=httpx.MockTransport(timeout)) as http:
        admission = ReviewerAdmission(ledger, f"portal:ws:{job}", "ws", "rev@example.test", "portal", role="reviewer")
        outcome = engine.submit(job, "worker", fence, PDF, bridge_for(http), admission=admission)

    assert outcome["quarantined"] is True
    assert jobs.trace_summary(job)["state"] == "uncertain"
    snap = ledger.protection_snapshot()
    assert snap["global"]["active_slots"] == 1
    assert snap["global"]["uncertain_slots"] == 1
    assert snap["global"]["uncertain_commitments_minor"] == 700
    # Recovery after restart MUST preserve uncertain hold and never release it!
    ledger.recover_workspace("ws", jobs, role="reviewer")
    assert ledger.protection_snapshot()["global"]["uncertain_slots"] == 1


def test_worker_restart_recovery_for_both_admin_and_reviewer_workspaces(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, global_max_concurrent=4, admin_max_concurrent=2, max_concurrent=2)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    admin_jobs = InvoiceJobRepository(tmp_path / "admin-jobs.sqlite")
    rev_jobs = InvoiceJobRepository(tmp_path / "rev-jobs.sqlite")

    # Pre-intent crash (job remains 'queued') in both workspaces -> must release reservations.
    a1, _ = admin_jobs.register_document("portal", "a1", "1", PDF)
    r1, _ = rev_jobs.register_document("portal", "r1", "1", PDF)
    # Post-intent crash (job transitioned to 'submitting' then expired -> 'uncertain') -> must hold as uncertain.
    a2, _ = admin_jobs.register_document("portal", "a2", "1", PDF + b" ")
    r2, _ = rev_jobs.register_document("portal", "r2", "1", PDF + b" ")

    ledger.reserve(attempt=f"admin:ws-a:{a1}", workspace="ws-a", account="a", job=a1, model="m", source="portal", mode="direct", role="admin")
    ledger.reserve(attempt=f"admin:ws-a:{a2}", workspace="ws-a", account="a", job=a2, model="m", source="portal", mode="direct", role="admin")
    ledger.reserve(attempt=f"portal:ws-r:{r1}", workspace="ws-r", account="r", job=r1, model="m", source="portal", mode="direct", role="reviewer")
    ledger.reserve(attempt=f"portal:ws-r:{r2}", workspace="ws-r", account="r", job=r2, model="m", source="portal", mode="direct", role="reviewer")

    for repo, jid in ((admin_jobs, a2), (rev_jobs, r2)):
        f = repo.claim(jid, "dead-worker", now, 5)
        repo.start_submission(jid, "dead-worker", f, now)
        repo.recover_expired(now + 10)
        assert repo.trace_summary(jid)["state"] == "uncertain"

    ledger.recover_workspace("ws-a", admin_jobs, role="admin")
    ledger.recover_workspace("ws-r", rev_jobs, role="reviewer")

    snap = ledger.protection_snapshot()
    assert snap["global"]["reserved_slots"] == 0
    assert snap["global"]["uncertain_slots"] == 2
    assert snap["global"]["active_slots"] == 2
    assert snap["evidence"]["released_attempts"] == 2


def test_crash_between_extraction_persistence_and_settlement_recovers_idempotently(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = portal_settings(live_inference=True)
    root = tmp_path / "portal"
    app = create_portal(root, settings=settings, clock=lambda: now)
    rev_acct = [a for a in app.state.accounts.workspaces() if a["role"] == "reviewer"][0]
    ws_dir = root / rev_acct["workspace"]
    ws_dir.mkdir(parents=True, exist_ok=True)
    jobs = InvoiceJobRepository(ws_dir / "jobs.sqlite")
    j1, _ = jobs.register_document("portal", "crash-settle", "1", PDF, filename="crash.pdf")
    attempt = f"portal:{rev_acct['workspace']}:{j1}"
    app.state.usage.reserve(
        attempt=attempt, workspace=rev_acct["workspace"], account=rev_acct["email"],
        job=j1, model="gemini-3.5-flash-lite", source="portal", mode="direct", role="reviewer",
    )
    fence = jobs.claim(j1, "dead-worker", now, 60)
    assert jobs.start_submission(j1, "dead-worker", fence, now)
    # Persist extraction & receipt, then simulate crash BEFORE usage.record_response() executes!
    receipt = {
        "request_id": "req-crash-after-reply",
        "model": "gemini-3.5-flash-lite",
        "cost_ngn": "1.75",
        "latency_ms": 2200,
        "usage": {"prompt_tokens": 800, "completion_tokens": 340, "total_tokens": 1140},
        "extraction": VALID_EXTRACTION,
    }
    assert jobs.record_extraction(
        j1, "dead-worker", fence, now, VALID_EXTRACTION,
        request_id="req-crash-after-reply", cost_ngn="1.75",
        outcome={"receipt": receipt, "decision": {"folder": "03_Processed", "reason_codes": []},
                 "billing_attempt": attempt, "completed_at": now},
    )
    # Before recovery: ledger still holds 'reserved' slot and ₦7 reservation.
    assert app.state.usage.protection_snapshot()["global"]["reserved_slots"] == 1
    # Restart worker recovery twice -> settles ₦1.75 exactly once, releases slot, routes job!
    queue = PortalQueue(root, settings, lambda: now)
    queue.recover()
    queue.recover()
    assert jobs.trace_summary(j1)["state"] == "routed"
    snap = app.state.usage.protection_snapshot()
    assert snap["global"]["active_slots"] == 0
    assert snap["global"]["daily_reported_minor"] == 175


@pytest.mark.parametrize("status_code", [400, 401, 402, 403, 422, 429])
def test_native_batch_post_http_4xx_and_429_fail_closed_preserving_uncertain_holds(tmp_path, status_code):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, batch_enabled=True)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    j1, _ = jobs.register_document("portal", f"b-{status_code}", "1", PDF)
    account = {"workspace": "ws-a", "email": "admin@example.test", "role": "admin"}

    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(status_code, json={"error": "rejected"}))) as http:
        batches = NativeBatches(tmp_path / "batches.sqlite", bridge_for(http), ledger, lambda: now)
        assert batches.submit(account, jobs, [(j1, PDF)]) is None
        # Restarted poll must NEVER release or resubmit uncertain post-POST batch failure!
        assert batches.poll({"ws-a": jobs}) == 0

    assert jobs.trace_summary(j1)["state"] == "uncertain"
    assert "rejected_before_billing" not in jobs.processing_outcome(j1)
    snap = ledger.protection_snapshot()
    assert snap["global"]["active_slots"] == 1
    assert snap["global"]["uncertain_slots"] == 1
    assert snap["global"]["uncertain_commitments_minor"] == 700


def test_native_batch_pre_post_intent_crash_releases_claimed_and_holds_submitting(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, batch_enabled=True, global_max_concurrent=2, admin_max_concurrent=2)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")

    # Simulate worker crash during 'intent': j2 is still 'claimed' (pre-POST -> release), j3 already entered 'submitting' (post-intent -> hold uncertain).
    j2, _ = jobs.register_document("portal", "b2", "1", PDF + b" ")
    j3, _ = jobs.register_document("portal", "b3", "1", PDF + b"  ")
    f2 = jobs.claim(j2, "local-crash", now, 60)
    f3 = jobs.claim(j3, "local-crash", now, 60)
    assert jobs.start_submission(j3, "local-crash", f3, now)
    ledger.reserve(attempt=f"admin:ws-a:{j2}", workspace="ws-a", account="admin@example.test", job=j2,
                   model="gemini-3.5-flash-lite", source="portal", mode="batch", role="admin")
    ledger.reserve(attempt=f"admin:ws-a:{j3}", workspace="ws-a", account="admin@example.test", job=j3,
                   model="gemini-3.5-flash-lite", source="portal", mode="batch", role="admin")
    saved = {
        str(j2): {"fence": f2, "attempt": f"admin:ws-a:{j2}"},
        str(j3): {"fence": f3, "attempt": f"admin:ws-a:{j3}"},
    }
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={}))) as http:
        batches = NativeBatches(tmp_path / "batches.sqlite", bridge_for(http), ledger, lambda: now)
        with batches.connect() as db, db:
            db.execute(
                "INSERT INTO native_batches(local_id,remote_id,workspace,account,role,state,jobs_json) VALUES (?,?,?,?,?,?,?)",
                ("local-crash", None, "ws-a", "admin@example.test", "admin", "intent", json.dumps(saved)),
            )
        batches.poll({"ws-a": jobs})
    assert jobs.trace_summary(j2)["state"] == "queued"
    assert jobs.trace_summary(j3)["state"] == "uncertain"
    snap = ledger.protection_snapshot()
    assert snap["global"]["reserved_slots"] == 0
    assert snap["global"]["uncertain_slots"] == 1
    assert snap["evidence"]["released_attempts"] == 1


def test_in_place_startup_migration_preserves_pre_safeguard_ledger_and_jobs_rows(tmp_path):
    import sqlite3
    now = wat(2026, 12, 10, 10, 0, 0)
    usage_path = tmp_path / "usage.sqlite"
    jobs_path = tmp_path / "jobs.sqlite"

    # Build a pre-f83c8b6 production-shaped usage.sqlite (NO settled_at column, NO usage_attempts_admission index).
    with sqlite3.connect(usage_path) as db:
        db.executescript("""
            CREATE TABLE demo_control (id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER NOT NULL CHECK(paused IN (0,1)));
            INSERT INTO demo_control VALUES (1, 0);
            CREATE TABLE usage_attempts (
                attempt TEXT PRIMARY KEY, workspace TEXT NOT NULL, account TEXT NOT NULL, job INTEGER NOT NULL,
                model TEXT NOT NULL, source TEXT NOT NULL, mode TEXT NOT NULL CHECK(mode IN ('direct','batch')),
                day TEXT NOT NULL, created_at INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('reserved','uncertain','reported','reconciled','released','unpriced')),
                estimate INTEGER NOT NULL, reported INTEGER, reconciled INTEGER,
                request_id TEXT UNIQUE, batch_id TEXT,
                input_tokens INTEGER, output_tokens INTEGER, total_tokens INTEGER, latency_ms INTEGER,
                role TEXT NOT NULL DEFAULT 'reviewer', response_model TEXT, estimated_cost INTEGER
            );
            CREATE UNIQUE INDEX live_invoice_attempt ON usage_attempts(workspace,job) WHERE state!='released';
            CREATE TABLE batch_charge_audit (
                batch_id TEXT PRIMARY KEY, attempt TEXT NOT NULL UNIQUE REFERENCES usage_attempts(attempt),
                request_id TEXT NOT NULL, reported_minor INTEGER NOT NULL, recorded_at INTEGER NOT NULL,
                source TEXT NOT NULL CHECK(source IN ('batch_status','historical_batch_status'))
            );
        """)
        # Seed historical reported (₦5.50 admin + ₦3.20 reviewer = ₦8.70), 1 reserved (₦7), 1 uncertain (₦7), 1 unpriced.
        db.execute(
            "INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,reported,request_id,total_tokens,role) "
            "VALUES ('admin:ws-a:1','ws-a','admin@example.test',1,'gemini-3.5-flash-lite','drive','direct','2026-12-10',?,'reported',700,550,'req-h1',4490,'admin')",
            (now,),
        )
        db.execute(
            "INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,reported,request_id,total_tokens,role) "
            "VALUES ('portal:ws-r:1','ws-r','rev@example.test',1,'gemini-3.5-flash-lite','portal','direct','2026-12-10',?,'reported',700,320,'req-h2',2249,'reviewer')",
            (now,),
        )
        db.execute(
            "INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,role) "
            "VALUES ('admin:ws-a:2','ws-a','admin@example.test',2,'gemini-3.5-flash-lite','portal','direct','2026-12-10',?,'reserved',700,'admin')",
            (now,),
        )
        db.execute(
            "INSERT INTO usage_attempts(attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,role) "
            "VALUES ('portal:ws-r:2','ws-r','rev@example.test',2,'gemini-3.5-flash-lite','portal','direct','2026-12-10',?,'uncertain',700,'reviewer')",
            (now,),
        )

    # Open with new UsageLedger twice (idempotent additive migration) -> all 4 rows preserved verbatim!
    settings = RuntimeSettings(live_inference=True, batch_enabled=True)
    ledger = UsageLedger(usage_path, settings, lambda: now)
    ledger = UsageLedger(usage_path, settings, lambda: now)
    with ledger.connect() as db:
        cols = {row["name"] for row in db.execute("PRAGMA table_info(usage_attempts)")}
        indexes = {row["name"] for row in db.execute("PRAGMA index_list(usage_attempts)")}
        assert "settled_at" in cols
        assert "usage_attempts_admission" in indexes
    snap = ledger.protection_snapshot()
    assert snap["global"]["daily_reported_minor"] == 870
    assert snap["global"]["outstanding_reservations_minor"] == 700
    assert snap["global"]["uncertain_commitments_minor"] == 700
    assert snap["global"]["active_slots"] == 2
    assert ledger.expenditure()["totals"]["total_tokens"] == 6739

    # Also verify pre-f83c8b6 jobs.sqlite migrates job_deferrals cleanly without touching existing jobs.
    repo = InvoiceJobRepository(jobs_path)
    j_existing, _ = repo.register_document("portal", "pre-mig", "1", PDF)
    with sqlite3.connect(jobs_path) as db:
        db.execute("DROP TABLE job_deferrals")
    migrated = InvoiceJobRepository(jobs_path)
    assert migrated.trace_summary(j_existing)["state"] == "queued"
    assert migrated.deferral(j_existing) is None



def test_concurrent_repeated_settlement_is_idempotent_with_zero_double_counting(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, batch_enabled=True)
    db_path = tmp_path / "usage.sqlite"
    ledger = UsageLedger(db_path, settings, lambda: now)
    ledger.reserve(attempt="admin:ws:1", workspace="ws", account="a", job=1, model="gemini-3.5-flash-lite",
                   source="portal", mode="direct", role="admin")
    receipt = {
        "request_id": "req-idem-1",
        "model": "gemini-3.5-flash-lite",
        "cost_ngn": "1.65",
        "latency_ms": 2100,
        "usage": {"prompt_tokens": 800, "completion_tokens": 300, "total_tokens": 1100},
    }
    barrier = threading.Barrier(4)

    def settle(_):
        local = UsageLedger(db_path, settings, lambda: now)
        barrier.wait(timeout=5)
        local.record_response("admin:ws:1", receipt)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(settle, range(4)))

    totals = ledger.expenditure()["totals"]
    assert totals["known_requests"] == 1
    assert totals["reported_minor"] == 165
    assert totals["total_tokens"] == 1100


# ---------------------------------------------------------------------------
# 5. Exhaustion behavior, non-billable availability, deferred anti-spam, & resume
# ---------------------------------------------------------------------------

def test_budget_exhaustion_defers_without_spam_preserves_discovery_and_resumes(tmp_path):
    now = [wat(2026, 12, 9, 10, 0, 0)]
    settings = portal_settings(
        global_daily_kobo=1000,
        global_monthly_kobo=10000,
        admin_daily_kobo=1000,
        demo_daily_kobo=1000,
        admin_reserve_kobo=700,
        demo_reserve_kobo=700,
    )
    root = tmp_path / "portal"
    app = create_portal(root, settings=settings, clock=lambda: now[0])

    # Exhaust global daily budget (spend ₦5, remaining ₦5 < ₦7 reservation).
    app.state.usage.reserve(
        attempt="admin:seed:99", workspace="seed", account=settings.admin_email,
        job=99, model="gemini-3.5-flash-lite", source="drive", mode="direct", role="admin",
    )
    app.state.usage.record_response("admin:seed:99", {"request_id": "seed-exhaust", "cost_ngn": "5.00"})

    # Reviewer can still upload, trigger duplicate detection, view PDF, and read state when budget is exhausted!
    headers = {"origin": LOCAL_ORIGIN}
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        csrf = login(client, settings.demo_email, settings.demo_password)
        up1 = client.post(
            "/portal/upload",
            headers={**headers, "x-csrf-token": csrf},
            data={"authorized": "yes", "mode": "direct"},
            files=[("files", ("invoice.pdf", PDF, "application/pdf"))],
        )
        assert up1.status_code == 200
        doc_id = up1.json()["queued"][0]["execution"]
        assert up1.json()["queued"][0]["new_job"] is True

        # Duplicate upload still works with zero inference!
        up2 = client.post(
            "/portal/upload",
            headers={**headers, "x-csrf-token": csrf},
            data={"authorized": "yes", "mode": "direct"},
            files=[("files", ("invoice-copy.pdf", PDF, "application/pdf"))],
        )
        assert up2.status_code == 200
        assert up2.json()["queued"][0]["new_job"] is False
        assert up2.json()["queued"][0]["existing"]["document_id"] == doc_id
        assert client.get(f"/portal/documents/{doc_id}/pdf").status_code == 200

    # Mock Bridge that records calls.
    calls = []

    def provider(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={
            "id": "cmp-resumed",
            "model": "gemini-3.5-flash-lite",
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(VALID_EXTRACTION)}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700},
            "wekoya": {"cost": "1.50", "currency": "NGN"},
        })

    queue = PortalQueue(root, settings, lambda: now[0])
    with httpx.Client(transport=httpx.MockTransport(provider)) as http:
        bridge = bridge_for(http)
        # Poll 5 consecutive times while exhausted -> 0 Bridge calls, job stays 'queued', only ONE 'deferred' event!
        for _ in range(5):
            assert queue.process(bridge) == 0
        assert calls == []

        reviewer_acct = [a for a in queue.accounts.workspaces() if a["role"] == "reviewer"][0]
        rev_jobs = InvoiceJobRepository(root / reviewer_acct["workspace"] / "jobs.sqlite")
        assert rev_jobs.trace_summary(1)["state"] == "queued"
        deferred_events = [e for e in rev_jobs.events(job=1) if e["stage"] == "deferred"]
        assert len(deferred_events) == 1
        assert deferred_events[0]["code"] == "PLATFORM_CAPACITY"

        # Check plain-language deterministic interpretation makes 0 Bridge calls and explains deferral.
        summary = rev_jobs.trace_summary(1)
        interp = interpret_invoice(
            None, summary["state"], summary["mode"],
            deferral={"code": "PLATFORM_CAPACITY", "scope": "global", "message": PLATFORM_CAPACITY_MESSAGE},
        )
        assert interp["status"] == "Processing deferred"
        assert "platform processing capacity" in interp["summary"].lower()
        assert calls == []

        # Next WAT day: allowance resets -> deferred invoice automatically resumes and completes!
        now[0] = wat(2026, 12, 10, 0, 5, 0)
        assert queue.process(bridge) == 1
        assert len(calls) == 1
        assert rev_jobs.trace_summary(1)["state"] == "routed"
        assert rev_jobs.deferral(1) is None


def test_drive_worker_routes_already_extracted_job_during_budget_exhaustion_and_defers_queued_without_drive_churn(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(
        live_inference=True,
        global_daily_kobo=1000, global_monthly_kobo=10000,
        admin_daily_kobo=1000, admin_monthly_kobo=10000, admin_reserve_kobo=700,
    )
    usage = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    usage.reserve(attempt="admin:ws:99", workspace="ws", account="admin", job=99, model="m", source="drive", mode="direct")
    usage.record_response("admin:ws:99", {"request_id": "exhaust-drive", "cost_ngn": "5.00"})

    state_path = tmp_path / "drive.json"
    journal = DriveState(state_path, "root")
    with journal.locked() as state:
        state["folders"] = {
            "01_Incoming_Invoices": "in-id",
            "02_Processing": "proc-id",
            "03_Processed": "processed-id",
            "04_Human_Review": "review-id",
            "05_Failed": "failed-id",
            "06_Logs_and_Reports": "logs-id",
        }
        journal.save()

    parents = {"file-queued": ["in-id"], "file-extracted": ["proc-id"]}
    payloads = {"file-queued": PDF, "file-extracted": PDF + b" "}

    drive = Mock()
    drive.root_id = "root"
    drive.metadata.side_effect = lambda fid: {
        "id": fid, "name": f"{fid}.pdf", "mimeType": "application/pdf",
        "parents": parents[fid], "modifiedTime": "rev1", "size": str(len(payloads[fid])),
    }
    drive.download.side_effect = lambda fid: payloads[fid]
    def do_move(fid, src, dst):
        parents[fid] = [dst]
        return {"id": fid, "parents": [dst]}
    drive.move.side_effect = do_move

    import hashlib
    hashes = {hashlib.sha256(PDF).hexdigest(), hashlib.sha256(PDF + b" ").hexdigest()}
    worker = DemoRun(
        drive, state_path=state_path, clock=lambda: now, hashes=hashes,
        usage=usage, admin_account="admin", admin_workspace="ws",
    )
    jobs = worker.jobs
    # Job 1 is still queued (needs Bridge -> must be deferred without Drive download/move churn).
    j_queued, _ = jobs.register_document("drive", "file-queued", "rev1", PDF, filename="q.pdf")
    jobs.bind_demo_file(j_queued, "file-queued", "q.pdf")
    # Job 2 is already extracted (no Bridge needed -> must route cleanly despite exhausted budget!).
    j_extracted, _ = jobs.register_document("drive", "file-extracted", "rev1", PDF + b" ", filename="e.pdf")
    jobs.bind_demo_file(j_extracted, "file-extracted", "e.pdf")
    fence = jobs.claim(j_extracted, "w", now, 60)
    jobs.start_submission(j_extracted, "w", fence, now)
    jobs.record_extraction(
        j_extracted, "w", fence, now, VALID_EXTRACTION,
        outcome={"extraction": VALID_EXTRACTION, "decision": {"folder": "03_Processed", "reason_codes": [], "status": "processed"}},
    )

    bridge = Mock()
    bridge.model = "gemini-3.5-flash-lite"
    # Run drain twice: Job 2 routes cleanly, Job 1 stays queued with 1 deferral event and 0 Drive downloads for file-queued!
    assert worker.drain(bridge) == 0
    assert worker.drain(bridge) == 0
    assert bridge.complete.call_count == 0
    downloaded_ids = [call.args[0] for call in drive.download.call_args_list]
    assert "file-queued" not in downloaded_ids
    assert jobs.trace_summary(j_extracted)["state"] == "routed"
    assert jobs.trace_summary(j_queued)["state"] == "queued"
    assert jobs.deferral(j_queued)["code"] == "ADMIN_DAILY_BUDGET_LIMIT"
    assert len([e for e in jobs.events(job=j_queued) if e["stage"] == "deferred"]) == 1


def test_manual_triggers_cannot_bypass_global_safeguards(tmp_path, monkeypatch):
    monkeypatch.setenv("MANUAL_TRIGGER_ENABLED", "true")
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = portal_settings(
        global_daily_kobo=1000, global_monthly_kobo=10000,
        admin_daily_kobo=1000, demo_daily_kobo=1000,
        admin_reserve_kobo=700, demo_reserve_kobo=700,
    )
    root = tmp_path / "portal"
    app = create_portal(root, settings=settings, clock=lambda: now)
    # Write a fresh private worker heartbeat so manual triggers are accepted into the durable queue.
    (root / "worker-status.json").write_text(json.dumps({
        "heartbeat": now,
        "fresh_seconds": 300,
        "ready": True,
        "manual_enabled": True,
        "operations": {
            "portal": {"enabled": True},
            "batch_submit": {"enabled": True},
        },
        "tasks": {"portal": {"status": "ok"}},
    }), encoding="utf-8")
    # Occupy global budget so neither admin nor reviewer can pass admission.
    app.state.usage.reserve(
        attempt="admin:seed:1", workspace="seed", account=settings.admin_email,
        job=1, model="m", source="portal", mode="direct", role="admin",
    )
    app.state.usage.record_response("admin:seed:1", {"request_id": "seed-manual", "cost_ngn": "5.00"})

    headers = {"origin": LOCAL_ORIGIN}
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        rev_csrf = login(client, settings.demo_email, settings.demo_password)
        client.post(
            "/portal/upload", headers={**headers, "x-csrf-token": rev_csrf},
            data={"authorized": "yes", "mode": "direct"},
            files=[("files", ("rev.pdf", PDF, "application/pdf"))],
        )
        # Reviewer clicks Process Now
        res = client.post("/portal/process-now", headers={**headers, "x-csrf-token": rev_csrf}, json={})
        assert res.status_code == 202

        # Admin uploads batch invoice and triggers batch_submit
        adm_csrf = login(client, settings.admin_email, settings.admin_password)
        client.post(
            "/portal/upload", headers={**headers, "x-csrf-token": adm_csrf},
            data={"authorized": "yes", "mode": "batch"},
            files=[("files", ("adm.pdf", PDF + b" ", "application/pdf"))],
        )
        res_batch = client.post(
            "/portal/admin/operations/batch_submit",
            headers={**headers, "x-csrf-token": adm_csrf},
            json={},
        )
        assert res_batch.status_code == 202

    # Execute worker on both direct queue and native batch queue -> zero Wekoya calls!
    calls = []
    def blocked_provider(request):
        calls.append(request.url.path)
        raise AssertionError("Bridge must not be called when global budget is exhausted")

    with httpx.Client(transport=httpx.MockTransport(blocked_provider)) as http:
        bridge = bridge_for(http)
        queue = PortalQueue(root, settings, lambda: now)
        assert queue.process(bridge) == 0
        batches = NativeBatches(root / "native-batches.sqlite", bridge, queue.usage, lambda: now)
        for account, repo in queue.jobs():
            if account["role"] == "admin":
                docs = [(r["job_id"], repo.portal_pdf(r["document_id"]))
                        for r in repo.portal_documents() if r["mode"] == "batch" and r["state"] == "queued"]
                assert docs
                assert batches.submit(account, repo, docs) is None
    assert calls == []


# ---------------------------------------------------------------------------
# 6. Security, role isolation, and API payloads
# ---------------------------------------------------------------------------

def test_reviewer_isolation_and_admin_expenditure_protection_api(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = portal_settings(
        global_daily_kobo=2000,
        global_monthly_kobo=20000,
        admin_daily_kobo=5000,
        admin_monthly_kobo=50000,
        demo_daily_kobo=3500,
        demo_monthly_kobo=35000,
    )
    root = tmp_path / "portal"
    app = create_portal(root, settings=settings, clock=lambda: now)

    # Admin spends ₦14.00 (1400 kobo) -> global remaining is ₦6.00 (< ₦7 reservation),
    # while reviewer's own workspace still has ₦0 spent / ₦35.00 remaining.
    app.state.usage.reserve(
        attempt="admin:ws-a:1", workspace="ws-a", account=settings.admin_email,
        job=1, model="gemini-3.5-flash-lite", source="drive", mode="direct", role="admin",
    )
    app.state.usage.record_response("admin:ws-a:1", {"request_id": "adm-priv-1", "cost_ngn": "14.00"})

    headers = {"origin": LOCAL_ORIGIN}
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        # Anonymous blocked
        assert client.get("/portal/admin/usage").status_code == 401
        assert client.get("/portal/admin/operations").status_code == 401

        # Reviewer login: upload an invoice and run worker once so deferral is recorded.
        rev_csrf = login(client, settings.demo_email, settings.demo_password)
        up = client.post(
            "/portal/upload", headers={**headers, "x-csrf-token": rev_csrf},
            data={"authorized": "yes", "mode": "direct"},
            files=[("files", ("rev-isolated.pdf", PDF, "application/pdf"))],
        )
        doc_id = up.json()["queued"][0]["execution"]
        PortalQueue(root, settings, lambda: now).process(Mock(model="gemini-3.5-flash-lite"))

        # Reviewer cannot reach admin endpoints
        assert client.get("/portal/admin/usage").status_code == 403
        assert client.get("/portal/admin/wekoya-account").status_code == 403
        assert client.get("/portal/admin/operations").status_code == 403

        # Reviewer state exposes ONLY own workspace budget (₦35 daily / ₦350 monthly), NEVER admin ₦14 or global ₦20!
        state = client.get("/portal/state").json()
        usage = state["usage"]
        assert usage["daily_budget_minor"] == 3500
        assert usage["monthly_budget_minor"] == 35000
        assert usage["daily_reported_minor"] == 0
        assert usage["daily_remaining_minor"] == 3500  # Strictly workspace-scoped, NOT min(3500, 600)!
        assert usage["monthly_remaining_minor"] == 35000
        assert usage["deferred_jobs"] == 1
        assert usage["deferral"]["code"] == "PLATFORM_CAPACITY"
        assert "1400" not in json.dumps(state)
        assert "GLOBAL_DAILY_BUDGET_LIMIT" not in json.dumps(state)
        assert "wallet" not in json.dumps(state).lower()

        # Reviewer document detail shows sanitized deferral & plain-language interpretation
        detail = client.get(f"/portal/documents/{doc_id}").json()
        assert detail["deferral"]["code"] == "PLATFORM_CAPACITY"
        assert detail["interpretation"]["status"] == "Processing deferred"
        assert "GLOBAL_DAILY_BUDGET_LIMIT" not in json.dumps(detail)

        # Admin login: /portal/admin/usage exposes complete Expenditure Protection breakdown without 'wallet' substring!
        login(client, settings.admin_email, settings.admin_password)
        admin_usage = client.get("/portal/admin/usage")
        assert admin_usage.status_code == 200
        assert "wallet" not in admin_usage.text.lower()
        protection = admin_usage.json()["protection"]
        assert protection["concurrency_unit"] == "invoice_inference_item"
        assert protection["global"]["daily_limit_minor"] == 2000
        assert protection["global"]["daily_reported_minor"] == 1400
        assert protection["global"]["daily_remaining_minor"] == 600
        assert protection["roles"]["admin"]["daily_limit_minor"] == 5000
        assert protection["roles"]["admin"]["effective_daily_remaining_minor"] == 600
        assert protection["roles"]["reviewer"]["daily_limit_minor"] == 3500
        assert protection["roles"]["reviewer"]["effective_daily_remaining_minor"] == 600
        assert protection["deferred"]["total"] == 1
        assert protection["deferred"]["reviewer"] == 1
        assert protection["deferred"]["by_reason"]["GLOBAL_DAILY_BUDGET_LIMIT"] == 1

        # Operations endpoint exposes global concurrency slots
        ops = client.get("/portal/admin/operations").json()
        assert ops["global_active_jobs"] == 0
        assert ops["global_max_concurrent"] == 1
        assert ops["synthetic_policy"] == settings.synthetic_policy
        portal_html = client.get("/portal").text
        assert 'data.synthetic_policy==="review"' in portal_html
        assert "Synthetic or demonstration invoices identified by the active document safety policy" in portal_html


def test_malformed_extraction_with_billing_evidence_settles_actual_charge_and_routes_failed(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    engine = ProcessingEngine(jobs, lambda: now)
    job, _ = engine.receive("portal", "malformed-1", "1", PDF)
    fence = jobs.claim(job, "worker", now, 60)

    def malformed_reply(request):
        return httpx.Response(200, json={
            "id": "cmp-bad-json",
            "model": "gemini-3.5-flash-lite",
            "choices": [{"finish_reason": "stop", "message": {"content": "not-json-at-all"}}],
            "usage": {"prompt_tokens": 410, "completion_tokens": 90, "total_tokens": 500},
            "wekoya": {"cost": "1.35", "currency": "NGN"},
        })

    with httpx.Client(transport=httpx.MockTransport(malformed_reply)) as http:
        admission = ReviewerAdmission(ledger, f"portal:ws:{job}", "ws", "rev@example.test", "portal", role="reviewer")
        result = engine.submit(job, "worker", fence, PDF, bridge_for(http), admission=admission)

    assert result["decision"]["folder"] == "05_Failed"
    assert "INVALID_AI_RESPONSE" in result["decision"]["reason_codes"]
    snap = ledger.protection_snapshot()
    assert snap["global"]["active_slots"] == 0
    assert snap["global"]["outstanding_reservations_minor"] == 0
    assert snap["global"]["daily_reported_minor"] == 135


def test_pending_native_batch_blocks_cross_role_until_settled_and_unpriced_releases_slot_keeping_commitment(tmp_path):
    now = wat(2026, 12, 9, 10, 0, 0)
    settings = RuntimeSettings(live_inference=True, batch_enabled=True, global_max_concurrent=1)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: now)
    admin_jobs = InvoiceJobRepository(tmp_path / "admin-jobs.sqlite")
    j1, _ = admin_jobs.register_document("portal", "b-pending", "1", PDF)
    admin_acct = {"workspace": "ws-a", "email": "admin@example.test", "role": "admin"}
    batch_state = {"status": "in_progress"}

    def provider(request):
        if request.method == "POST":
            return httpx.Response(200, json={"id": "batch_live_1"})
        if request.url.path.endswith("/results"):
            item = {
                "custom_id": str(j1),
                "response": {
                    "status_code": 200,
                    "request_id": "req-b-1",
                    "body": {
                        "model": "gemini-3.5-flash-lite",
                        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(VALID_EXTRACTION)}}],
                        "usage": {"prompt_tokens": 600, "completion_tokens": 250, "total_tokens": 850},
                        "wekoya": {"cost": None, "currency": "NGN"},
                    },
                },
            }
            return httpx.Response(200, text=json.dumps(item))
        return httpx.Response(200, json={
            "id": "batch_live_1",
            "status": batch_state["status"],
            "request_counts": {"total": 1, "completed": 1 if batch_state["status"] == "completed" else 0, "failed": 0},
            "cost": {"amount": 0.87, "currency": "NGN"} if batch_state["status"] == "completed" else None,
        })

    with httpx.Client(transport=httpx.MockTransport(provider)) as http:
        batches = NativeBatches(tmp_path / "batches.sqlite", bridge_for(http), ledger, lambda: now)
        assert batches.submit(admin_acct, admin_jobs, [(j1, PDF)]) == "batch_live_1"
        # While batch is pending, reviewer is blocked by GLOBAL_CONCURRENCY_LIMIT and global holds ₦7.
        with pytest.raises(AdmissionDenied) as blocked:
            ledger.reserve(
                attempt="portal:ws-r:1", workspace="ws-r", account="rev@example.test",
                job=1, model="gemini-3.5-flash-lite", source="portal", mode="direct", role="reviewer",
            )
        assert blocked.value.reason_code == "GLOBAL_CONCURRENCY_LIMIT"
        assert ledger.protection_snapshot()["global"]["outstanding_reservations_minor"] == 700
        assert batches.poll({"ws-a": admin_jobs}) == 0

        # Batch completes -> settles ₦0.87 via batch_status audit, releases slot -> reviewer now admitted!
        batch_state["status"] = "completed"
        assert batches.poll({"ws-a": admin_jobs}) == 1
        snap = ledger.protection_snapshot()
        assert snap["global"]["active_slots"] == 0
        assert snap["global"]["daily_reported_minor"] == 87
        assert snap["evidence"]["batch_audit_records"] == 1
        ledger.reserve(
            attempt="portal:ws-r:1", workspace="ws-r", account="rev@example.test",
            job=1, model="gemini-3.5-flash-lite", source="portal", mode="direct", role="reviewer",
        )

    # Unpriced multi-item batch: after completion, slots release while unresolved financial commitments remain!
    multi_settings = RuntimeSettings(
        live_inference=True, batch_enabled=True, global_max_concurrent=2, admin_max_concurrent=2,
    )
    m_ledger = UsageLedger(tmp_path / "multi-usage.sqlite", multi_settings, lambda: now)
    m_jobs = InvoiceJobRepository(tmp_path / "multi-jobs.sqlite")
    m1, _ = m_jobs.register_document("portal", "m1", "1", PDF)
    m2, _ = m_jobs.register_document("portal", "m2", "1", PDF + b" ")

    def multi_provider(request):
        if request.method == "POST":
            return httpx.Response(200, json={"id": "batch_multi_unpriced"})
        if request.url.path.endswith("/results"):
            lines = [
                json.dumps({
                    "custom_id": str(jid),
                    "response": {
                        "status_code": 200,
                        "request_id": f"req-m-{jid}",
                        "body": {
                            "model": "gemini-3.5-flash-lite",
                            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(VALID_EXTRACTION)}}],
                            "usage": {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700},
                            "wekoya": {"cost": None, "currency": "NGN"},
                        },
                    },
                })
                for jid in (m1, m2)
            ]
            return httpx.Response(200, text="\n".join(lines))
        return httpx.Response(200, json={
            "id": "batch_multi_unpriced",
            "status": "completed",
            "request_counts": {"total": 2, "completed": 2, "failed": 0},
            "cost": {"amount": 1.74, "currency": "NGN"},
        })

    with httpx.Client(transport=httpx.MockTransport(multi_provider)) as http:
        m_batches = NativeBatches(tmp_path / "multi-batches.sqlite", bridge_for(http), m_ledger, lambda: now)
        assert m_batches.submit(admin_acct, m_jobs, [(m1, PDF), (m2, PDF + b" ")]) == "batch_multi_unpriced"
        assert m_ledger.protection_snapshot()["global"]["active_slots"] == 2
        assert m_batches.poll({"ws-a": m_jobs}) == 1
        after = m_ledger.protection_snapshot()
        assert after["global"]["active_slots"] == 0
        assert after["global"]["unpriced_count"] == 2
        assert after["global"]["unresolved_commitments_minor"] == 1400
        assert after["global"]["daily_committed_minor"] == 1400

