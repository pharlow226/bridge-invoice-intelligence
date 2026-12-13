"""Mocked safety coverage for the operator-only Stage 9C.2A direct runner."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Barrier

import httpx
import pytest

from app.bridge_client import BridgeClient
from app.invoice_contract import CATEGORIES, PROMPT_V2
from app.job_repository import InvoiceJobRepository
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import AdmissionDenied, UsageLedger
from app.v3_compatibility import (
    DIRECT_STAGE,
    FIXTURE_SHA256,
    MODEL,
    MAX_SPEND_NGN,
    DirectCompatibilityRunner,
)

ROOT = Path(__file__).resolve().parents[1]
PDF = (ROOT / "evaluation/practice/documents/invoice-016.pdf").read_bytes()
EXTRACTION_V3 = json.loads((ROOT / "evaluation/practice/expected_answers/invoice-016.json").read_text())
EXTRACTION_V3.update({
    "contract_version": 3,
    "category": "IT and Software",
    "tax_components": [
        {"name": "VAT", "rate": "7.5%", "taxable_base": "107000.00", "amount": "8025.00",
         "treatment": "exclusive", "evidence": "VAT 7.5%"},
        {"name": "Levy", "rate": "2%", "taxable_base": "107000.00", "amount": "2140.00",
         "treatment": "exclusive", "evidence": "Levy 2%"},
    ],
    "tax_status": "explicit",
    "purchase_order_number": None,
    "payment_reference": None,
    "document_classification_evidence": ["SYNTHETIC TEST DOCUMENT", "NOT PAYABLE"],
})
NOW = datetime.fromtimestamp(1_797_003_600, timezone.utc).isoformat().replace("+00:00", "Z")


def ledger(path, clock=lambda: 1_797_000_000):
    return UsageLedger(path, RuntimeSettings(), clock)


def master_bridge(client):
    return BridgeClient(client=client, api_key="master-test-key", base_url="https://bridge.example/v1",
                        model=MODEL, prompt=PROMPT_V2 + json.dumps(CATEGORIES))


def provider_handler(*, guest_fields=None, chat_exception=None):
    calls = []
    fields = guest_fields or {
        "max_spend": 10, "currency": "NGN", "uses": ["chat"], "models": [MODEL], "max_requests": 1,
    }

    def handle(request):
        calls.append(request)
        if request.url.path.endswith("/guest-keys") and request.method == "POST":
            assert request.headers["authorization"] == "Bearer master-test-key"
            requested = json.loads(request.content)
            assert requested["max_spend"] == 10
            assert requested["max_requests"] == 1
            assert requested["models"] == [MODEL]
            return httpx.Response(201, json={
                "object": "guest_key", "id": "guest-123", "key": "wk_guest_secret",
                **fields, "expires_at": NOW,
            })
        if request.url.path.endswith("/chat/completions"):
            assert request.headers["authorization"] == "Bearer wk_guest_secret"
            if chat_exception:
                raise chat_exception
            body = json.loads(request.content)
            assert body["model"] == MODEL
            assert body["max_tokens"] == 1500
            assert "contract_version (integer 3)" in body["messages"][0]["content"]
            return httpx.Response(200, headers={"X-Bridge-Cost": "4.25", "x-request-id": "req-v3-direct"}, json={
                "model": MODEL,
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(EXTRACTION_V3)}}],
                "usage": {"prompt_tokens": 900, "completion_tokens": 240, "total_tokens": 1140},
            })
        if request.url.path.endswith("/guest-keys/guest-123/revoke"):
            assert request.headers["authorization"] == "Bearer master-test-key"
            return httpx.Response(200, json={"revoked": True})
        raise AssertionError(f"Unexpected request: {request.method} {request.url.path}")

    return handle, calls


def runner(tmp_path, handle, *, fixture_path=None):
    client = httpx.Client(transport=httpx.MockTransport(handle), trust_env=False)
    return DirectCompatibilityRunner(
        root=tmp_path / "worker", usage=ledger(tmp_path / "usage.sqlite"), master_bridge=master_bridge(client),
        admin_email="operator@example.test", clock=lambda: 1_797_000_000,
        fixture_path=fixture_path or ROOT / "evaluation/practice/documents/invoice-016.pdf",
        http_client_factory=lambda **_: httpx.Client(transport=httpx.MockTransport(handle), trust_env=False),
    )


def test_direct_runner_uses_guest_cap_v3_and_existing_ledger(tmp_path):
    handle, calls = provider_handler()
    run = runner(tmp_path, handle).run()

    assert run["state"] == "completed"
    assert run["compatible"] is True
    assert run["fixture_sha256"] == FIXTURE_SHA256
    assert run["request_id"] == "req-v3-direct"
    assert run["key_revoked"] is True
    assert [request.url.path.rsplit("/", 1)[-1] for request in calls] == ["guest-keys", "completions", "revoke"]
    record = ledger(tmp_path / "usage.sqlite").compatibility_run(run["run_id"])
    assert record["state"] == "completed" and record["gate_active"] == 0
    attempt = ledger(tmp_path / "usage.sqlite").compatibility_attempt_state(run["run_id"])
    assert attempt["state"] == "reported" and attempt["reported"] == 425


def test_direct_runner_is_one_shot_and_does_not_duplicate_after_completion(tmp_path):
    handle, calls = provider_handler()
    first = runner(tmp_path, handle)
    first.run()

    with pytest.raises(RuntimeError, match="already active or completed"):
        runner(tmp_path, handle).run()
    assert sum(request.url.path.endswith("/chat/completions") for request in calls) == 1


def test_guest_key_configuration_mismatch_fails_before_inference(tmp_path):
    handle, calls = provider_handler(guest_fields={
        "max_spend": 11, "currency": "NGN", "uses": ["chat"], "models": [MODEL], "max_requests": 1,
    })
    with pytest.raises(RuntimeError, match="guest key restrictions"):
        runner(tmp_path, handle).run()
    assert not any(request.url.path.endswith("/chat/completions") for request in calls)
    record = ledger(tmp_path / "usage.sqlite").compatibility_run_for_stage(DIRECT_STAGE)
    assert record["gate_active"] == 0 and record["state"] == "failed"


def test_wrong_fixture_hash_is_rejected_without_gate_or_provider_call(tmp_path):
    changed = tmp_path / "modified.pdf"
    changed.write_bytes(PDF + b"changed")
    handle, calls = provider_handler()
    with pytest.raises(RuntimeError, match="approved synthetic fixture"):
        runner(tmp_path, handle, fixture_path=changed).run()
    assert calls == []
    assert ledger(tmp_path / "usage.sqlite").compatibility_run_for_stage(DIRECT_STAGE) is None


def test_uncertain_submission_keeps_global_gate_and_duplicate_run_blocked(tmp_path):
    handle, calls = provider_handler(chat_exception=httpx.ReadTimeout("uncertain"))
    with pytest.raises(RuntimeError, match="uncertain"):
        runner(tmp_path, handle).run()
    record = ledger(tmp_path / "usage.sqlite").compatibility_run_for_stage(DIRECT_STAGE)
    assert record["state"] == "uncertain" and record["gate_active"] == 1
    with pytest.raises(AdmissionDenied) as blocked:
        ledger(tmp_path / "usage.sqlite").check_admission(
            workspace="ordinary", role="admin", mode="direct",
        )
    assert blocked.value.code == "COMPATIBILITY_RUN_ACTIVE"
    recovery = runner(tmp_path, handle).recover("latest")
    assert recovery == {"run_id": record["run_id"], "state": "uncertain", "gate_active": True}
    with pytest.raises(RuntimeError, match="already active or completed"):
        runner(tmp_path, handle).run()
    assert sum(request.url.path.endswith("/chat/completions") for request in calls) == 1


def test_atomic_gate_races_normal_admission(tmp_path):
    usage = ledger(tmp_path / "usage.sqlite")
    barrier = Barrier(2)

    def acquire_gate():
        barrier.wait()
        try:
            return usage.begin_compatibility_run(
                run_id="test-run", stage=DIRECT_STAGE, workspace="test-compat", account="operator",
                fixture_id="invoice-016", fixture_sha256=FIXTURE_SHA256, prompt_version="v3",
                model=MODEL, reservation_minor=1000,
            )
        except AdmissionDenied:
            return "blocked"

    def ordinary_admission():
        barrier.wait()
        try:
            usage.reserve(attempt="admin:ordinary:1", workspace="ordinary", account="admin", job=1,
                          model=MODEL, source="portal", mode="direct", role="admin")
            return "reserved"
        except AdmissionDenied:
            return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(acquire_gate), pool.submit(ordinary_admission)]
        values = [item.result() for item in results]
    assert values.count("blocked") == 1
    assert set(values) in ({"test-run", "blocked"}, {"reserved", "blocked"})


def test_gate_blocks_direct_and_native_batch_admission_and_survives_reopen(tmp_path):
    path = tmp_path / "usage.sqlite"
    usage = ledger(path)
    usage.begin_compatibility_run(
        run_id="gate-run", stage=DIRECT_STAGE, workspace="compat", account="operator",
        fixture_id="invoice-016", fixture_sha256=FIXTURE_SHA256, prompt_version="v3",
        model=MODEL, reservation_minor=1000,
    )
    usage = ledger(path)
    for mode in ("direct", "batch"):
        with pytest.raises(AdmissionDenied) as blocked:
            usage.check_admission(workspace="ordinary", role="admin", mode=mode)
        assert blocked.value.code == "COMPATIBILITY_RUN_ACTIVE"
    with pytest.raises(AdmissionDenied):
        usage.reserve_batch([{"job": 1, "attempt": "batch-run", "source": "portal"}], role="admin",
                            workspace="ordinary", account="admin", model=MODEL)


def test_recovery_releases_only_pre_dispatch_or_settled_run_and_holds_uncertain(tmp_path):
    handle, _ = provider_handler()
    compat = runner(tmp_path, handle)
    usage = ledger(tmp_path / "usage.sqlite")
    run_id, job, attempt, workspace = "recovery-run", 1, "compat:recovery-run:direct", "compat-recovery"
    usage.begin_compatibility_run(
        run_id=run_id, stage=DIRECT_STAGE, workspace=workspace, account="operator",
        fixture_id="invoice-016", fixture_sha256=FIXTURE_SHA256, prompt_version="v3", model=MODEL,
        reservation_minor=1000,
    )
    usage.bind_compatibility_job(run_id, job_id=job, attempt=attempt)
    usage.reserve(attempt=attempt, workspace=workspace, account="operator", job=job, model=MODEL,
                  source="portal", mode="direct", role="admin", gate_id=run_id,
                  compatibility_run_id=run_id, reservation_kobo=MAX_SPEND_NGN * 100)
    assert compat.recover(run_id)["state"] == "failed"  # No job DB or submission intent exists.
    assert ledger(tmp_path / "usage.sqlite").compatibility_run(run_id)["gate_active"] == 0


def test_restart_recovery_settles_persisted_provider_receipt_without_resubmission(tmp_path):
    handle, calls = provider_handler()
    compat = runner(tmp_path, handle)
    usage = ledger(tmp_path / "usage.sqlite")
    run_id, workspace, attempt = "persisted-receipt-run", "persisted-receipt-workspace", "compat:persisted:direct"
    usage.begin_compatibility_run(
        run_id=run_id, stage=DIRECT_STAGE, workspace=workspace, account="operator",
        fixture_id="invoice-016", fixture_sha256=FIXTURE_SHA256, prompt_version="v3", model=MODEL,
        reservation_minor=MAX_SPEND_NGN * 100,
    )
    run_path = tmp_path / "worker" / "compatibility-runs" / run_id
    run_path.mkdir(parents=True)
    jobs = InvoiceJobRepository(run_path / "jobs.sqlite")
    job_id, created = jobs.register_document(
        "portal", f"stage9c-direct:{run_id}", FIXTURE_SHA256, PDF,
        filename="synthetic-invoice-016.pdf", mode="direct",
    )
    assert created
    usage.bind_compatibility_job(run_id, job_id=job_id, attempt=attempt)
    usage.reserve(attempt=attempt, workspace=workspace, account="operator", job=job_id, model=MODEL,
                  source="portal", mode="direct", role="admin", gate_id=run_id,
                  compatibility_run_id=run_id, reservation_kobo=MAX_SPEND_NGN * 100)
    owner = "crashed-operator"
    fence = jobs.claim(job_id, owner, 1_797_000_000, 300)
    assert fence is not None
    assert jobs.start_submission(job_id, owner, fence, 1_797_000_000, digest=FIXTURE_SHA256)
    receipt = {
        "extraction": EXTRACTION_V3,
        "request_id": "req-persisted-before-ledger",
        "cost_ngn": "4.25",
        "usage": {"prompt_tokens": 900, "completion_tokens": 240, "total_tokens": 1140},
        "latency_ms": 640,
        "model": MODEL,
    }
    assert jobs.record_extraction(job_id, owner, fence, 1_797_000_000, EXTRACTION_V3,
                                  request_id=receipt["request_id"], cost_ngn=receipt["cost_ngn"],
                                  outcome={"receipt": receipt, "decision": {"folder": "04_Human_Review"}})

    recovered = compat.recover(run_id)

    assert recovered == {"run_id": run_id, "state": "completed", "gate_active": False}
    assert ledger(tmp_path / "usage.sqlite").compatibility_attempt_state(run_id)["reported"] == 425
    assert not any(request.url.path.endswith("/chat/completions") for request in calls)
    assert ledger(tmp_path / "usage.sqlite").compatibility_run(run_id)["request_id"] == receipt["request_id"]


def test_no_portal_operator_action_exposes_compatibility_runner():
    from app.operator_requests import ACTIONS

    assert "v3_compatibility" not in ACTIONS
    assert "compatibility" not in " ".join(ACTIONS.values()).casefold()

