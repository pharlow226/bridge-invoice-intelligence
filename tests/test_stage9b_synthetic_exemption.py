"""Stage 9B.2: synthetic classification, INVOICE_SYNTHETIC_POLICY and tax exemption routing."""

import pytest

from app.financial_normalization import classify_document
from app.financial_validation import evaluate_financial_validation
from app.invoice_policy import PROCESSED, REVIEW, decide, synthetic_policy
from tests.test_stage9b_multitax import base
from evaluation.reliability_fixtures.generate_fixtures import build_simple_pdf

SYNTH_PDF = "Supplier invoice\nSynthetic demonstration data\nSupplier: Rivermark Office Demo Ltd\nTotal: 53750.00"
PLAIN_PDF = "Invoice\nSupplier: Rivermark Office Demo Ltd\nSupplier tax ID: DEMO-TAX-005\nTotal: 53750.00"
NOT_PAYABLE_PDF = "SYNTHETIC FIXTURE - NOT PAYABLE\nZaveli Web Studio"
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
VERIFIED_SYNTHETIC_PDF = (ROOT / "evaluation/demo/clear-invoice.pdf").read_bytes()
VERIFIED_STANDARD_PDF = (ROOT / "evaluation/reliability_fixtures/velmora-standard.pdf").read_bytes()
VERIFIED_NOT_PAYABLE_PDF = (ROOT / "evaluation/reliability_fixtures/not-payable-synthetic.pdf").read_bytes()


def single_vat(**over):
    raw = base(tax_components=[], tax_rate="7.5%", subtotal="50000.00", tax="3750.00", total="53750.00",
               line_items=[{"description": "Folders", "quantity": "4", "unit_price": "12500.00", "amount": "50000.00"}])
    raw.update(over)
    return raw


def test_policy_defaults_and_validation(monkeypatch):
    from app.runtime_settings import RuntimeSettings
    monkeypatch.delenv("INVOICE_SYNTHETIC_POLICY", raising=False)
    assert synthetic_policy() == "review"
    assert RuntimeSettings.from_env({}).synthetic_policy == "review"
    assert RuntimeSettings.from_env({"INVOICE_SYNTHETIC_POLICY": "allow_demo"}).synthetic_policy == "allow_demo"
    assert RuntimeSettings.from_env({"INVOICE_SYNTHETIC_POLICY": "invalid_mode"}).synthetic_policy == "review"
    assert RuntimeSettings.from_env({}).admin_admission == "demo"
    for bad in ("", "demo", "ALLOW", "production", "allow_demo "):
        assert synthetic_policy(bad) == ("allow_demo" if bad.strip() == "allow_demo" else "review")
    monkeypatch.setenv("INVOICE_SYNTHETIC_POLICY", "allow_demo")
    assert synthetic_policy() == "allow_demo"
    monkeypatch.setenv("INVOICE_SYNTHETIC_POLICY", "garbage")
    assert synthetic_policy() == "review"


def test_classification_requires_explicit_evidence_not_names():
    assert classify_document(SYNTH_PDF)["classification"] == "SYNTHETIC"
    plain = classify_document(PLAIN_PDF, identifiers=["Rivermark Office Demo Ltd", "DEMO-TAX-005", "TEST-TIN-1"])
    assert plain["classification"] == "STANDARD" and plain["evidence"] == []
    assert plain["supporting_indicators"]
    assert classify_document("Fictional Nigerian supplier / demonstration only")["classification"] == "SYNTHETIC"
    assert classify_document("Sample invoice")["classification"] == "SAMPLE"
    assert classify_document(None)["classification"] == "UNKNOWN"
    assert classify_document(None, ["Synthetic test document"])["classification"] == "UNKNOWN"


def test_valid_synthetic_review_vs_allow_demo():
    review = decide(single_vat(), document_bytes=VERIFIED_SYNTHETIC_PDF, synthetic_policy_override="review")
    assert review["folder"] == REVIEW and "SYNTHETIC_DOCUMENT" in review["reason_codes"]
    assert review["document_classification"] == "SYNTHETIC" and review["payment_restriction"] is None
    blocked = decide(single_vat(), document_bytes=VERIFIED_SYNTHETIC_PDF, synthetic_policy_override="allow_demo")
    assert blocked["folder"] == REVIEW
    allowed = decide(single_vat(), document_bytes=VERIFIED_SYNTHETIC_PDF, synthetic_policy_override="allow_demo",
                      trusted_demo_context=True)
    assert allowed["folder"] == PROCESSED and allowed["document_classification"] == "SYNTHETIC"
    assert allowed["reason_codes"] == []


def test_verified_sample_marking_uses_source_pdf_text():
    pdf = build_simple_pdf(["Sample invoice", "Supplier: Fixture Supplier", "Total: 53750.00"])
    result = decide(single_vat(), document_bytes=pdf, synthetic_policy_override="allow_demo",
                    trusted_demo_context=True)
    assert result["document_classification"] == "SAMPLE"
    assert result["classification_evidence_status"] == "verified"
    assert result["folder"] == PROCESSED


@pytest.mark.parametrize(("policy", "context", "expected"), [
    ("review", False, REVIEW), ("review", True, REVIEW),
    ("allow_demo", False, REVIEW), ("allow_demo", None, REVIEW),
    ("invalid", True, REVIEW), ("allow_demo", True, PROCESSED),
])
def test_synthetic_authorization_matrix(policy, context, expected):
    result = decide(single_vat(), document_bytes=VERIFIED_SYNTHETIC_PDF,
                    synthetic_policy_override=policy, trusted_demo_context=context)
    assert result["folder"] == expected


def test_invalid_policy_override_defaults_to_review():
    assert decide(single_vat(), document_bytes=VERIFIED_SYNTHETIC_PDF, synthetic_policy_override="nonsense")["folder"] == REVIEW


def test_demo_like_identifiers_without_evidence_process_normally():
    plain_pdf = build_simple_pdf([
        "Invoice", "Supplier: Rivermark Office Demo Ltd", "Supplier tax ID: DEMO-TAX-005",
        "Total: 53750.00",
    ])
    result = decide(single_vat(), document_bytes=plain_pdf, synthetic_policy_override="review")
    assert result["folder"] == PROCESSED and result["document_classification"] == "STANDARD"


@pytest.mark.parametrize("policy", ["review", "allow_demo"])
def test_not_payable_always_reviews_with_high_priority(policy):
    result = decide(single_vat(), document_bytes=VERIFIED_NOT_PAYABLE_PDF, synthetic_policy_override=policy)
    assert result["folder"] == REVIEW and "NOT_PAYABLE_MARKING" in result["reason_codes"]
    assert result["review_priority"] == "high" and result["payment_restriction"] == "not_payable"


@pytest.mark.parametrize("policy", ["review", "allow_demo"])
def test_arithmetic_failure_and_missing_fields_review_in_all_modes(policy):
    bad = decide(single_vat(tax="9999.00"), document_bytes=VERIFIED_SYNTHETIC_PDF, synthetic_policy_override=policy)
    assert bad["folder"] == REVIEW and "ARITHMETIC_MISMATCH" in bad["reason_codes"]
    missing = decide(single_vat(supplier_tax_id=None), document_bytes=VERIFIED_SYNTHETIC_PDF, synthetic_policy_override=policy)
    assert missing["folder"] == REVIEW and "MISSING_REQUIRED_FIELD" in missing["reason_codes"]


def test_model_evidence_is_preserved_but_never_verifies_classification():
    raw = single_vat(document_classification_evidence=["Synthetic test document"])
    result = decide(raw, synthetic_policy_override="allow_demo", trusted_demo_context=True)
    assert result["document_classification"] == "UNKNOWN"
    assert result["classification_model_observations"][0]["text"] == "Synthetic test document"
    assert result["classification_evidence_status"] == "unverified"
    assert result["folder"] == REVIEW
    assert "SYNTHETIC_EVIDENCE_UNVERIFIED" in result["reason_codes"]


def test_unprovenanced_text_cannot_be_used_as_source_evidence():
    result = decide(single_vat(), document_text=SYNTH_PDF,
                    synthetic_policy_override="allow_demo", trusted_demo_context=True)
    assert result["document_classification"] == "UNKNOWN"
    assert result["folder"] == REVIEW


@pytest.mark.parametrize(("claim", "classification"), [
    ("Synthetic test document", "SYNTHETIC"), ("Sample invoice", "SAMPLE"),
])
def test_model_only_claims_with_unavailable_source_stay_unknown(claim, classification):
    got = classify_document(None, [claim])
    assert got["classification"] == "UNKNOWN" and got["model_observations"][0]["kind"] == classification


def test_readable_source_contradicts_model_claim_and_demo_identifiers_are_not_evidence():
    got = classify_document(PLAIN_PDF, ["Synthetic demonstration data"],
                            ["TEST-INV-DEMO", "DEMO-TAX-1"])
    assert got["classification"] == "STANDARD"
    assert got["evidence"] == [] and got["model_observations"]


def test_classification_supplement_must_be_bound_to_canonical_pdf_hash():
    result = decide(single_vat(), document_bytes=b"unreadable-original",
                    supplement={"source": "verified_pdf_text", "sha256": "0" * 64,
                                "page": 1, "supporting_text": "Synthetic demonstration data",
                                "verification_method": "pypdfium2_exact_v3_evidence_v1",
                                "document_classification_evidence": ["Synthetic demonstration data"]},
                    synthetic_policy_override="allow_demo", trusted_demo_context=True)
    assert result["document_classification"] == "UNKNOWN"
    assert result["folder"] == REVIEW
    assert "SYNTHETIC_EVIDENCE_UNVERIFIED" in result["reason_codes"]


def test_valid_verified_historical_supplement_can_confirm_when_pdf_bytes_are_unavailable():
    import hashlib
    from app.financial_normalization import extract_verified_pdf_v3_supplement
    evidence = extract_verified_pdf_v3_supplement(VERIFIED_SYNTHETIC_PDF)
    assert evidence and evidence["document_classification_evidence"]
    supplement = {"source": "verified_pdf_text",
                  "sha256": hashlib.sha256(VERIFIED_SYNTHETIC_PDF).hexdigest(), **evidence}
    result = decide(single_vat(), supplement=supplement,
                    synthetic_policy_override="allow_demo", trusted_demo_context=True,
                    canonical_document_sha256=supplement["sha256"])
    assert result["document_classification"] == "SYNTHETIC"
    assert result["classification_evidence_status"] == "verified"
    assert result["classification_evidence"][0]["canonical_document_sha256"] == supplement["sha256"]
    assert result["classification_evidence"][0]["page"] == evidence["page"]
    assert result["folder"] == PROCESSED


def test_corrupt_persisted_classification_supplement_fails_closed(tmp_path):
    import hashlib
    import sqlite3
    from app.job_repository import InvoiceJobRepository

    pdf = b"canonical unreadable PDF bytes"
    digest = hashlib.sha256(pdf).hexdigest()
    repo = InvoiceJobRepository(tmp_path / "jobs.sqlite3")
    job_id, _ = repo.register_document("portal", "corrupt-evidence-test", "1", pdf,
                                       filename="invoice.pdf")
    repo.save_supplement(
        job_id=job_id, workspace="admin", sha256=digest, kind="v3_evidence",
        source="verified_pdf_text", page=1, supporting_text="Synthetic invoice",
        verification_method="pypdfium2_exact_v3_evidence_v1",
        payload={"document_classification_evidence": ["Synthetic invoice"]}, recorded_at=1,
    )
    with sqlite3.connect(repo.path) as db:
        db.execute("UPDATE extraction_supplements SET payload_json='{' WHERE job_id=?", (job_id,))
    supplement = repo.merged_evidence_supplement(job_id)
    assert supplement["integrity_error"] is True
    result = decide(single_vat(), supplement=supplement,
                    synthetic_policy_override="allow_demo", trusted_demo_context=True,
                    canonical_document_sha256=digest)
    assert result["document_classification"] == "UNKNOWN"
    assert result["folder"] == REVIEW
    assert "AMBIGUOUS_FIELD" in result["reason_codes"]
    assert "could not be read" in " ".join(result["reasons"])


def exempt(**over):
    raw = single_vat(tax_rate=None, tax=None, tax_status="exempt", total="50000.00")
    raw.update(over)
    return raw


def test_explicit_exemption_is_not_applicable_reconciles_total_and_routes_to_review():
    result = evaluate_financial_validation(exempt(), contract_version=3)
    assert result["check_states"]["tax_matches"] == "not_applicable"
    assert result["check_states"]["total_matches"] == "passed"
    assert result["tax_status"] == "exempt"
    decision = decide(exempt())
    assert decision["folder"] == REVIEW and "TAX_EXEMPTION_DECLARED" in decision["reason_codes"]
    assert "Declared tax exemption requires verification" in decision["reasons"]
    assert "ARITHMETIC_UNCHECKABLE" not in decision["reason_codes"]
    assert not any("certificate" in r.lower() for r in decision["reasons"])


def test_exempt_total_mismatch_still_fails():
    result = evaluate_financial_validation(exempt(total="51000.00"), contract_version=3)
    assert result["check_states"]["total_matches"] == "failed"


def test_zero_rated_with_explicit_zero_passes_but_missing_tax_does_not():
    zero = single_vat(tax_rate="0%", tax="0.00", total="50000.00", tax_status="zero_rated")
    assert decide(zero)["folder"] == PROCESSED
    missing = single_vat(tax_rate=None, tax=None, total="50000.00", tax_status="absent")
    result = decide(missing)
    assert result["folder"] == REVIEW and result["tax_status"] == "absent"


def test_claimed_exemption_with_nonzero_tax_is_not_treated_as_exempt():
    result = evaluate_financial_validation(exempt(tax="3750.00", total="53750.00"), contract_version=3)
    assert result["check_states"]["tax_matches"] != "not_applicable"


def test_mocked_direct_and_native_batch_v3_contract_parity(tmp_path):
    import json
    import httpx
    from app.bridge_client import BridgeClient
    from app.invoice_contract import CATEGORIES, PROMPT_V3
    from app.job_repository import InvoiceJobRepository
    from app.native_batches import NativeBatches
    from app.processing_engine import ProcessingEngine
    from app.runtime_settings import RuntimeSettings
    from app.usage_ledger import UsageLedger

    pdf_bytes = (
        __import__("pathlib").Path(__file__).resolve().parents[1]
        / "evaluation/reliability_fixtures/cendrix-multi-item.pdf"
    ).read_bytes()
    v3_payload = base(
        purchase_order_number="PO-DEMO-E03-01",
        payment_reference="BII-20261210-E03-T01",
        tax_status="explicit",
    )

    def direct_handler(request):
        body = json.loads(request.content)
        assert "contract_version (integer 3)" in body["messages"][0]["content"]
        return httpx.Response(200, json={
            "id": "req-v3-direct", "model": "gemini-3.5-flash-lite",
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(v3_payload)}}],
            "usage": {"prompt_tokens": 820, "completion_tokens": 340, "total_tokens": 1160},
            "wekoya": {"currency": "NGN", "cost": "1.60"},
        })

    repo = InvoiceJobRepository(tmp_path / "v3-direct.sqlite")
    engine = ProcessingEngine(repo, lambda: 100)
    with httpx.Client(transport=httpx.MockTransport(direct_handler)) as http:
        bridge = BridgeClient(client=http, api_key="k", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt=PROMPT_V3 + json.dumps(CATEGORIES))
        jid, _ = engine.receive("portal", "v3-d1", "1", pdf_bytes, filename="v3.pdf")
        fence = repo.claim(jid, "w", 100, 300)
        out = engine.submit(jid, "w", fence, pdf_bytes, bridge)
    assert out["decision"]["contract_version"] == 3
    assert out["decision"]["folder"] == REVIEW
    assert out["decision"]["check_states"]["tax_components_match"] == "passed"
    assert out["decision"]["document_classification"] == "SYNTHETIC"

    batch_repo = InvoiceJobRepository(tmp_path / "v3-batch.sqlite")
    settings = RuntimeSettings(admin_email="a@example.com", demo_email="r@example.com", live_inference=True, batch_enabled=True)
    usage = UsageLedger(tmp_path / "v3-usage.sqlite", settings, lambda: 200)
    bj, _ = batch_repo.register_document("portal", "v3-b1", "1", pdf_bytes, filename="v3-b.pdf", mode="batch")

    def batch_handler(request):
        if request.method == "POST" and request.url.path.endswith("/batches"):
            payload = json.loads(request.content)
            assert "contract_version (integer 3)" in payload["requests"][0]["body"]["messages"][0]["content"]
            return httpx.Response(200, json={"id": "batch_v3_ok"})
        if request.method == "GET" and request.url.path.endswith("/batches/batch_v3_ok"):
            return httpx.Response(200, json={
                "id": "batch_v3_ok", "status": "completed",
                "request_counts": {"total": 1, "completed": 1, "failed": 0},
                "cost": {"currency": "NGN", "amount": "0.85"},
            })
        if request.method == "GET" and request.url.path.endswith("/batches/batch_v3_ok/results"):
            line = json.dumps({
                "custom_id": str(bj),
                "response": {
                    "status_code": 200, "request_id": "req-v3-batch",
                    "body": {
                        "id": "req-v3-batch", "model": "gemini-3.5-flash-lite",
                        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(v3_payload)}}],
                        "usage": {"prompt_tokens": 820, "completion_tokens": 340, "total_tokens": 1160},
                    },
                },
            })
            return httpx.Response(200, text=line + "\n")
        raise AssertionError(f"Unexpected {request.method} {request.url}")

    with httpx.Client(transport=httpx.MockTransport(batch_handler)) as http:
        bridge = BridgeClient(client=http, api_key="k", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt=PROMPT_V3 + json.dumps(CATEGORIES))
        batches = NativeBatches(tmp_path / "v3-nb.sqlite", bridge, usage, lambda: 200)
        assert batches.submit({"workspace": "ws-adm", "email": "a@example.com", "role": "admin"}, batch_repo, [(bj, pdf_bytes)]) == "batch_v3_ok"
        assert batches.poll({"ws-adm": batch_repo}) == 1
    b_out = batch_repo.processing_outcome(bj)
    assert b_out["decision"]["contract_version"] == 3
    assert b_out["decision"]["folder"] == REVIEW
    assert b_out["decision"]["check_states"]["tax_components_match"] == "passed"
    assert b_out["decision"]["document_classification"] == "SYNTHETIC"
