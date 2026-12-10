import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from app.bridge_client import BridgeClient
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches, single_item_charge
from app.portal import LOCAL_ORIGIN, create_portal
from app.provider_account import ProviderAccount, account_snapshot
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import UsageLedger


PDF = b"%PDF-1.4\n%%EOF"
ADMIN = {"workspace": "workspace-a", "email": "admin@example.test", "role": "admin"}


def adapter(transport):
    return BridgeClient(client=transport, api_key="synthetic-private-key", base_url="https://bridge.example/v1",
                        model="gemini-3.5-flash-lite", prompt="extract")


def completion(*, item_cost=None):
    return {"id": "completion-id", "model": "gemini-3.5-flash-lite",
            "choices": [{"finish_reason": "stop", "message": {"content": "malformed extraction"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 6, "total_tokens": 18},
            "wekoya": {"cost": item_cost, "currency": "NGN"}}


@pytest.mark.parametrize("scenario", ["single", "multiple", "item-priced", "failed-item", "historical"])
def test_batch_status_attribution_and_restart(tmp_path, monkeypatch, scenario):
    settings = RuntimeSettings(batch_enabled=True, admin_max_concurrent=2, global_max_concurrent=2)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: 100)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    documents = [PDF, PDF + b" "] if scenario == "multiple" else [PDF]
    candidates = [(jobs.register_document("portal", str(i), "1", pdf)[0], pdf)
                  for i, pdf in enumerate(documents)]
    calls = []
    status_charge = None if scenario == "historical" else 0.87

    def provider(request):
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "batch_fixture"})
        if request.url.path.endswith("/results"):
            items = [{"custom_id": str(job), "response": {
                "status_code": 502 if scenario == "failed-item" else 200,
                "request_id": f"provider-{job}",
                "body": completion(item_cost="1.23" if scenario in {"item-priced", "failed-item"} else None),
            }} for job, _ in candidates]
            return httpx.Response(200, text="\n".join(map(json.dumps, items)))
        count = len(candidates)
        return httpx.Response(200, json={"id": "batch_fixture", "status": "completed",
            "request_counts": {"total": count, "completed": count, "failed": 0},
            "cost": {"amount": status_charge, "currency": "NGN"}})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        def worker():
            return NativeBatches(tmp_path / "native.sqlite", adapter(client), ledger, lambda: 100)

        assert worker().submit(ADMIN, jobs, candidates) == "batch_fixture"
        if scenario == "single":
            with monkeypatch.context() as patch:
                def interrupt(**kwargs):
                    raise RuntimeError("worker interrupted after receipt persistence")
                patch.setattr(ledger, "settle_batch_charge", interrupt)
                with pytest.raises(RuntimeError):
                    worker().poll({ADMIN["workspace"]: jobs})
                assert ledger.expenditure()["totals"]["priced_documents"] == 0
        assert worker().poll({ADMIN["workspace"]: jobs}) == 1
        assert worker().poll({ADMIN["workspace"]: jobs}) == 0
        job = candidates[0][0]
        original = jobs.processing_outcome(job)
        assert original["receipt"]["usage"]["total_tokens"] == 18
        assert original["receipt"]["request_id"] == f"provider-{job}"
        assert "INVALID_AI_RESPONSE" in original["decision"]["reason_codes"]
        if scenario == "historical":
            status_charge = 0.87
            evidence = dict(workspace=ADMIN["workspace"], job=job, batch_id="batch_fixture",
                            request_id=f"provider-{job}", expected_minor=87)
            assert worker().reconcile_historical(jobs, **evidence)
            assert ledger.expenditure()["totals"]["priced_documents"] == 0
            with pytest.raises(ValueError):
                worker().reconcile_historical(jobs, **{**evidence, "expected_minor": 88}, apply=True)
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda _: worker().reconcile_historical(jobs, **evidence, apply=True), range(4)))
            assert results.count(True) == 1 and results.count(False) == 3
            assert jobs.processing_outcome(job) == original
        totals = ledger.expenditure()["totals"]
        assert totals["known_requests"] == len(candidates)
        assert totals["total_tokens"] == 18 * len(candidates)
        assert totals["priced_documents"] == (0 if scenario == "multiple" else 1)
        assert totals["reported_minor"] == {"multiple": 0, "item-priced": 123, "failed-item": 123}.get(scenario, 87)
        with ledger.connect() as db:
            audit = db.execute("SELECT recorded_at,source FROM batch_charge_audit").fetchall()
        source = "historical_batch_status" if scenario == "historical" else "batch_status"
        assert [tuple(row) for row in audit] == ([] if scenario in {"multiple", "item-priced", "failed-item"} else [(100, source)])
    assert calls.count("POST") == 1


def test_malformed_direct_response_keeps_reply_billing(tmp_path):
    settings = RuntimeSettings(live_inference=True)
    ledger = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: 100)
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    job, _ = jobs.register_document("portal", "synthetic", "1", PDF)
    fence = jobs.claim(job, "owner", 100, 60)
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(
            200, json=completion(item_cost="1.22"), headers={"x-request-id": "reply-id"}))) as client:
        outcome = ProcessingEngine(jobs, lambda: 100).submit(job, "owner", fence, PDF, adapter(client),
            admission=ReviewerAdmission(ledger, "one", "workspace", "reviewer@example.test", "portal"))
    assert outcome["receipt"]["request_id"] == "reply-id"
    assert outcome["receipt"]["usage"]["total_tokens"] == 18
    assert ledger.expenditure()["totals"]["reported_minor"] == 122


def test_batch_charge_requires_matching_final_status():
    status = {"id": "batch_fixture", "status": "completed",
              "request_counts": {"total": 1, "completed": 1, "failed": 0},
              "cost": {"amount": 0, "currency": "NGN"}}
    assert single_item_charge(status, "batch_fixture") == 0
    assert single_item_charge(status, "wrong-batch") is None
    assert single_item_charge({**status, "status": "failed"}, "batch_fixture") is None
    assert single_item_charge({**status, "cost": {"amount": 0, "currency": "USD"}}, "batch_fixture") is None
    assert single_item_charge({**status, "cost": {"amount": "NaN", "currency": "NGN"}}, "batch_fixture") is None


def test_account_snapshot_is_private_bounded_and_cached(tmp_path):
    now = [1796814000]
    calls = []
    failure = None
    def provider(request):
        calls.append(request.url.path)
        assert request.method == "GET"
        assert request.headers["authorization"] == "Bearer synthetic-private-key"
        if failure == "timeout":
            raise httpx.ReadTimeout("private provider error")
        if failure == "status":
            return httpx.Response(503, json={"detail": "provider-private"})
        if request.url.path.endswith("/wallet"):
            return httpx.Response(200, json={"currency": "NGN", "wallet": {"spendable_minor": "54321"},
                                            "funding_accounts": ["private account detail"]})
        return httpx.Response(200, json={"currency": "NGN", "excluded_other_currency": 0,
            "range": {"from": "2026-11-09T10:00:00Z", "to": "2026-12-09T10:00:00Z", "timezone": "UTC"},
            "totals": {"requests": 5, "charged_minor": "321"}})
    with httpx.Client(transport=httpx.MockTransport(provider)) as http:
        monitor = ProviderAccount(tmp_path, adapter(http), lambda: now[0])
        assert monitor.refresh() == 1
        assert monitor.refresh() == 0
        assert calls == ["/v1/wallet", "/v1/usage/summary"]
        original = account_snapshot(tmp_path, now[0])
        assert original["snapshot"]["spendable_minor"] == 54321
        assert original["snapshot"]["charged_minor"] == 321
        assert original["snapshot"]["requests"] == 5
        for delay, mode in ((900, "timeout"), (60, "status")):
            now[0] += delay
            failure = mode
            assert monitor.refresh() == 0
            failed = account_snapshot(tmp_path, now[0])
            assert failed["availability"] == "unavailable" and failed["snapshot"] == original["snapshot"]
            assert monitor.refresh() == 0
        now[0] += 1000
        assert account_snapshot(tmp_path, now[0])["freshness"] == "stale"
    app = create_portal(tmp_path, clock=lambda: now[0])
    with TestClient(app, base_url=LOCAL_ORIGIN) as client:
        route = "/portal/admin/wekoya-account"
        assert client.get(route).status_code == 401
        for role in ("reviewer", "admin"):
            email = role + "@example.test"
            password = "synthetic-long-passphrase"
            app.state.accounts.provision(email, password, role)
            assert client.post("/portal/login", headers={"Origin": LOCAL_ORIGIN},
                               json={"email": email, "password": password}).status_code == 204
            response = client.get(route)
            if role == "admin":
                assert response.json()["snapshot"] == original["snapshot"]
                assert response.headers["Cache-Control"] == "no-store"
            else:
                assert response.status_code == 403
                assert "54321" not in client.get("/portal/analytics/overview").text
                assert "54321" not in client.get("/portal/analytics/expenditure").text
            assert "synthetic-private-key" not in response.text
            assert "private account detail" not in response.text
