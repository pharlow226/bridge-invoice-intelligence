"""Focused coverage for live source-backed discount evidence and scoped Admin demo routing."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from app.bridge_client import BridgeClient, BridgeResult
from app.financial_normalization import extract_verified_pdf_discount
from app.financial_validation import evaluate_financial_validation
from app.invoice_policy import PROCESSED, REVIEW, decide
from app.invoice_contract import PROMPT_V2
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import UsageLedger


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "evaluation/reliability_fixtures"


def fixture(name):
    payload = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return (FIXTURES / f"{name}.pdf").read_bytes(), payload["extraction"]


def verified_discount(pdf, extraction):
    parsed = extract_verified_pdf_discount(pdf, expected_currency=extraction.get("currency"))
    assert parsed is not None
    return {
        "source": "verified_pdf_text",
        "sha256": hashlib.sha256(pdf).hexdigest(),
        **parsed,
    }


def test_kestrel_source_evidence_repairs_rate_format_for_validation_without_mutating_extraction():
    pdf, extraction = fixture("percentage-discount-pretax")
    extraction["discounts"][0]["rate"] = "10"  # actual live V2 representation
    supplement = verified_discount(pdf, extraction)

    assert supplement["discounts"] == [{
        "description": "Trade Discount (10%)", "kind": "percentage", "rate": "10%",
        "amount": "10000.00", "application": "pre_tax",
    }]
    evaluated = evaluate_financial_validation(extraction, supplement=supplement, contract_version=2)
    assert evaluated["check_states"] == {
        "lines_match": "passed", "subtotal_matches": "passed", "discount_matches": "passed",
        "taxable_amount_matches": "passed", "tax_matches": "passed", "total_matches": "passed",
    }
    assert evaluated["normalized"]["discount_source"] == "verified_pdf_text"
    assert extraction["discounts"][0]["rate"] == "10"
    assert json.loads(json.dumps(extraction)) == extraction


def test_fixed_post_tax_discount_source_evidence_reconciles_solberg():
    pdf, extraction = fixture("post-tax-discount")
    supplement = verified_discount(pdf, extraction)
    evaluated = evaluate_financial_validation(extraction, supplement=supplement, contract_version=2)
    assert supplement["discounts"][0]["kind"] == "fixed"
    assert supplement["discounts"][0]["application"] == "post_tax"
    assert evaluated["check_states"] == {
        "lines_match": "passed", "subtotal_matches": "passed", "discount_matches": "passed",
        "taxable_amount_matches": "not_applicable", "tax_matches": "passed", "total_matches": "passed",
    }


def test_conflicting_model_amount_cannot_be_overridden_by_verified_discount():
    pdf, extraction = fixture("percentage-discount-pretax")
    extraction["discount_total"] = "12000.00"
    evaluation = evaluate_financial_validation(
        extraction, supplement=verified_discount(pdf, extraction), contract_version=2,
    )
    assert evaluation["discount_status"] == "ambiguous"
    assert evaluation["check_states"]["discount_matches"] == "uncheckable"
    assert evaluation["check_states"]["tax_matches"] == "uncheckable"
    assert any("conflict" in reason.casefold() for reason in evaluation["uncheckable_reasons"])


def test_allowlisted_admin_demo_only_bypasses_synthetic_policy():
    valid_pdf, valid_extraction = fixture("velmora-standard")
    denied_pdf, denied_extraction = fixture("not-payable-synthetic")
    mismatch_pdf, mismatch_extraction = fixture("orvellan-wrong-total")
    allowlist = {hashlib.sha256(valid_pdf).hexdigest()}
    from app.synthetic_demo import admin_synthetic_demo_authorization
    settings = RuntimeSettings(admin_demo_synthetic_sha256_allowlist=frozenset(allowlist))
    assert admin_synthetic_demo_authorization(settings, "admin", valid_pdf) == "admin_sha256_allowlist"
    assert admin_synthetic_demo_authorization(settings, "reviewer", valid_pdf) is None
    assert admin_synthetic_demo_authorization(settings, "admin", denied_pdf) is None
    assert RuntimeSettings.from_env({
        "ADMIN_DEMO_SYNTHETIC_SHA256_ALLOWLIST": ",".join(allowlist),
    }).admin_demo_synthetic_sha256_allowlist == frozenset(allowlist)
    assert RuntimeSettings().synthetic_policy == "review"
    default = decide(valid_extraction, document_bytes=valid_pdf)
    assert default["folder"] == REVIEW and "SYNTHETIC_DOCUMENT" in default["reason_codes"]
    assert decide(valid_extraction, document_bytes=valid_pdf,
                  synthetic_policy_override="allow_demo", trusted_demo_context=True,
                  synthetic_demo_authorization="admin_sha256_allowlist")["folder"] == PROCESSED
    denied = decide(denied_extraction, document_bytes=denied_pdf,
                    synthetic_policy_override="allow_demo", trusted_demo_context=True,
                    synthetic_demo_authorization="admin_sha256_allowlist")
    assert denied["folder"] == REVIEW and "NOT_PAYABLE_MARKING" in denied["reason_codes"]
    mismatch = decide(mismatch_extraction, document_bytes=mismatch_pdf,
                      synthetic_policy_override="allow_demo", trusted_demo_context=True,
                      synthetic_demo_authorization="admin_sha256_allowlist")
    assert mismatch["folder"] == REVIEW and "ARITHMETIC_MISMATCH" in mismatch["reason_codes"]
    assert denied["document_classification"] == "SYNTHETIC"



def test_admin_direct_processing_persists_discount_evidence_separately_and_is_idempotent(tmp_path):
    pdf, extraction = fixture("percentage-discount-pretax")
    extraction["discounts"][0]["rate"] = "10"
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    job, _ = jobs.register_document("gmail", "fixture-message-attachment", "1", pdf)
    fence = jobs.claim(job, "worker", 100, 300)
    usage = UsageLedger(tmp_path / "usage.sqlite", RuntimeSettings(live_inference=True), lambda: 100)
    from app.synthetic_demo import admin_synthetic_demo_authorization
    runtime = RuntimeSettings(admin_demo_synthetic_sha256_allowlist=frozenset({hashlib.sha256(pdf).hexdigest()}))
    authorization = admin_synthetic_demo_authorization(runtime, "admin", pdf)
    admission = ReviewerAdmission(
        usage, "admin:workspace:1:attempt", "workspace", "admin@example.test", "gmail",
        role="admin", synthetic_policy_override="allow_demo" if authorization else None,
        synthetic_demo_authorization=authorization,
    )

    class FixedBridge:
        model = "gemini-3.5-flash-lite"

        def complete(self, document, media_type, **kwargs):
            assert document == pdf and media_type == "application/pdf"
            return BridgeResult(extraction, 10, self.model, "req-direct", {
                "prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15,
            }, "1.00")

    outcome = ProcessingEngine(jobs, lambda: 101).submit(
        job, "worker", fence, pdf, FixedBridge(), admission=admission,
    )
    assert outcome["decision"]["folder"] == PROCESSED
    assert outcome["decision"]["synthetic_demo_authorization"] == "admin_sha256_allowlist"
    assert outcome["decision"]["document_classification"] == "SYNTHETIC"
    assert all(value == "passed" for value in outcome["decision"]["check_states"].values())
    assert outcome["receipt"]["extraction"] == extraction
    audit = next(row for row in jobs.events(job=job) if row["stage"] == "decision")
    assert audit["metadata"]["synthetic_demo_authorization"] == "admin_sha256_allowlist"
    supplement = jobs.latest_discount_supplement(job)
    assert supplement["sha256"] == hashlib.sha256(pdf).hexdigest()
    assert supplement["discounts"][0]["rate"] == "10%"
    from app.source_evidence import persist_verified_discount
    same = persist_verified_discount(jobs, job_id=job, workspace="workspace",
                                     sha256=hashlib.sha256(pdf).hexdigest(), document=pdf,
                                     extraction=extraction, recorded_at=101)
    assert same["id"] == supplement["id"]
    assert len([row for row in jobs.events(job=job) if row["stage"] == "bridge_start"]) == 1


def test_native_batch_receives_hash_authorization_and_source_discount_evidence(tmp_path):
    pdf, extraction = fixture("percentage-discount-pretax")
    extraction["discounts"][0]["rate"] = "10"
    digest = hashlib.sha256(pdf).hexdigest()
    jobs = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    job, _ = jobs.register_document("drive", "fixture-drive-id", "1", pdf, mode="batch")
    jobs.save_administrator_drive_original(job, pdf)
    usage = UsageLedger(tmp_path / "usage.sqlite", RuntimeSettings(live_inference=True, batch_enabled=True), lambda: 200)

    def provider(request):
        if request.method == "POST" and request.url.path.endswith("/batches"):
            return httpx.Response(200, json={"id": "discount-batch"})
        if request.method == "GET" and request.url.path.endswith("/batches/discount-batch"):
            return httpx.Response(200, json={"id": "discount-batch", "status": "completed",
                "request_counts": {"total": 1, "completed": 1, "failed": 0},
                "cost": {"currency": "NGN", "amount": "1.00"}})
        if request.method == "GET" and request.url.path.endswith("/batches/discount-batch/results"):
            body = {"id": "req-batch", "model": "gemini-3.5-flash-lite",
                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(extraction)}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
            return httpx.Response(200, text=json.dumps({"custom_id": str(job), "response": {
                "status_code": 200, "request_id": "req-batch", "body": body,
            }}) + "\n")
        raise AssertionError(f"Unexpected provider request {request.method} {request.url.path}")

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        bridge = BridgeClient(client=client, api_key="test-key", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt=PROMPT_V2)
        batches = NativeBatches(tmp_path / "batches.sqlite", bridge, usage, lambda: 200)
        account = {"workspace": "admin-ws", "email": "admin@example.test", "role": "admin",
                   "admin_demo_synthetic_sha256_allowlist": [digest]}
        assert batches.submit(account, jobs, [(job, pdf)]) == "discount-batch"
        assert batches.poll({"admin-ws": jobs}) == 1
    outcome = jobs.processing_outcome(job)
    assert outcome["decision"]["folder"] == PROCESSED
    assert outcome["decision"]["synthetic_demo_authorization"] == "admin_sha256_allowlist"
    assert outcome["decision"]["check_states"]["discount_matches"] == "passed"
    assert jobs.latest_discount_supplement(job)["sha256"] == digest
