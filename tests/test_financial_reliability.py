"""Comprehensive regression suite for financial normalization, v2 discount contract,
independent Decimal validation, NOT_PAYABLE protection, authoritative ledger cost lookup,
persisted WAT timestamps, Gmail scan status separation, and versioned historical revalidation.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

from app.background_worker import Scheduler
from app.bridge_client import BridgeClient, BridgeResult
from app.financial_normalization import (
    NormalizationError,
    dedupe_observations,
    detect_not_payable_evidence,
    extract_verified_pdf_discount,
    format_money_label,
    normalize_currency,
    normalize_date_display,
    parse_money,
    parse_percentage,
)
from app.financial_validation import check_printed_arithmetic, evaluate_financial_validation
from app.historical_revalidation import (
    PLAN_SCHEMA_VERSION,
    PlanValidationError,
    _resolve_release_commit,
    apply_reviewed_plan,
    build_revalidation_plan,
    compute_plan_digest,
    main as revalidation_cli_main,
    revalidate_all,
)
from app.invoice_contract import (
    CATEGORIES,
    InvoiceExtraction,
    InvoiceExtractionV2,
    PROMPT_V2,
    bridge_schema,
    bridge_schema_v2,
    validate_extraction,
)
from app.invoice_interpretation import interpret_invoice
from app.portal_accounts import PortalAccounts
from app.invoice_policy import PROCESSED, REVIEW, VALIDATION_VERSION, decide
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches
from app.portal import create_portal, validate_pdf
from app.portal_analytics import WorkspaceAnalytics, record_amount
from app.processing_engine import ProcessingEngine
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import UsageLedger

ROOT = Path(__file__).resolve().parents[1]
RELIABILITY_DIR = ROOT / "evaluation" / "reliability_fixtures"
REVALO_PDF = ROOT / "evaluation" / "practice" / "documents" / "invoice-015.pdf"
ZAVELI_PDF = ROOT / "evaluation" / "practice" / "documents" / "invoice-016.pdf"
ILAVON_PDF = ROOT / "evaluation" / "practice" / "documents" / "invoice-018.pdf"
AROVIA_PDF = ROOT / "evaluation" / "practice" / "documents" / "invoice-001.pdf"
RIVERMARK_PDF = ROOT / "evaluation" / "demo" / "clear-invoice.pdf"


def _base_v1(**overrides) -> dict:
    payload = {
        "supplier_name": "Rivermark Office Demo Ltd",
        "supplier_tax_id": "DEMO-TAX-005",
        "invoice_number": "DEMO-2026-005",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "NGN",
        "line_items": [
            {"description": "Document folders", "quantity": "4", "unit_price": "12500.00", "amount": "50000.00"}
        ],
        "subtotal": "50000.00",
        "tax_rate": "7.5%",
        "tax": "3750.00",
        "total": "53750.00",
        "category": "Office Supplies",
        "missing_fields": [],
        "ambiguous_fields": [],
        "review_required": False,
        "review_reasons": [],
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# 1. Monetary, currency, percentage, date normalization & deduplication
# ---------------------------------------------------------------------------

def test_parse_money_accepts_valid_formats_and_rejects_malformed_or_conflicting():
    assert parse_money("50000.00").amount == Decimal("50000.00")
    assert parse_money("50,000.00").amount == Decimal("50000.00")
    assert parse_money("1,234,567.89").amount == Decimal("1234567.89")
    assert parse_money(" 50 000.00 ").amount == Decimal("50000.00")
    assert parse_money("₦53,750.00", expected_currency="NGN").amount == Decimal("53750.00")
    assert parse_money("NGN 87,500.00", expected_currency="NGN").amount == Decimal("87500.00")
    assert parse_money("0.00", expected_currency="NGN").amount == Decimal("0.00")
    assert parse_money("$1,250.50", expected_currency="USD").amount == Decimal("1250.50")
    assert parse_money("-₦6,000.00", expected_currency="NGN", allow_negative=True).amount == Decimal("-6000.00")
    assert parse_money("(6,000.00)", expected_currency="NGN", allow_negative=True).amount == Decimal("-6000.00")

    # Conflicting currency must fail explicitly with CURRENCY_CONFLICT
    with pytest.raises(NormalizationError) as exc:
        parse_money("USD 50,000.00", expected_currency="NGN")
    assert exc.value.code == "CURRENCY_CONFLICT"
    with pytest.raises(NormalizationError) as exc2:
        parse_money("$50,000.00", expected_currency="NGN")
    assert exc2.value.code == "CURRENCY_CONFLICT"

    # Malformed grouping, ambiguous European decimal, non-finite, empty, ranges rejected
    for bad in ("", "   ", "NaN", "Infinity", "1,23,456.00", "50,00.00", "1.234,56", "50,,000.00", "₦$500", "50,000-55,000"):
        with pytest.raises(NormalizationError):
            parse_money(bad, expected_currency="NGN")

    # Negative rejected when allow_negative=False
    with pytest.raises(NormalizationError):
        parse_money("-100.00", allow_negative=False)


def test_percentage_currency_and_date_normalization():
    assert normalize_currency("₦") == "NGN"
    assert normalize_currency(" ngn ") == "NGN"
    assert normalize_currency("$") is None
    assert format_money_label("NGN", "53,750.00") == "₦53,750.00"
    assert format_money_label("NGN", "₦87,500.00") == "₦87,500.00"

    assert parse_percentage("7.5%") == Decimal("7.5")
    assert parse_percentage("7.5 %") == Decimal("7.5")
    assert parse_percentage("0%") == Decimal("0")
    assert parse_percentage("7.5 percent") == Decimal("7.5")
    for bad in ("7.5", "7.5% + 2%", "-5%", "120%", "NaN%", ""):
        with pytest.raises(NormalizationError):
            parse_percentage(bad)

    assert normalize_date_display("2026-12-01") == "01 Dec 2026"
    assert normalize_date_display("10 December 2026") == "10 Dec 2026"
    assert normalize_date_display("24 December 2026") == "24 Dec 2026"
    assert normalize_date_display("December 10, 2026") == "10 Dec 2026"
    assert normalize_date_display("18/12/2026") == "18 Dec 2026"
    assert normalize_date_display("04/12/2026") == "04/12/2026"  # Ambiguous preserved verbatim
    assert normalize_date_display(None) is None


def test_observation_deduplication_eliminates_repeated_missing_field_entries():
    meridale = dedupe_observations(
        review_reasons=["Missing supplier tax ID", "Missing due date"],
        missing_fields=["supplier_tax_id", "due_date"],
    )
    assert meridale == ["Missing supplier tax ID", "Missing due date"]

    norvessa = dedupe_observations(
        review_reasons=["supplier_tax_id is missing"],
        missing_fields=["supplier_tax_id"],
    )
    assert norvessa == ["supplier_tax_id is missing"]

    tavren = dedupe_observations(
        review_reasons=["Missing supplier_tax_id"],
        missing_fields=["supplier_tax_id"],
    )
    assert tavren == ["Missing supplier_tax_id"]


# ---------------------------------------------------------------------------
# 2. Independent validation, historical controls & v1/v2 discount contracts
# ---------------------------------------------------------------------------

def test_rehearsal_controls_norvessa_tavren_meridale_zaveli_ilavon():
    # Norvessa: comma-formatted valid math + missing TIN
    norvessa = _base_v1(
        supplier_name="Norvessa Office Supply",
        supplier_tax_id=None,
        invoice_number="BII-20261210-E01-T01",
        invoice_date="10 December 2026",
        due_date="24 December 2026",
        line_items=[{"description": "Office stationery", "quantity": "4", "unit_price": "12,500.00", "amount": "50,000.00"}],
        subtotal="50,000.00", tax_rate="7.5%", tax="3,750.00", total="53,750.00",
        missing_fields=["supplier_tax_id"], review_required=True, review_reasons=["supplier_tax_id is missing"],
    )
    dec_n = decide(norvessa)
    assert dec_n["arithmetic"] == {"lines_match": True, "subtotal_matches": True, "tax_matches": True, "total_matches": True}
    assert "ARITHMETIC_UNCHECKABLE" not in dec_n["reason_codes"]
    assert "ARITHMETIC_MISMATCH" not in dec_n["reason_codes"]
    assert "MISSING_REQUIRED_FIELD" in dec_n["reason_codes"]
    assert dec_n["folder"] == REVIEW

    # Tavren: comma-formatted genuine +₦1,500 VAT discrepancy + missing TIN
    tavren = _base_v1(
        supplier_name="Tavren Facility Services",
        supplier_tax_id=None,
        invoice_number="BII-20261210-E02-T01",
        invoice_date="10 December 2026",
        due_date="24 December 2026",
        line_items=[{"description": "Facility maintenance", "quantity": "2", "unit_price": "40,000.00", "amount": "80,000.00"}],
        subtotal="80,000.00", tax_rate="7.5%", tax="7,500.00", total="87,500.00",
        missing_fields=["supplier_tax_id"], review_required=True, review_reasons=["Missing supplier_tax_id"],
    )
    dec_t = decide(tavren)
    assert dec_t["arithmetic"] == {"lines_match": True, "subtotal_matches": True, "tax_matches": False, "total_matches": True}
    assert "ARITHMETIC_MISMATCH" in dec_t["reason_codes"]
    assert "ARITHMETIC_UNCHECKABLE" not in dec_t["reason_codes"]
    assert "MISSING_REQUIRED_FIELD" in dec_t["reason_codes"]
    interp_t = interpret_invoice({"receipt": {"extraction": tavren}, "decision": dec_t}, "routed", "direct")
    tax_comp = next(c for c in interp_t["comparisons"] if c["field"] == "tax")
    assert tax_comp == {"field": "tax", "extracted": "7,500.00", "calculated": "6000.00", "difference": "1500.00"}

    # Meridale: comma-formatted valid math + missing TIN & due_date
    meridale = _base_v1(
        supplier_name="Meridale Print Works",
        supplier_tax_id=None,
        invoice_number="BII-20261210-E03-T01",
        invoice_date="10 December 2026",
        due_date=None,
        line_items=[{"description": "Printed brochures", "quantity": "200", "unit_price": "350.00", "amount": "70,000.00"}],
        subtotal="70,000.00", tax_rate="7.5%", tax="5,250.00", total="75,250.00",
        missing_fields=["supplier_tax_id", "due_date"], review_required=True,
        review_reasons=["Missing supplier tax ID", "Missing due date"],
    )
    dec_m = decide(meridale)
    assert dec_m["arithmetic"] == {"lines_match": True, "subtotal_matches": True, "tax_matches": True, "total_matches": True}
    assert "ARITHMETIC_UNCHECKABLE" not in dec_m["reason_codes"]
    assert "MISSING_REQUIRED_FIELD" in dec_m["reason_codes"]

    # Ilavon: missing tax & due_date — lines_match and subtotal_matches MUST pass independently!
    ilavon = _base_v1(
        supplier_name="Ilavon Uniform Works",
        supplier_tax_id="TEST-TIN-018",
        invoice_number="IU-018-B",
        invoice_date="04/12/2026",
        due_date=None,
        line_items=[{"description": "Workshop apron", "quantity": "9", "unit_price": "7200.00", "amount": "64800.00"}],
        subtotal="64800.00", tax_rate=None, tax=None, total="64800.00",
        missing_fields=["due_date", "tax_rate", "tax"], review_required=True,
        review_reasons=["Missing due_date", "Missing tax details"],
    )
    dec_i = decide(ilavon)
    assert dec_i["check_states"]["lines_match"] == "passed"
    assert dec_i["check_states"]["subtotal_matches"] == "passed"
    assert dec_i["check_states"]["tax_matches"] == "uncheckable"
    assert dec_i["check_states"]["total_matches"] == "uncheckable"
    assert dec_i["arithmetic"]["lines_match"] is True
    assert dec_i["arithmetic"]["subtotal_matches"] is True
    assert "ARITHMETIC_UNCHECKABLE" in dec_i["reason_codes"]

    # Zaveli: +₦2,140.00 VAT discrepancy preserved
    zaveli = _base_v1(
        supplier_name="Zaveli Web Studio",
        supplier_tax_id="TEST-TIN-016",
        invoice_number="ZWS-26-81",
        invoice_date="04/12/2026",
        due_date="18/12/2026",
        line_items=[
            {"description": "Website maintenance", "quantity": "2", "unit_price": "44000.00", "amount": "88000.00"},
            {"description": "Domain renewal", "quantity": "1", "unit_price": "19000.00", "amount": "19000.00"},
        ],
        subtotal="107000.00", tax_rate="7.5%", tax="10165.00", total="117165.00",
    )
    dec_z = decide(zaveli)
    assert dec_z["arithmetic"] == {"lines_match": True, "subtotal_matches": True, "tax_matches": False, "total_matches": True}
    assert "ARITHMETIC_MISMATCH" in dec_z["reason_codes"]


def test_explicit_missing_tax_id_and_due_date_enforced_without_model_missing_fields():
    # Even if model omits missing_fields=[], Python explicitly catches null supplier_tax_id and due_date.
    no_tin = _base_v1(supplier_tax_id=None)
    dec = decide(no_tin)
    assert dec["folder"] == REVIEW
    assert "MISSING_REQUIRED_FIELD" in dec["reason_codes"]
    assert all(dec["arithmetic"].values())

    no_due = _base_v1(due_date=None)
    dec2 = decide(no_due)
    assert dec2["folder"] == REVIEW
    assert "MISSING_REQUIRED_FIELD" in dec2["reason_codes"]
    assert all(dec2["arithmetic"].values())


def test_discount_v1_v2_contracts_pretax_posttax_line_item_zero_and_ambiguous():
    # Frozen v1 schema preserved intact; v2 schema adds optional discount/taxable keys
    v1_schema = bridge_schema()
    v2_schema = bridge_schema_v2()
    assert len(v1_schema["required"]) == 16
    assert "discounts" in v2_schema["properties"]
    assert "discount_total" in v2_schema["properties"]
    assert "taxable_amount" in v2_schema["properties"]

    # Historical v1 payload validates as contract_version 1 with discount_status == unavailable_v1
    parsed_v1, ver1 = validate_extraction(_base_v1())
    assert ver1 == 1 and isinstance(parsed_v1, InvoiceExtraction)
    assert decide(_base_v1())["discount_status"] == "unavailable_v1"

    # Revalo v1 WITHOUT supplement NEVER fabricates a discount
    revalo_v1 = _base_v1(
        supplier_name="Revalo Event Hire", supplier_tax_id="TEST-TIN-015",
        invoice_number="REH/26/500", invoice_date="04/12/2026", due_date="18/12/2026",
        line_items=[
            {"description": "Folding table hire", "quantity": "10", "unit_price": "3500.00", "amount": "35000.00"},
            {"description": "Projector hire", "quantity": "1", "unit_price": "26000.00", "amount": "26000.00"},
        ],
        subtotal="61000.00", tax_rate="7.5%", tax="4125.00", total="59125.00",
        category="Rent and Facilities", review_required=True,
        review_reasons=["Invoice is marked as synthetic fixture - not payable"],
    )
    dec_revalo_no_supp = decide(revalo_v1)
    assert dec_revalo_no_supp["discount_status"] == "unavailable_v1"
    assert dec_revalo_no_supp["arithmetic"]["tax_matches"] is False
    assert dec_revalo_no_supp["arithmetic"]["total_matches"] is False
    assert "NOT_PAYABLE_MARKING" in dec_revalo_no_supp["reason_codes"]
    assert dec_revalo_no_supp["payment_restriction"] == "not_payable"
    assert dec_revalo_no_supp["review_priority"] == "high"

    # Revalo v1 WITH Option A verified PDF supplement passes ALL 6 checks while staying NOT_PAYABLE_MARKING!
    supp = extract_verified_pdf_discount(REVALO_PDF.read_bytes(), expected_currency="NGN")
    assert supp is not None and supp["discount_total"] == "6000.00"
    assert supp["discounts"][0]["application"] == "pre_tax"
    dec_revalo_supp = decide(revalo_v1, supplement={"source": "verified_pdf_text", **supp}, document_bytes=REVALO_PDF.read_bytes())
    assert dec_revalo_supp["check_states"] == {
        "lines_match": "passed",
        "subtotal_matches": "passed",
        "discount_matches": "passed",
        "taxable_amount_matches": "passed",
        "tax_matches": "passed",
        "total_matches": "passed",
    }
    assert dec_revalo_supp["normalized"]["taxable_amount"] == "55000.00"
    assert dec_revalo_supp["normalized"]["discount_total"] == "6000.00"
    assert "ARITHMETIC_MISMATCH" not in dec_revalo_supp["reason_codes"]
    assert "NOT_PAYABLE_MARKING" in dec_revalo_supp["reason_codes"]
    assert set(dec_revalo_supp["reason_codes"]) <= {"NOT_PAYABLE_MARKING", "SYNTHETIC_DOCUMENT"}
    assert dec_revalo_supp["document_classification"] == "SYNTHETIC"
    assert dec_revalo_supp["payment_restriction"] == "not_payable"
    assert dec_revalo_supp["review_priority"] == "high"
    assert dec_revalo_supp["folder"] == REVIEW

    # v2 line-item discount (no double-counting)
    line_disc_v2 = {
        **_base_v1(),
        "contract_version": 2,
        "line_items": [
            {"description": "Bulk paper", "quantity": "10", "unit_price": "5,000.00",
             "discount_rate": "10%", "discount_amount": "5,000.00", "amount": "45,000.00"},
        ],
        "subtotal": "45,000.00",
        "discounts": [],
        "discount_total": None,
        "taxable_amount": None,
        "tax_rate": "7.5%",
        "tax": "3,375.00",
        "total": "48,375.00",
    }
    parsed_v2, ver2 = validate_extraction(line_disc_v2)
    assert ver2 == 2 and isinstance(parsed_v2, InvoiceExtractionV2)
    dec_ld = decide(line_disc_v2)
    assert dec_ld["folder"] == PROCESSED
    assert dec_ld["discount_status"] == "present"

    # v2 explicit zero discount
    zero_disc_v2 = {**_base_v1(), "contract_version": 2, "discounts": [], "discount_total": "0.00", "taxable_amount": None}
    dec_zero = decide(zero_disc_v2)
    assert dec_zero["folder"] == PROCESSED
    assert dec_zero["discount_status"] == "zero"

    # v2 ambiguous discount timing (unknown application with positive tax rate and no taxable_amount) -> Human Review
    ambig_v2 = {
        **_base_v1(),
        "contract_version": 2,
        "discounts": [{"description": "Promo", "kind": "fixed", "rate": None, "amount": "5,000.00", "application": "unknown"}],
        "discount_total": "5,000.00",
        "taxable_amount": None,
        "tax": "3,375.00",
        "total": "48,375.00",
    }
    dec_ambig = decide(ambig_v2)
    assert dec_ambig["discount_status"] == "ambiguous"
    assert dec_ambig["folder"] == REVIEW
    assert "AMBIGUOUS_FIELD" in dec_ambig["reason_codes"]

    # v2 currency conflict across monetary fields -> Human Review
    conflict_v2 = _base_v1(subtotal="USD 50,000.00")
    dec_conf = decide(conflict_v2)
    assert dec_conf["folder"] == REVIEW
    assert "AMBIGUOUS_FIELD" in dec_conf["reason_codes"]


def test_not_payable_detection_rejects_negations_and_preserves_rivermark():
    assert detect_not_payable_evidence("SYNTHETIC FIXTURE - NOT PAYABLE") is not None
    assert detect_not_payable_evidence("Synthetic test document | Not payable") is not None
    assert detect_not_payable_evidence("Invoice is marked as synthetic fixture - not payable") is not None
    assert detect_not_payable_evidence("Document is marked as NOT PAYABLE and is a fictional/demonstration invoice.") is not None
    assert detect_not_payable_evidence("All parties and transaction details are fictional. No payment should be made.") is not None

    # Negated / unrelated phrases must NOT false-positive
    assert detect_not_payable_evidence("Invoice is not marked not payable") is None
    assert detect_not_payable_evidence("Invoice is not already paid") is None
    assert detect_not_payable_evidence("Synthetic demonstration data") is None

    # Rivermark PDF carries explicit "Synthetic demonstration data" (no Not Payable):
    # routes to REVIEW by default and under policy-only allow_demo; context is also required to process;
    # Arovia PDF triggers NOT_PAYABLE_MARKING in every mode even with empty review_reasons.
    riv_review = decide(_base_v1(), document_bytes=RIVERMARK_PDF.read_bytes())
    assert riv_review["document_classification"] == "SYNTHETIC"
    assert riv_review["payment_restriction"] is None
    assert riv_review["folder"] == REVIEW and riv_review["reason_codes"] == ["SYNTHETIC_DOCUMENT"]
    riv_demo = decide(_base_v1(), document_bytes=RIVERMARK_PDF.read_bytes(), synthetic_policy_override="allow_demo",
                      trusted_demo_context=True)
    assert riv_demo["folder"] == PROCESSED and riv_demo["document_classification"] == "SYNTHETIC"
    arovia_ext = json.loads((ROOT / "evaluation/practice/expected_answers/invoice-001.json").read_text(encoding="utf-8"))
    arovia_ext["category"] = "Materials and Stock"
    dec_arovia = decide(arovia_ext, document_bytes=AROVIA_PDF.read_bytes(), synthetic_policy_override="allow_demo")
    assert dec_arovia["folder"] == REVIEW
    assert dec_arovia["payment_restriction"] == "not_payable"
    assert dec_arovia["review_priority"] == "high"
    assert "NOT_PAYABLE_MARKING" in dec_arovia["reason_codes"]


def test_all_reliability_development_fixtures():
    manifest = json.loads((RELIABILITY_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert {"orvellan-wrong-total", "cendrix-multi-item", "velmora-standard",
            "percentage-discount-pretax", "post-tax-discount", "not-payable-synthetic"} <= set(manifest)
    for name, entry in manifest.items():
        pdf_bytes = (RELIABILITY_DIR / entry["pdf"]).read_bytes()
        assert hashlib.sha256(pdf_bytes).hexdigest() == entry["sha256"]
        validate_pdf(pdf_bytes, 5)
        spec = json.loads((RELIABILITY_DIR / entry["json"]).read_text(encoding="utf-8"))
        decision = decide(spec["extraction"], document_bytes=pdf_bytes)
        assert decision["folder"] == spec["expected_folder"], name
        for code in spec["expected_reason_codes"]:
            assert code in decision["reason_codes"], (name, decision["reason_codes"])
        if "expected_total_difference" in spec:
            interp = interpret_invoice({"receipt": {"extraction": spec["extraction"]}, "decision": decision}, "routed", "direct")
            total_comp = next(c for c in interp["comparisons"] if c["field"] == "total")
            assert total_comp["difference"] == spec["expected_total_difference"]


# ---------------------------------------------------------------------------
# 3. Authoritative ledger cost, Gmail ₦457,590 aggregation, timestamps & CSV
# ---------------------------------------------------------------------------

def test_authoritative_ledger_cost_aggregation_timestamps_and_workspace_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_SHARED_DRIVE_QUEUE", "true")
    drive_state = tmp_path / "drive-state.json"
    monkeypatch.setenv("DRIVE_STATE_FILE", str(drive_state))
    root = tmp_path / "portal"
    now = int(datetime(2026, 12, 10, 7, 45, 0, tzinfo=ZoneInfo("Africa/Lagos")).timestamp())
    settings = RuntimeSettings(
        admin_email="admin@example.com", admin_password="AdminPassword123!",
        demo_email="reviewer@example.com", demo_password="ReviewerPassword123!",
        session_secret="s" * 40, enabled=True, live_inference=True, retention_hours=24,
    )
    app = create_portal(root, settings=settings, clock=lambda: now)
    admin_ws = app.state.accounts.workspaces()[0]["workspace"]
    reviewer_ws = next(a["workspace"] for a in app.state.accounts.workspaces() if a["role"] == "reviewer")
    if app.state.accounts.workspaces()[0]["role"] != "admin":
        admin_ws = next(a["workspace"] for a in app.state.accounts.workspaces() if a["role"] == "admin")

    (root / reviewer_ws).mkdir(parents=True, exist_ok=True)
    admin_repo = InvoiceJobRepository(drive_state.with_suffix(".sqlite"))
    rev_repo = InvoiceJobRepository(root / reviewer_ws / "jobs.sqlite")

    # Seed 6 Gmail admin jobs (Ilavon, Revalo batch ₦0.87, Zaveli, Meridale, Tavren, Norvessa) + 1 Portal (Rivermark)
    def seed_job(repo, source, ext_id, pdf_bytes, extraction, decision, *, cost_ngn=None, mode="direct",
                 batch_id=None, proc_ms=None, req_id=None):
        jid, _ = repo.register_document(source, ext_id, "1", pdf_bytes, filename=f"{ext_id}.pdf" if source == "portal" else None, mode=mode)
        if source != "portal":
            repo.register_document("drive", f"drv-{ext_id}", "v1", pdf_bytes, transfer=True)
            repo.save_administrator_drive_original(jid, pdf_bytes)
        fence = repo.claim(jid, "w1", now - 300, 600)
        repo.start_submission(jid, "w1", fence, now - 290)
        outcome = {
            "receipt": {"extraction": extraction, "model": "gemini-3.5-flash-lite", "request_id": req_id,
                        "cost_ngn": cost_ngn, "usage": {"prompt_tokens": 817, "completion_tokens": 300, "total_tokens": 1117}},
            "decision": decision, "completed_at": (proc_ms // 1000) if proc_ms else now - 200,
        }
        if batch_id:
            outcome["batch_id"] = batch_id
        repo.record_extraction(jid, "w1", fence, now - 200, extraction, request_id=req_id, cost_ngn=cost_ngn, outcome=outcome)
        repo.mark_routed(jid)
        if proc_ms is not None:
            with sqlite3.connect(repo.path) as db:
                db.execute("UPDATE execution_events SET started_ms=?, completed_ms=? WHERE job=? AND stage='persisted'",
                           (proc_ms, proc_ms, jid))
        return jid

    t1 = int(datetime(2026, 12, 9, 3, 1, 10, tzinfo=ZoneInfo("Africa/Lagos")).timestamp() * 1000)
    t3 = int(datetime(2026, 12, 9, 3, 5, 11, tzinfo=ZoneInfo("Africa/Lagos")).timestamp() * 1000)
    t5 = int(datetime(2026, 12, 10, 7, 38, 41, tzinfo=ZoneInfo("Africa/Lagos")).timestamp() * 1000)
    t6 = int(datetime(2026, 12, 10, 7, 38, 53, tzinfo=ZoneInfo("Africa/Lagos")).timestamp() * 1000)
    t7 = int(datetime(2026, 12, 10, 7, 39, 5, tzinfo=ZoneInfo("Africa/Lagos")).timestamp() * 1000)

    # Admin Job #1 Rivermark (cost ₦1.45 in usage.sqlite)
    j1 = seed_job(admin_repo, "portal", "doc-1", RIVERMARK_PDF.read_bytes(), _base_v1(),
                  decide(_base_v1()), cost_ngn="1.45", proc_ms=t1, req_id="req-riv-adm")
    # Admin Job #2 Ilavon (₦64,800)
    ilavon_ext = _base_v1(supplier_name="Ilavon Uniform Works", invoice_number="IU-018-B",
                          line_items=[{"description": "Apron", "quantity": "9", "unit_price": "7200.00", "amount": "64800.00"}],
                          subtotal="64800.00", tax_rate=None, tax=None, total="64800.00", due_date=None)
    j2 = seed_job(admin_repo, "gmail", "g-2", ILAVON_PDF.read_bytes(), ilavon_ext,
                  decide(ilavon_ext), cost_ngn="1.51", proc_ms=t1 + 10000, req_id="req-ila")
    # Admin Job #3 Revalo (batch, NULL cost_ngn on job/receipt, ₦0.87 settled ONLY in usage.sqlite!)
    revalo_ext = _base_v1(supplier_name="Revalo Event Hire", invoice_number="REH/26/500",
                          line_items=[{"description": "Table", "quantity": "10", "unit_price": "3500.00", "amount": "35000.00"},
                                      {"description": "Projector", "quantity": "1", "unit_price": "26000.00", "amount": "26000.00"}],
                          subtotal="61000.00", tax_rate="7.5%", tax="4125.00", total="59125.00",
                          review_required=True, review_reasons=["Invoice is marked as synthetic fixture - not payable"])
    j3 = seed_job(admin_repo, "gmail", "g-3", REVALO_PDF.read_bytes(), revalo_ext,
                  decide(revalo_ext), cost_ngn=None, mode="batch", batch_id="batch_revalo_1", proc_ms=t3, req_id="req-rev")
    # Admin Job #4 Zaveli (₦117,165)
    zaveli_ext = _base_v1(supplier_name="Zaveli Web Studio", invoice_number="ZWS-26-81",
                          line_items=[{"description": "Web", "quantity": "2", "unit_price": "44000.00", "amount": "88000.00"},
                                      {"description": "Domain", "quantity": "1", "unit_price": "19000.00", "amount": "19000.00"}],
                          subtotal="107000.00", tax_rate="7.5%", tax="10165.00", total="117165.00")
    j4 = seed_job(admin_repo, "gmail", "g-4", ZAVELI_PDF.read_bytes(), zaveli_ext,
                  decide(zaveli_ext), cost_ngn="1.67", proc_ms=t1 + 20000, req_id="req-zav")
    # Admin Jobs #5, #6, #7 comma-formatted Meridale (₦75,250), Tavren (₦87,500), Norvessa (₦53,750)
    mer_ext = _base_v1(supplier_name="Meridale Print Works", supplier_tax_id=None, due_date=None,
                       invoice_number="BII-E03", invoice_date="10 December 2026",
                       line_items=[{"description": "Brochures", "quantity": "200", "unit_price": "350.00", "amount": "70,000.00"}],
                       subtotal="70,000.00", tax_rate="7.5%", tax="5,250.00", total="75,250.00")
    tav_ext = _base_v1(supplier_name="Tavren Facility Services", supplier_tax_id=None,
                       invoice_number="BII-E02", invoice_date="10 December 2026", due_date="24 December 2026",
                       line_items=[{"description": "Maint", "quantity": "2", "unit_price": "40,000.00", "amount": "80,000.00"}],
                       subtotal="80,000.00", tax_rate="7.5%", tax="7,500.00", total="87,500.00")
    nor_ext = _base_v1(supplier_name="Norvessa Office Supply", supplier_tax_id=None,
                       invoice_number="BII-E01", invoice_date="10 December 2026", due_date="24 December 2026",
                       line_items=[{"description": "Stationery", "quantity": "4", "unit_price": "12,500.00", "amount": "50,000.00"}],
                       subtotal="50,000.00", tax_rate="7.5%", tax="3,750.00", total="53,750.00")
    j5 = seed_job(admin_repo, "gmail", "g-5", b"%PDF-1.4\nmeridale\n%%EOF", mer_ext, decide(mer_ext), cost_ngn="1.57", proc_ms=t5, req_id="req-mer")
    j6 = seed_job(admin_repo, "gmail", "g-6", b"%PDF-1.4\ntavren\n%%EOF", tav_ext, decide(tav_ext), cost_ngn="1.56", proc_ms=t6, req_id="req-tav")
    j7 = seed_job(admin_repo, "gmail", "g-7", b"%PDF-1.4\nnorvessa\n%%EOF", nor_ext, decide(nor_ext), cost_ngn="1.56", proc_ms=t7, req_id="req-nor")

    # Reviewer Job #1 (SAME numeric job_id=1, DIFFERENT cost ₦1.75 — proves workspace isolation!)
    rj1 = seed_job(rev_repo, "portal", "rev-doc-1", AROVIA_PDF.read_bytes(), _base_v1(supplier_name="Arovia Cable Supply"),
                   decide(_base_v1(supplier_name="Arovia Cable Supply"), document_bytes=AROVIA_PDF.read_bytes()),
                   cost_ngn="1.75", proc_ms=t3, req_id="req-rev-ws1")
    assert rj1 == j1 == 1

    # Seed authoritative usage.sqlite (Revalo batch reconciled at 87 kobo; admin j1=145; reviewer j1=175)
    ledger = app.state.usage
    ledger.record_admin_response(workspace="local-drive-pilot", account="admin@example.com", job=j1,
                                 source="portal", mode="direct", receipt={"request_id": "req-riv-adm", "cost_ngn": "1.45", "model": "gemini-3.5-flash-lite", "usage": {}}, timestamp=now - 5000)
    ledger.record_admin_response(workspace=admin_ws, account="admin@example.com", job=j3,
                                 source="gmail", mode="batch", receipt={"request_id": "req-rev", "cost_ngn": None, "model": "gemini-3.5-flash-lite", "usage": {}}, timestamp=now - 4000, batch_id="batch_revalo_1")
    ledger.settle_batch_charge(workspace=admin_ws, account="admin@example.com", role="admin", job=j3,
                               batch_id="batch_revalo_1", request_id="req-rev", amount=Decimal("0.87"), historical=True, apply=True)
    ledger.reserve(attempt="rev-att-1", workspace=reviewer_ws, account="reviewer@example.com", job=rj1,
                   model="gemini-3.5-flash-lite", source="portal", mode="direct", role="reviewer")
    ledger.record_response("rev-att-1", {"request_id": "req-rev-ws1", "cost_ngn": "1.75", "model": "gemini-3.5-flash-lite", "usage": {}})

    # Duplicate upload on Rivermark MUST NOT overwrite original processed_at_ms!
    dup_j, dup_created = admin_repo.register_document("portal", "doc-dup-1", "1", RIVERMARK_PDF.read_bytes(), filename="dup.pdf")
    assert dup_j == j1 and not dup_created

    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        assert client.post("/portal/login", headers={"Origin": "http://127.0.0.1:8766"},
                           json={"email": "admin@example.com", "password": "AdminPassword123!"}).status_code == 204
        # 1. Gmail Review value MUST be ₦457,590.00 with 0 unavailable!
        ov = client.get("/portal/analytics/overview").json()
        assert ov["channels"]["gmail"]["values"]["review"] == {"NGN": "457590.00"}
        assert ov["channels"]["gmail"]["unavailable_values"]["review"] == 0

        # 2. Revalo Details panel & Under the Hood MUST report ₦0.87 from usage.sqlite!
        detail = client.get(f"/portal/documents/drive-job:{j3}").json()
        assert detail["interpretation"]["reported_minor"] == 87
        assert detail["cost_ngn"] == "0.87"
        assert detail["timestamps"]["processed_at_ms"] == t3

        trace = client.get(f"/portal/traces/job:{j3}").json()
        assert trace["summary"]["reported_minor"] == 87

        # 3. CSV export MUST include Revalo's 0.87 and Processed at (WAT) column!
        csv_rows = {int(r["Job"]): r for r in csv.DictReader(io.StringIO(client.get("/portal/report").text))}
        assert csv_rows[j3]["Reported cost NGN"] == "0.87"
        assert "09 Dec 2026" in csv_rows[j3]["Processed at (WAT)"] and "WAT" in csv_rows[j3]["Processed at (WAT)"]

        # 4. Sorting by processed_at_asc vs processed_at_desc works, and duplicate did NOT change Rivermark's processed_at_ms!
        asc = client.get("/portal/state?sort=processed_at_asc").json()["records"]
        desc = client.get("/portal/state?sort=processed_at_desc").json()["records"]
        assert asc[0]["job_id"] == j1 and asc[0]["processed_at_ms"] == t1
        assert desc[0]["job_id"] == j7 and desc[0]["processed_at_ms"] == t7
        # Admin job #1 cost is ₦1.45, NOT Reviewer job #1's ₦1.75
        adm_j1 = next(r for r in asc if r["job_id"] == j1)
        assert adm_j1["reported_minor"] == 145

    # Verify reviewer sees ONLY reviewer job #1 cost (₦1.75) and cannot access admin Revalo
    with TestClient(app, base_url="http://127.0.0.1:8766") as rev_client:
        assert rev_client.post("/portal/login", headers={"Origin": "http://127.0.0.1:8766"},
                               json={"email": "reviewer@example.com", "password": "ReviewerPassword123!"}).status_code == 204
        rev_state = rev_client.get("/portal/state").json()
        assert len(rev_state["records"]) == 1 and rev_state["records"][0]["reported_minor"] == 175
        assert rev_client.get(f"/portal/documents/drive-job:{j3}").status_code == 404


def test_analytics_keeps_incompatible_currencies_separate(tmp_path):
    repo = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    for idx, (cur, amt) in enumerate((("NGN", "50,000.00"), ("USD", "$1,200.00"), ("NGN", "USD 500.00")), start=1):
        jid, _ = repo.register_document("portal", f"d{idx}", "1", f"%PDF-1.4\n{idx}\n%%EOF".encode(), filename=f"f{idx}.pdf")
        fence = repo.claim(jid, "w", 10, 60)
        repo.start_submission(jid, "w", fence, 10)
        ext = _base_v1(currency=cur, total=amt, invoice_number=f"INV-{idx}")
        repo.record_extraction(jid, "w", fence, 10, ext, outcome={"receipt": {"extraction": ext}, "decision": {"folder": REVIEW}})
        repo.mark_routed(jid)
    ov = WorkspaceAnalytics(repo.path).overview([])
    # NGN and USD stay separate; conflicting "USD 500.00" under NGN is excluded as unavailable!
    assert ov["totals"]["values"]["review"] == {"NGN": "50000.00", "USD": "1200.00"}
    assert ov["totals"]["unavailable_values"]["review"] == 1


# ---------------------------------------------------------------------------
# 4. Gmail scheduled-vs-manual scan status separation (Item 16)
# ---------------------------------------------------------------------------

def test_gmail_scheduled_zero_run_does_not_overwrite_or_conflate_manual_counts(tmp_path):
    now = [1000]
    calls = {"n": 0}

    def gmail_task():
        calls["n"] += 1
        if calls["n"] == 1:
            return {"messages": 4, "inspected": 3, "eligible": 3, "uploaded": 3, "skipped": 0, "review": 0, "duplicates": 0, "previous": 5}
        return {"messages": 4, "inspected": 0, "eligible": 0, "uploaded": 0, "skipped": 0, "review": 0, "duplicates": 0, "previous": 8}

    scheduler = Scheduler(tmp_path, {"gmail": (300, gmail_task)}, clock=lambda: now[0], scheduled=True, manual=True)
    # 1. Enqueue and run a manual Gmail scan -> 3 uploaded
    scheduler.requests.enqueue("gmail", {"workspace": "ws", "email": "admin@example.com"}, now[0])
    # Prevent immediate scheduled run on same tick by pre-seeding attempted_at, or let tick run both sequentially:
    # Run manual first with scheduled=False, then scheduled tick at +60s!
    scheduler.scheduled = False
    scheduler.tick()
    status1 = json.loads((tmp_path / "worker-status.json").read_text(encoding="utf-8"))
    assert status1["tasks"]["gmail"]["manual_result_count"] == 3
    assert status1["tasks"]["gmail"]["manual_counts"]["uploaded"] == 3
    assert status1["tasks"]["gmail"]["manual_succeeded_at"] == 1000

    # 2. Later scheduled scan finds 0 new attachments
    now[0] = 1400
    scheduler.scheduled = True
    scheduler.tick()
    status2 = json.loads((tmp_path / "worker-status.json").read_text(encoding="utf-8"))
    gmail_state = status2["tasks"]["gmail"]
    assert gmail_state["count"] == 0
    assert gmail_state["counts"]["uploaded"] == 0
    assert gmail_state["succeeded_at"] == 1400
    # Manual counts stay separately stamped at t=1000 without polluting scheduled `counts`!
    assert gmail_state["manual_result_count"] == 3
    assert gmail_state["manual_succeeded_at"] == 1000


# ---------------------------------------------------------------------------
# 5. Versioned Historical Revalidation (Option A supplement, idempotency, CAS, retention)
# ---------------------------------------------------------------------------

def test_historical_revalidation_option_a_idempotency_cas_and_reviewer_retention(tmp_path):
    import time
    root = tmp_path / "portal"
    drive_state = tmp_path / "drive-state.json"
    now = int(time.time())
    settings = RuntimeSettings(
        admin_email="admin@example.com", admin_password="AdminPassword123!",
        demo_email="reviewer@example.com", demo_password="ReviewerPassword123!",
        session_secret="s" * 40, enabled=True, retention_hours=24,
    )
    app = create_portal(root, settings=settings, clock=lambda: now)
    accounts = app.state.accounts.workspaces()
    admin_ws = next(a["workspace"] for a in accounts if a["role"] == "admin")
    rev_ws = next(a["workspace"] for a in accounts if a["role"] == "reviewer")

    (root / rev_ws).mkdir(parents=True, exist_ok=True)
    admin_repo = InvoiceJobRepository(drive_state.with_suffix(".sqlite"))
    rev_repo = InvoiceJobRepository(root / rev_ws / "jobs.sqlite")

    # Seed Admin Job #1 = Revalo with old v1 broken decision (tax_matches=False, total_matches=False)
    revalo_bytes = REVALO_PDF.read_bytes()
    revalo_ext = _base_v1(
        supplier_name="Revalo Event Hire", supplier_tax_id="TEST-TIN-015",
        invoice_number="REH/26/500", invoice_date="04/12/2026", due_date="18/12/2026",
        line_items=[
            {"description": "Folding table hire", "quantity": "10", "unit_price": "3500.00", "amount": "35000.00"},
            {"description": "Projector hire", "quantity": "1", "unit_price": "26000.00", "amount": "26000.00"},
        ],
        subtotal="61000.00", tax_rate="7.5%", tax="4125.00", total="59125.00",
        category="Rent and Facilities", review_required=True,
        review_reasons=["Invoice is marked as synthetic fixture - not payable"],
    )
    orig_v1_decision = {
        "version": 1, "folder": REVIEW,
        "arithmetic": {"lines_match": True, "subtotal_matches": True, "tax_matches": False, "total_matches": False},
        "reason_codes": ["ARITHMETIC_MISMATCH", "MODEL_REVIEW_REQUIRED"],
        "reasons": ["Invoice is marked as synthetic fixture - not payable", "Printed arithmetic did not pass all checks"],
    }
    jid, _ = admin_repo.register_document("gmail", "g-rev", "1", revalo_bytes)
    admin_repo.register_document("drive", "d-rev", "1", revalo_bytes, transfer=True)
    admin_repo.save_administrator_drive_original(jid, revalo_bytes)
    fence = admin_repo.claim(jid, "w", now - 1000, 600)
    admin_repo.start_submission(jid, "w", fence, now - 990)
    admin_repo.record_extraction(
        jid, "w", fence, now - 900, revalo_ext, request_id="req-revalo", cost_ngn=None,
        outcome={"receipt": {"extraction": revalo_ext, "request_id": "req-revalo", "cost_ngn": None, "usage": {}},
                 "decision": orig_v1_decision, "completed_at": now - 900, "batch_id": "batch_rev"},
    )
    admin_repo.mark_routed(jid)
    orig_extraction_raw = sqlite3.connect(admin_repo.path).execute(
        "SELECT extraction_json FROM invoice_jobs WHERE id=?", (jid,)
    ).fetchone()[0]
    orig_processed_ms = WorkspaceAnalytics(admin_repo.path, shared=True).job_timestamps(jid)["processed_at_ms"]

    # Seed Reviewer Job #1 = Expired redacted placeholder (MUST be skipped and NEVER reconstructed!)
    rj_exp, _ = rev_repo.register_document("portal", "rev-old", "1", RIVERMARK_PDF.read_bytes(), filename="clear.pdf")
    rf = rev_repo.claim(rj_exp, "w", now - 200000, 600)
    rev_repo.start_submission(rj_exp, "w", rf, now - 199990)
    rev_repo.record_extraction(rj_exp, "w", rf, now - 199900, _base_v1(), request_id="req-exp", cost_ngn="1.45",
                               outcome={"receipt": {"extraction": _base_v1(), "request_id": "req-exp", "cost_ngn": "1.45", "usage": {}},
                                        "decision": {"folder": PROCESSED, "reason_codes": []}})
    rev_repo.mark_routed(rj_exp)
    rev_repo.redact_reviewer_job(rj_exp, settled=True)

    # Reject supplement if SHA-256 does not match canonical job!
    with pytest.raises(ValueError, match="hash does not match"):
        admin_repo.save_supplement(
            job_id=jid, workspace=admin_ws, sha256="0" * 64, kind="discount",
            source="verified_pdf_text", page=1, supporting_text="Discount 6000.00",
            verification_method="test", payload={"discount_total": "6000.00"}, recorded_at=now,
        )

    # 1. Dry-run makes zero database writes
    dry = revalidate_all(root=root, drive_state_file=drive_state, shared_admin=True, apply=False, settings=settings, clock=lambda: now)
    assert dry["mode"] == "dry_run"
    assert dry["summary"]["bridge_calls"] == 0
    assert dry["summary"]["eligible"] == 1
    assert dry["summary"]["skipped_retention_expired"] == 1
    assert dry["summary"]["supplements_proposed"] == 2
    assert dry["summary"]["applied"] == 0
    assert admin_repo.revalidation_history(jid) == []
    assert admin_repo.latest_discount_supplement(jid) is None

    # 2. Apply persists Option A supplement + versioned revalidation_history while preserving original evidence
    # 2. Explicit apply bound to reviewed dry-run plan + approved digest
    applied = revalidate_all(
        root=root, drive_state_file=drive_state, shared_admin=True, apply=True,
        plan=dry, approved_plan_digest=dry["plan_digest"], actor="test-operator",
        settings=settings, clock=lambda: now,
    )
    assert applied["overall_status"] == "applied"
    assert applied["summary"]["applied"] == 1
    assert applied["summary"]["supplements_recorded"] == 2
    assert applied["summary"]["bridge_calls"] == 0

    # Verify original extraction_json byte-for-byte unchanged, original decision preserved, original Processed at unchanged!
    after_extraction_raw = sqlite3.connect(admin_repo.path).execute(
        "SELECT extraction_json FROM invoice_jobs WHERE id=?", (jid,)
    ).fetchone()[0]
    assert after_extraction_raw == orig_extraction_raw
    assert WorkspaceAnalytics(admin_repo.path, shared=True).job_timestamps(jid)["processed_at_ms"] == orig_processed_ms

    outcome_after = admin_repo.processing_outcome(jid)
    assert outcome_after["original_decision"] == orig_v1_decision
    assert outcome_after["decision"]["check_states"]["discount_matches"] == "passed"
    assert outcome_after["decision"]["check_states"]["tax_matches"] == "passed"
    assert outcome_after["decision"]["check_states"]["total_matches"] == "passed"
    assert outcome_after["decision"]["payment_restriction"] == "not_payable"
    assert outcome_after["decision"]["review_priority"] == "high"
    assert outcome_after["decision"]["folder"] == REVIEW
    assert outcome_after["revalidation"]["validation_version"] == VALIDATION_VERSION
    assert outcome_after["revalidation"]["revalidated_at"] == now

    supp_saved = admin_repo.latest_discount_supplement(jid)
    assert supp_saved["source"] == "verified_pdf_text"
    assert supp_saved["discount_total"] == "6000.00"
    v3_saved = admin_repo.latest_v3_supplement(jid)
    assert v3_saved["source"] == "verified_pdf_text"
    assert v3_saved["sha256"] == hashlib.sha256(revalo_bytes).hexdigest()
    assert v3_saved["date_disambiguation"]["method"] == "verified_sibling_date"
    assert admin_repo.merged_evidence_supplement(jid)["discount_total"] == "6000.00"
    assert admin_repo.merged_evidence_supplement(jid)["date_disambiguation"]["invoice_date_iso"] == "2026-12-04"
    assert len(admin_repo.revalidation_history(jid)) == 1
    assert admin_repo.revalidation_history(jid)[0]["evidence"]["actor"] == "test-operator"
    assert admin_repo.revalidation_history(jid)[0]["evidence"]["approved_plan_digest"] == dry["plan_digest"]

    # 3. Replay with the same reviewed plan is strictly idempotent (zero new audit rows or supplements)
    replay = revalidate_all(
        root=root, drive_state_file=drive_state, shared_admin=True, apply=True,
        plan=dry, approved_plan_digest=dry["plan_digest"], actor="test-operator",
        settings=settings, clock=lambda: now + 60,
    )
    assert replay["overall_status"] == "already_current"
    assert replay["summary"]["applied"] == 0
    assert replay["summary"]["supplements_recorded"] == 0
    assert len(admin_repo.revalidation_history(jid)) == 1
    with sqlite3.connect(admin_repo.path) as db:
        assert db.execute("SELECT COUNT(*) FROM extraction_supplements WHERE job_id=?", (jid,)).fetchone()[0] == 2

    # 4. Concurrent modification between dry-run and apply is rejected by outcome digest CAS!
    with sqlite3.connect(admin_repo.path) as db:
        raw_extraction = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (jid,)).fetchone()[0]
    with pytest.raises(ValueError, match="modified concurrently"):
        admin_repo.apply_revalidation(
            job_id=jid, workspace=admin_ws, expected_sha256=hashlib.sha256(revalo_bytes).hexdigest(),
            expected_extraction_sha256=hashlib.sha256(raw_extraction.encode("utf-8")).hexdigest(),
            expected_outcome_digest="stale-digest", validation_version=VALIDATION_VERSION,
            revalidated_at=now + 120, new_decision=outcome_after["decision"],
            evidence={}, idempotency_key="new-key-cas-test",
        )

    # 5. Reviewer retention redaction scrubs revalidation_history & extraction_supplements too!
    rj2, _ = rev_repo.register_document("portal", "rev-active", "1", REVALO_PDF.read_bytes(), filename="rev.pdf")
    rf2 = rev_repo.claim(rj2, "w", now - 100, 600)
    rev_repo.start_submission(rj2, "w", rf2, now - 90)
    rev_repo.record_extraction(rj2, "w", rf2, now - 80, revalo_ext, request_id="req-rev-2", cost_ngn="1.75",
                               outcome={"receipt": {"extraction": revalo_ext, "request_id": "req-rev-2", "cost_ngn": "1.75", "usage": {}},
                                        "decision": orig_v1_decision})
    rev_repo.mark_routed(rj2)
    dry2 = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    apply_reviewed_plan(
        root=root, plan=dry2, approved_plan_digest=dry2["plan_digest"],
        drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now,
    )
    assert len(rev_repo.revalidation_history(rj2)) == 1
    assert rev_repo.latest_discount_supplement(rj2) is not None
    rev_repo.redact_reviewer_job(rj2, settled=True)
    assert rev_repo.revalidation_history(rj2) == []
    assert rev_repo.latest_discount_supplement(rj2) is None


# ---------------------------------------------------------------------------
# 6. Pre-migration DB safety & direct/native batch v2 nonbillable pipeline
# ---------------------------------------------------------------------------

def test_direct_and_native_batch_v2_pipeline_nonbillable(tmp_path):
    spec = json.loads((RELIABILITY_DIR / "percentage-discount-pretax.json").read_text(encoding="utf-8"))
    pdf_bytes = (RELIABILITY_DIR / "percentage-discount-pretax.pdf").read_bytes()

    # Direct v2 path through ProcessingEngine + BridgeClient mock
    def respond_direct(request):
        body = json.loads(request.content)
        assert "contract_version" in body["messages"][0]["content"]
        return httpx.Response(200, json={
            "id": "req-v2-direct", "model": "gemini-3.5-flash-lite",
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(spec["extraction"])}}],
            "usage": {"prompt_tokens": 800, "completion_tokens": 300, "total_tokens": 1100},
            "wekoya": {"currency": "NGN", "cost": "1.55"},
        })

    repo = InvoiceJobRepository(tmp_path / "direct.sqlite")
    engine = ProcessingEngine(repo, lambda: 100)
    with httpx.Client(transport=httpx.MockTransport(respond_direct)) as http:
        bridge = BridgeClient(client=http, api_key="k", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt=PROMPT_V2 + json.dumps(CATEGORIES))
        jid, _ = engine.receive("portal", "u1", "1", pdf_bytes, filename="kestrel.pdf")
        fence = repo.claim(jid, "w", 100, 300)
        out = engine.submit(jid, "w", fence, pdf_bytes, bridge)
    assert out["decision"]["folder"] == REVIEW
    assert out["decision"]["contract_version"] == 2
    assert out["decision"]["check_states"]["discount_matches"] == "passed"
    assert out["decision"]["document_classification"] == "SYNTHETIC"

    # Native batch v2 path through NativeBatches mock
    batch_repo = InvoiceJobRepository(tmp_path / "batch.sqlite")
    settings = RuntimeSettings(admin_email="a@example.com", demo_email="r@example.com", live_inference=True, batch_enabled=True)
    usage = UsageLedger(tmp_path / "usage.sqlite", settings, lambda: 200)
    bj, _ = batch_repo.register_document("portal", "b1", "1", pdf_bytes, filename="kestrel.pdf", mode="batch")

    def respond_batch(request):
        if request.method == "POST" and request.url.path.endswith("/batches"):
            return httpx.Response(200, json={"id": "batch_v2_ok"})
        if request.method == "GET" and request.url.path.endswith("/batches/batch_v2_ok"):
            return httpx.Response(200, json={
                "id": "batch_v2_ok", "status": "completed",
                "request_counts": {"total": 1, "completed": 1, "failed": 0},
                "cost": {"currency": "NGN", "amount": "0.87"},
            })
        if request.method == "GET" and request.url.path.endswith("/batches/batch_v2_ok/results"):
            line = json.dumps({
                "custom_id": str(bj),
                "response": {
                    "status_code": 200, "request_id": "req-v2-batch",
                    "body": {
                        "id": "req-v2-batch", "model": "gemini-3.5-flash-lite",
                        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(spec["extraction"])}}],
                        "usage": {"prompt_tokens": 800, "completion_tokens": 300, "total_tokens": 1100},
                    },
                },
            })
            return httpx.Response(200, text=line + "\n")
        raise AssertionError(f"Unexpected {request.method} {request.url}")

    with httpx.Client(transport=httpx.MockTransport(respond_batch)) as http:
        bridge = BridgeClient(client=http, api_key="k", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt=PROMPT_V2 + json.dumps(CATEGORIES))
        batches = NativeBatches(tmp_path / "nb.sqlite", bridge, usage, lambda: 200)
        remote = batches.submit({"workspace": "ws-adm", "email": "a@example.com", "role": "admin"}, batch_repo, [(bj, pdf_bytes)])
        assert remote == "batch_v2_ok"
        assert batches.poll({"ws-adm": batch_repo}) == 1
    batch_out = batch_repo.processing_outcome(bj)
    assert batch_out["decision"]["folder"] == REVIEW
    assert batch_out["decision"]["contract_version"] == 2
    assert batch_out["decision"]["document_classification"] == "SYNTHETIC"
    assert usage.job_expenditure(role="admin", workspace="ws-adm", job=bj)["reported_minor"] == 87


def test_pre_migration_database_upgrades_cleanly_and_preserves_history(tmp_path):
    # Create an old-schema SQLite DB lacking extraction_supplements and revalidation_history
    db_path = tmp_path / "legacy.sqlite"
    repo = InvoiceJobRepository(db_path)
    jid, _ = repo.register_document("portal", "old-1", "1", RIVERMARK_PDF.read_bytes(), filename="riv.pdf")
    fence = repo.claim(jid, "w", 100, 300)
    repo.start_submission(jid, "w", fence, 100)
    repo.record_extraction(jid, "w", fence, 100, _base_v1(), request_id="r-old", cost_ngn="1.45",
                           outcome={"receipt": {"extraction": _base_v1(), "request_id": "r-old", "cost_ngn": "1.45", "usage": {}},
                                    "decision": {"folder": PROCESSED, "arithmetic": {"lines_match": True}, "reason_codes": []}})
    repo.mark_routed(jid)
    with sqlite3.connect(db_path) as db:
        db.execute("DROP TABLE revalidation_history")
        db.execute("DROP TABLE extraction_supplements")

    # Read-only WorkspaceAnalytics must succeed on pre-migration DB
    inv = WorkspaceAnalytics(db_path).inventory()
    assert len(inv) == 1 and inv[0]["processed_at_ms"] is not None

    # Re-opening InvoiceJobRepository migrates idempotently while preserving row verbatim
    migrated = InvoiceJobRepository(db_path)
    assert migrated.revalidation_history(jid) == []
    assert migrated.latest_discount_supplement(jid) is None
    assert migrated.processing_outcome(jid)["decision"]["folder"] == PROCESSED


# ---------------------------------------------------------------------------
# 7. Pre-push safety gates: plan binding, cross-DB recovery, retention parity,
#    native batch restriction evidence, and exact documented CLI commands
# ---------------------------------------------------------------------------

def _setup_two_workspace_env(tmp_path):
    now = int(time.time())
    root = tmp_path / "portal"
    drive_state = tmp_path / "drive-state.json"
    settings = RuntimeSettings(
        admin_email="admin@example.com", admin_password="AdminPassword123!",
        demo_email="reviewer@example.com", demo_password="ReviewerPassword123!",
        session_secret="s" * 40, enabled=True, retention_hours=24,
    )
    app = create_portal(root, settings=settings, clock=lambda: now)
    accounts = app.state.accounts.workspaces()
    admin_ws = next(w["workspace"] for w in accounts if w["role"] == "admin")
    rev_ws = next(w["workspace"] for w in accounts if w["role"] == "reviewer")
    (root / rev_ws).mkdir(parents=True, exist_ok=True)

    admin_repo = InvoiceJobRepository(drive_state.with_suffix(".sqlite"))
    rev_repo = InvoiceJobRepository(root / rev_ws / "jobs.sqlite")

    revalo_bytes = REVALO_PDF.read_bytes()
    revalo_ext = _base_v1(
        supplier_name="Revalo Event Hire", invoice_number="REH/26/500",
        line_items=[
            {"description": "Folding table hire", "quantity": "10", "unit_price": "3500.00", "amount": "35000.00"},
            {"description": "Projector hire", "quantity": "1", "unit_price": "26000.00", "amount": "26000.00"},
        ],
        subtotal="61000.00", tax_rate="7.5%", tax="4125.00", total="59125.00",
        review_required=True, review_reasons=["Invoice is marked as synthetic fixture - not payable"],
    )
    orig_v1_decision = {
        "version": 1, "folder": REVIEW,
        "arithmetic": {"lines_match": True, "subtotal_matches": True, "tax_matches": False, "total_matches": False},
        "reason_codes": ["ARITHMETIC_MISMATCH", "MODEL_REVIEW_REQUIRED"],
        "reasons": ["Invoice is marked as synthetic fixture - not payable"],
        "payment_restriction": None, "review_priority": "normal",
    }

    aj, _ = admin_repo.register_document("gmail", "gm-revalo", "1", revalo_bytes, filename="revalo.pdf")
    admin_repo.register_document("drive", "dr-revalo", "1", revalo_bytes, transfer=True)
    admin_repo.save_administrator_drive_original(aj, revalo_bytes)
    af = admin_repo.claim(aj, "w", now - 300, 600)
    admin_repo.start_submission(aj, "w", af, now - 290)
    admin_repo.record_extraction(
        aj, "w", af, now - 280, revalo_ext, request_id="req-adm-1", cost_ngn=None,
        outcome={"receipt": {"extraction": revalo_ext, "request_id": "req-adm-1", "cost_ngn": None, "usage": {}},
                 "decision": orig_v1_decision, "completed_at": now - 280},
    )
    admin_repo.mark_routed(aj)

    rj, _ = rev_repo.register_document("portal", "rev-1", "1", revalo_bytes, filename="rev-revalo.pdf")
    rf = rev_repo.claim(rj, "w", now - 200, 600)
    rev_repo.start_submission(rj, "w", rf, now - 190)
    rev_repo.record_extraction(
        rj, "w", rf, now - 180, revalo_ext, request_id="req-rev-1", cost_ngn="1.75",
        outcome={"receipt": {"extraction": revalo_ext, "request_id": "req-rev-1", "cost_ngn": "1.75", "usage": {}},
                 "decision": orig_v1_decision, "completed_at": now - 180},
    )
    rev_repo.mark_routed(rj)

    return root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj


def test_reviewed_plan_binding_rejects_missing_tampered_stale_and_routing_plans(tmp_path):
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    assert plan["plan_schema_version"] == PLAN_SCHEMA_VERSION
    assert plan["validation_version"] == VALIDATION_VERSION
    assert len(plan["plan_digest"]) == 64
    assert plan["plan_digest"] == compute_plan_digest(plan)
    assert len(plan["target_workspaces"]) == 2
    assert len(plan["canonical_inventory"]) == 2

    # 1. Missing plan or missing digest rejected with zero writes
    with pytest.raises(PlanValidationError, match="plan artifact is required"):
        revalidate_all(root=root, drive_state_file=drive_state, shared_admin=True, apply=True, settings=settings, clock=lambda: now)
    with pytest.raises(PlanValidationError, match="approved plan digest is required"):
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest="", drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)

    # 2. Tampered plan / modified digest / unsupported plan schema version rejected
    tampered = json.loads(json.dumps(plan))
    tampered["summary"]["eligible"] = 99
    with pytest.raises(PlanValidationError, match="digest mismatch"):
        apply_reviewed_plan(root=root, plan=tampered, approved_plan_digest=plan["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    with pytest.raises(PlanValidationError, match="does not match plan_digest"):
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest="0" * 64, drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    bad_ver = json.loads(json.dumps(plan))
    bad_ver["plan_schema_version"] = 99
    bad_ver["plan_digest"] = compute_plan_digest(bad_ver)
    with pytest.raises(PlanValidationError, match="Unsupported plan_schema_version"):
        apply_reviewed_plan(root=root, plan=bad_ver, approved_plan_digest=bad_ver["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)

    # 3. Unexpected routing changes rejected by default
    routing_plan = json.loads(json.dumps(plan))
    routing_plan["invoices"][0]["routing_change_required"] = True
    routing_plan["summary"]["routing_changes_required"] = 1
    routing_plan["plan_digest"] = compute_plan_digest(routing_plan)
    with pytest.raises(PlanValidationError, match="routing changes"):
        apply_reviewed_plan(root=root, plan=routing_plan, approved_plan_digest=routing_plan["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)

    # 4. Workspace identity mismatch rejected
    ws_mismatch = json.loads(json.dumps(plan))
    ws_mismatch["target_workspaces"][0]["workspace"] = "wrong-workspace"
    ws_mismatch["plan_digest"] = compute_plan_digest(ws_mismatch)
    with pytest.raises(PlanValidationError, match="preflight"):
        apply_reviewed_plan(root=root, plan=ws_mismatch, approved_plan_digest=ws_mismatch["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)

    # 5. Changed retention eligibility (reviewer expires between dry-run and apply!) rejected with ZERO writes across BOTH DBs
    with pytest.raises(PlanValidationError) as exc_ret:
        apply_reviewed_plan(
            root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
            drive_state_file=drive_state, shared_admin=True, settings=settings,
            clock=lambda: now + 25 * 3600,
        )
    assert any("retention/eligibility changed" in r for r in exc_ret.value.reasons)
    assert admin_repo.revalidation_history(aj) == []
    assert rev_repo.revalidation_history(rj) == []

    # 6. Changed outcome digest rejected with ZERO writes
    with sqlite3.connect(admin_repo.path) as db:
        raw_out = db.execute("SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (aj,)).fetchone()[0]
        modified_out = json.loads(raw_out)
        modified_out["extra_marker"] = True
        db.execute("UPDATE processing_outcomes SET outcome_json=? WHERE job_id=?", (json.dumps(modified_out), aj))
    with pytest.raises(PlanValidationError) as exc_out:
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    assert any("outcome changed" in r for r in exc_out.value.reasons)
    assert admin_repo.revalidation_history(aj) == []
    # Restore original outcome
    with sqlite3.connect(admin_repo.path) as db:
        db.execute("UPDATE processing_outcomes SET outcome_json=? WHERE job_id=?", (raw_out, aj))

    # 7. Changed document hash rejected with ZERO writes
    with sqlite3.connect(admin_repo.path) as db:
        orig_sha = db.execute("SELECT sha256 FROM invoice_jobs WHERE id=?", (aj,)).fetchone()[0]
        db.execute("UPDATE invoice_jobs SET sha256=? WHERE id=?", ("f" * 64, aj))
    with pytest.raises(PlanValidationError) as exc_sha:
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    assert any("Canonical invoice inventory changed" in r or "SHA-256" in r for r in exc_sha.value.reasons)
    with sqlite3.connect(admin_repo.path) as db:
        db.execute("UPDATE invoice_jobs SET sha256=? WHERE id=?", (orig_sha, aj))

    # 8. Changed canonical inventory (new job inserted after dry-run) rejected with ZERO writes
    admin_repo.register_document("portal", "extra-1", "1", RIVERMARK_PDF.read_bytes(), filename="extra.pdf")
    with pytest.raises(PlanValidationError) as exc_inv:
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"], drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    assert any("Canonical invoice inventory changed" in r for r in exc_inv.value.reasons)
    assert admin_repo.revalidation_history(aj) == []
    assert rev_repo.revalidation_history(rj) == []


def test_cross_database_partial_interruption_recovery_and_exact_cli_commands(tmp_path, capsys):
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)

    # Simulate interruption on second workspace (reviewer) after first workspace (admin) commits
    def fail_reviewer(role, workspace, db_path):
        if role == "reviewer":
            raise RuntimeError("Simulated disk interruption on reviewer workspace")

    partial = apply_reviewed_plan(
        root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
        drive_state_file=drive_state, shared_admin=True, settings=settings,
        clock=lambda: now, _workspace_hook=fail_reviewer,
    )
    assert partial["overall_status"] == "partially_applied"
    assert partial["transaction_boundary"] == "per_workspace_sqlite_atomic"
    statuses = {r["role"]: r["status"] for r in partial["per_workspace_results"]}
    assert statuses == {"admin": "applied", "reviewer": "failed"}
    assert len(admin_repo.revalidation_history(aj)) == 1
    assert len(rev_repo.revalidation_history(rj)) == 0

    # Safe idempotent continuation with the EXACT same reviewed plan recovers reviewer without duplicating admin!
    recovered = apply_reviewed_plan(
        root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
        drive_state_file=drive_state, shared_admin=True, settings=settings,
        clock=lambda: now + 30,
    )
    assert recovered["overall_status"] == "applied"
    rec_statuses = {r["role"]: r["status"] for r in recovered["per_workspace_results"]}
    assert rec_statuses == {"admin": "already_current", "reviewer": "applied"}
    assert len(admin_repo.revalidation_history(aj)) == 1
    assert len(rev_repo.revalidation_history(rj)) == 1

    # Verify exact documented CLI commands against a fresh isolated environment
    cli_dir = tmp_path / "cli_env"
    cli_dir.mkdir()
    c_root, c_drive, c_settings, c_now, _, _, c_adm, c_rev, c_aj, c_rj = _setup_two_workspace_env(cli_dir)
    plan_file = cli_dir / "reval-plan.json"

    # CLI Step 1: Dry-run with --plan-out
    rc_dry = revalidation_cli_main([
        "--root", str(c_root), "--drive-state-file", str(c_drive), "--plan-out", str(plan_file),
    ])
    assert rc_dry == 0
    assert plan_file.is_file()
    cli_plan = json.loads(plan_file.read_text(encoding="utf-8"))
    capsys.readouterr()

    # CLI Negative: --apply without --plan-file / --approve-plan-digest fails cleanly
    with pytest.raises(SystemExit) as exc_cli:
        revalidation_cli_main(["--root", str(c_root), "--drive-state-file", str(c_drive), "--apply"])
    assert exc_cli.value.code != 0

    # CLI Step 3: Explicit apply with --plan-file, --approve-plan-digest, and --actor
    rc_apply = revalidation_cli_main([
        "--root", str(c_root), "--drive-state-file", str(c_drive),
        "--apply", "--plan-file", str(plan_file),
        "--approve-plan-digest", cli_plan["plan_digest"], "--actor", "release-operator",
    ])
    assert rc_apply == 0
    apply_out = json.loads(capsys.readouterr().out)
    assert apply_out["overall_status"] == "applied"
    assert apply_out["actor"] == "release-operator"
    assert apply_out["summary"]["applied"] == 2

    # CLI Step 4: Idempotent replay returns already_current with 0 writes
    rc_replay = revalidation_cli_main([
        "--root", str(c_root), "--drive-state-file", str(c_drive),
        "--apply", "--plan-file", str(plan_file),
        "--approve-plan-digest", cli_plan["plan_digest"], "--actor", "release-operator",
    ])
    assert rc_replay == 0
    replay_out = json.loads(capsys.readouterr().out)
    assert replay_out["overall_status"] == "already_current"
    assert replay_out["summary"]["applied"] == 0


def test_non_drive_reviewer_retention_parity_scrubs_supplements_and_revalidation(tmp_path):
    now = int(time.time())
    root = tmp_path / "portal"
    settings = RuntimeSettings(
        admin_email="admin@example.com", admin_password="AdminPassword123!",
        demo_email="reviewer@example.com", demo_password="ReviewerPassword123!",
        session_secret="s" * 40, enabled=True, retention_hours=24,
    )
    app = create_portal(root, settings=settings, clock=lambda: now)
    rev_ws = next(w["workspace"] for w in app.state.accounts.workspaces() if w["role"] == "reviewer")
    (root / rev_ws).mkdir(parents=True, exist_ok=True)
    rev_repo = InvoiceJobRepository(root / rev_ws / "jobs.sqlite")

    pdf_bytes = REVALO_PDF.read_bytes()
    rj, _ = rev_repo.register_document("portal", "non-drive-1", "1", pdf_bytes, filename="revalo.pdf")
    rf = rev_repo.claim(rj, "w", now - 200, 600)
    rev_repo.start_submission(rj, "w", rf, now - 190)
    ext = _base_v1(subtotal="61000.00", tax="4125.00", total="59125.00")
    rev_repo.record_extraction(
        rj, "w", rf, now - 180, ext, request_id="req-nd-1", cost_ngn="1.75",
        outcome={"receipt": {"extraction": ext, "request_id": "req-nd-1", "cost_ngn": "1.75", "usage": {}},
                 "decision": {"version": 1, "folder": REVIEW, "arithmetic": {"tax_matches": False}, "reason_codes": ["ARITHMETIC_MISMATCH"], "reasons": []}},
    )
    rev_repo.mark_routed(rj)
    plan = build_revalidation_plan(root=root, drive_state_file=None, shared_admin=False, settings=settings, clock=lambda: now)
    apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"], drive_state_file=None, shared_admin=False, settings=settings, clock=lambda: now)
    assert len(rev_repo.revalidation_history(rj)) == 1
    assert rev_repo.latest_discount_supplement(rj) is not None

    # Expire via non-Drive fallback expire_portal_pdfs()
    with sqlite3.connect(rev_repo.path) as db:
        db.execute("UPDATE portal_documents SET created_at='2020-01-01 00:00:00' WHERE job_id=?", (rj,))
    expired_count = rev_repo.expire_portal_pdfs("2025-01-01 00:00:00")
    assert expired_count == 1
    assert rev_repo.revalidation_history(rj) == []
    assert rev_repo.latest_discount_supplement(rj) is None
    assert rev_repo.latest_payment_restriction_evidence(rj) is None
    assert rev_repo.processing_outcome(rj) == {"retention_expired": True}
    with sqlite3.connect(rev_repo.path) as db:
        assert db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (rj,)).fetchone()[0] is None
        assert db.execute("SELECT filename, length(document) FROM portal_documents WHERE job_id=?", (rj,)).fetchone() == ("Expired document", 0)

    # Expired reviewer record cannot be reconstructed by historical revalidation
    post_plan = build_revalidation_plan(root=root, drive_state_file=None, shared_admin=False, settings=settings, clock=lambda: now)
    assert post_plan["invoices"][0]["eligibility"] == "skipped_retention_expired"
    assert post_plan["invoices"][0]["supplier"] == "Expired document"


def test_native_batch_payment_restriction_preserved_after_cleared_pdf_and_fails_closed(tmp_path):
    not_payable_spec = json.loads((RELIABILITY_DIR / "not-payable-synthetic.json").read_text(encoding="utf-8"))
    not_payable_pdf = (RELIABILITY_DIR / "not-payable-synthetic.pdf").read_bytes()
    # Model intentionally OMITS NOT PAYABLE observation and returns review_required=False!
    model_silent_ext = dict(not_payable_spec["extraction"], review_required=False, review_reasons=[])
    settings = RuntimeSettings(admin_email="a@example.com", demo_email="r@example.com", live_inference=True, batch_enabled=True)

    for role, clear_staged in (("admin", False), ("reviewer", True)):
        sub = tmp_path / role
        sub.mkdir()
        repo = InvoiceJobRepository(sub / "jobs.sqlite")
        usage = UsageLedger(sub / "usage.sqlite", settings, lambda: 300)
        jid, _ = repo.register_document("portal", f"{role}-np-1", "1", not_payable_pdf, filename="np.pdf", mode="batch")

        def make_transport(job_num):
            def handler(request):
                if request.method == "POST" and request.url.path.endswith("/batches"):
                    return httpx.Response(200, json={"id": f"batch_np_{role}"})
                if request.method == "GET" and request.url.path.endswith(f"/batches/batch_np_{role}"):
                    return httpx.Response(200, json={
                        "id": f"batch_np_{role}", "status": "completed",
                        "request_counts": {"total": 1, "completed": 1, "failed": 0},
                        "cost": {"currency": "NGN", "amount": "0.87"},
                    })
                if request.method == "GET" and request.url.path.endswith(f"/batches/batch_np_{role}/results"):
                    line = json.dumps({
                        "custom_id": str(job_num),
                        "response": {
                            "status_code": 200, "request_id": f"req-np-{role}",
                            "body": {
                                "id": f"req-np-{role}", "model": "gemini-3.5-flash-lite",
                                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(model_silent_ext)}}],
                                "usage": {"prompt_tokens": 700, "completion_tokens": 250, "total_tokens": 950},
                            },
                        },
                    })
                    return httpx.Response(200, text=line + "\n")
                raise AssertionError(f"Unexpected {request.method} {request.url}")
            return handler

        ws_id = f"ws-{role}"
        with httpx.Client(transport=httpx.MockTransport(make_transport(jid))) as http:
            bridge = BridgeClient(client=http, api_key="k", base_url="https://bridge.example/v1",
                                  model="gemini-3.5-flash-lite", prompt=PROMPT_V2 + json.dumps(CATEGORIES))
            batches = NativeBatches(sub / "nb.sqlite", bridge, usage, lambda: 300)
            remote = batches.submit({"workspace": ws_id, "email": f"{role}@example.com", "role": role}, repo, [(jid, not_payable_pdf)])
            assert remote == f"batch_np_{role}"
            if clear_staged:
                # Simulate reviewer Drive handoff clearing staged SQLite PDF bytes BEFORE batch settlement!
                repo.clear_staged_pdf(jid)
                assert repo.original_pdf_bytes(jid) is None
                assert repo.latest_payment_restriction_evidence(jid)["has_not_payable"] is True
            assert batches.poll({ws_id: repo}) == 1

        out = repo.processing_outcome(jid)
        assert out["decision"]["folder"] == REVIEW
        assert "NOT_PAYABLE_MARKING" in out["decision"]["reason_codes"]
        assert out["decision"]["payment_restriction"] == "not_payable"
        assert out["decision"]["review_priority"] == "high"

    # Fail-closed check: if cleared-bytes reviewer batch item loses verified restriction evidence, must route to REVIEW!
    fail_sub = tmp_path / "fail_closed"
    fail_sub.mkdir()
    f_repo = InvoiceJobRepository(fail_sub / "jobs.sqlite")
    f_usage = UsageLedger(fail_sub / "usage.sqlite", settings, lambda: 400)
    clean_pdf = RIVERMARK_PDF.read_bytes()
    fj, _ = f_repo.register_document("portal", "rev-clean", "1", clean_pdf, filename="clean.pdf", mode="batch")

    def fail_handler(request):
        if request.method == "POST" and request.url.path.endswith("/batches"):
            return httpx.Response(200, json={"id": "batch_fail_closed"})
        if request.method == "GET" and request.url.path.endswith("/batches/batch_fail_closed"):
            return httpx.Response(200, json={"id": "batch_fail_closed", "status": "completed", "request_counts": {"total": 1, "completed": 1, "failed": 0}, "cost": {"currency": "NGN", "amount": "0.87"}})
        if request.method == "GET" and request.url.path.endswith("/batches/batch_fail_closed/results"):
            line = json.dumps({
                "custom_id": str(fj),
                "response": {"status_code": 200, "request_id": "req-fc", "body": {"id": "req-fc", "model": "gemini-3.5-flash-lite", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(_base_v1())}}], "usage": {"prompt_tokens": 700, "completion_tokens": 250, "total_tokens": 950}}},
            })
            return httpx.Response(200, text=line + "\n")
        raise AssertionError(f"Unexpected {request.method} {request.url}")

    with httpx.Client(transport=httpx.MockTransport(fail_handler)) as http:
        bridge = BridgeClient(client=http, api_key="k", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt=PROMPT_V2 + json.dumps(CATEGORIES))
        batches = NativeBatches(fail_sub / "nb.sqlite", bridge, f_usage, lambda: 400)
        assert batches.submit({"workspace": "ws-fc", "email": "r@example.com", "role": "reviewer"}, f_repo, [(fj, clean_pdf)]) == "batch_fail_closed"
        f_repo.clear_staged_pdf(fj)
        # Simulate missing/corrupted restriction evidence before settlement
        with sqlite3.connect(f_repo.path) as db:
            db.execute("DELETE FROM extraction_supplements WHERE job_id=?", (fj,))
        assert batches.poll({"ws-fc": f_repo}) == 1

    fc_out = f_repo.processing_outcome(fj)
    assert fc_out["decision"]["folder"] == REVIEW
    assert "AMBIGUOUS_FIELD" in fc_out["decision"]["reason_codes"]

def test_v2_plan_schema_binds_full_release_extraction_and_effective_decisions(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True,
                                   settings=settings, clock=lambda: now)

    assert plan["plan_schema_version"] == PLAN_SCHEMA_VERSION == 2
    assert len(plan["release_commit"]) in (40, 64)
    assert plan["release_commit"] == plan["release_commit"].lower()
    assert plan["plan_digest"] == compute_plan_digest(plan)

    item = next(x for x in plan["invoices"] if x["role"] == "admin" and x["job_id"] == aj)
    with sqlite3.connect(admin_repo.path) as db:
        raw_extraction = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (aj,)).fetchone()[0]
        outcome = json.loads(db.execute("SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (aj,)).fetchone()[0])
    assert item["extraction_sha256"] == hashlib.sha256(raw_extraction.encode("utf-8")).hexdigest()
    assert item["current_decision"] == outcome["decision"]
    assert item["current_decision_digest"] == hashlib.sha256(
        json.dumps(outcome["decision"], sort_keys=True, allow_nan=False).encode("utf-8")
    ).hexdigest()
    assert item["historical_original_decision"] == outcome.get("original_decision", outcome["decision"])


@pytest.mark.parametrize("bad_release", ["", "98dcd83815e2", "unknown", "f" * 39, "g" * 40])
def test_release_identity_rejects_missing_shortened_and_malformed(monkeypatch, bad_release):
    monkeypatch.setenv("SOURCE_COMMIT", bad_release)
    with pytest.raises(PlanValidationError, match="full 40- or 64-character"):
        _resolve_release_commit()


def test_release_identity_is_full_and_rejects_environment_without_git(monkeypatch):
    monkeypatch.setenv("SOURCE_COMMIT", "A" * 40)
    assert _resolve_release_commit() == "a" * 40
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)

    def no_git(*args, **kwargs):
        raise OSError("git metadata unavailable")

    monkeypatch.setattr("app.historical_revalidation.subprocess.check_output", no_git)
    with pytest.raises(PlanValidationError, match="identity is unavailable"):
        _resolve_release_commit()


def test_legacy_v3_plan_and_different_release_rejected_before_writes(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True,
                                   settings=settings, clock=lambda: now)
    legacy = json.loads(json.dumps(plan))
    legacy["plan_schema_version"] = 1
    legacy["plan_digest"] = compute_plan_digest(legacy)
    with pytest.raises(PlanValidationError, match="Unsupported plan_schema_version"):
        apply_reviewed_plan(root=root, plan=legacy, approved_plan_digest=legacy["plan_digest"],
                            drive_state_file=drive_state, shared_admin=True, settings=settings,
                            clock=lambda: now, allow_routing_changes=True)

    different = "b" * len(plan["release_commit"])
    monkeypatch.setenv("SOURCE_COMMIT", different)
    with pytest.raises(PlanValidationError, match="does not match the executing application"):
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
                            drive_state_file=drive_state, shared_admin=True, settings=settings,
                            clock=lambda: now, allow_routing_changes=True)
    assert admin_repo.revalidation_history(aj) == []
    assert rev_repo.revalidation_history(rj) == []


def test_extraction_change_with_same_normalized_outcome_rejected(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True,
                                   settings=settings, clock=lambda: now)
    with sqlite3.connect(admin_repo.path) as db:
        raw = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (aj,)).fetchone()[0]
        outcome_before = db.execute("SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (aj,)).fetchone()[0]
        semantically_identical_but_different_bytes = json.dumps(json.loads(raw), ensure_ascii=False, separators=(",", ":"))
        assert semantically_identical_but_different_bytes != raw
        db.execute("UPDATE invoice_jobs SET extraction_json=? WHERE id=?", (semantically_identical_but_different_bytes, aj))
        assert db.execute("SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (aj,)).fetchone()[0] == outcome_before

    with pytest.raises(PlanValidationError) as exc:
        apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
                            drive_state_file=drive_state, shared_admin=True, settings=settings,
                            clock=lambda: now, allow_routing_changes=True)
    assert any("extraction payload changed" in reason for reason in exc.value.reasons)
    assert admin_repo.revalidation_history(aj) == []
    assert rev_repo.revalidation_history(rj) == []


def test_extraction_hash_tamper_and_workspace_reassociation_rejected(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    # Make this a meaningful cross-workspace association attack even if the
    # fixture factory initially creates identical extraction payload bytes.
    with sqlite3.connect(rev_repo.path) as db:
        raw_reviewer = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (rj,)).fetchone()[0]
        reviewer_payload = json.loads(raw_reviewer)
        reviewer_payload["supplier_name"] = "Distinct Reviewer Fixture"
        db.execute("UPDATE invoice_jobs SET extraction_json=? WHERE id=?", (json.dumps(reviewer_payload, ensure_ascii=False), rj))
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True,
                                   settings=settings, clock=lambda: now)
    tampered = json.loads(json.dumps(plan))
    admin_item = next(x for x in tampered["invoices"] if x["role"] == "admin" and x["job_id"] == aj)
    admin_item["extraction_sha256"] = "0" * 64
    tampered["plan_digest"] = compute_plan_digest(tampered)
    with pytest.raises(PlanValidationError) as exc:
        apply_reviewed_plan(root=root, plan=tampered, approved_plan_digest=tampered["plan_digest"],
                            drive_state_file=drive_state, shared_admin=True, settings=settings,
                            clock=lambda: now, allow_routing_changes=True)
    assert any("extraction payload changed" in reason for reason in exc.value.reasons)

    reassociated = json.loads(json.dumps(plan))
    admin_invoice = next(x for x in reassociated["invoices"] if x["role"] == "admin")
    reviewer_invoice = next(x for x in reassociated["invoices"] if x["role"] == "reviewer")
    admin_invoice["extraction_sha256"], reviewer_invoice["extraction_sha256"] = reviewer_invoice["extraction_sha256"], admin_invoice["extraction_sha256"]
    reassociated["plan_digest"] = compute_plan_digest(reassociated)
    with pytest.raises(PlanValidationError) as exc_ws:
        apply_reviewed_plan(root=root, plan=reassociated, approved_plan_digest=reassociated["plan_digest"],
                            drive_state_file=drive_state, shared_admin=True, settings=settings,
                            clock=lambda: now, allow_routing_changes=True)
    assert any("extraction payload changed" in reason for reason in exc_ws.value.reasons)
    assert admin_repo.revalidation_history(aj) == []
    assert rev_repo.revalidation_history(rj) == []


def test_extraction_mutation_between_preflight_and_transaction_rolls_back_workspace(tmp_path, monkeypatch):
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)
    root, drive_state, settings, now, admin_ws, rev_ws, admin_repo, rev_repo, aj, rj = _setup_two_workspace_env(tmp_path)
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True,
                                   settings=settings, clock=lambda: now)
    with sqlite3.connect(admin_repo.path) as db:
        raw = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (aj,)).fetchone()[0]
    mutated = json.dumps(json.loads(raw), ensure_ascii=False, separators=(",", ":"))

    def mutate_after_preflight(role, workspace, db_path):
        if role == "admin":
            with sqlite3.connect(db_path) as db:
                db.execute("UPDATE invoice_jobs SET extraction_json=? WHERE id=?", (mutated, aj))

    result = apply_reviewed_plan(root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
                                 drive_state_file=drive_state, shared_admin=True, settings=settings,
                                 clock=lambda: now, allow_routing_changes=True,
                                 _workspace_hook=mutate_after_preflight)
    assert result["overall_status"] == "partially_applied"
    admin_result = next(x for x in result["per_workspace_results"] if x["role"] == "admin")
    assert "extraction payload changed concurrently" in admin_result["error"]
    assert admin_repo.revalidation_history(aj) == []
    assert admin_repo.merged_evidence_supplement(aj) is None
    reviewer_result = next(x for x in result["per_workspace_results"] if x["role"] == "reviewer")
    assert reviewer_result["status"] == "applied"
    assert len(rev_repo.revalidation_history(rj)) == 1


def test_historical_revalidation_plans_verified_v2_pre_tax_discount(tmp_path):
    fixture = ROOT / "evaluation" / "reliability_fixtures" / "percentage-discount-pretax.json"
    pdf_path = ROOT / "evaluation" / "reliability_fixtures" / "percentage-discount-pretax.pdf"
    extraction = json.loads(fixture.read_text(encoding="utf-8"))["extraction"]
    extraction["discounts"][0]["rate"] = "10"
    extraction["review_required"] = True
    extraction["review_reasons"] = ["Synthetic test document warning"]
    pdf_bytes = pdf_path.read_bytes()
    now = int(time.time())
    root = tmp_path / "portal"
    root.mkdir(parents=True)
    drive_state = tmp_path / "drive-state.json"
    settings = RuntimeSettings(synthetic_policy="review")
    repo = InvoiceJobRepository(drive_state.with_suffix(".sqlite"))
    job_id, _ = repo.register_document("drive", "verified-v2-discount", "1", pdf_bytes)
    repo.save_administrator_drive_original(job_id, pdf_bytes)
    fence = repo.claim(job_id, "test-worker", now - 10, 600)
    repo.start_submission(job_id, "test-worker", fence, now - 9)
    decision = decide(extraction, document_bytes=pdf_bytes, synthetic_policy_override="review")
    repo.record_extraction(
        job_id, "test-worker", fence, now, extraction, request_id="test-request", cost_ngn="0.00",
        outcome={"receipt": {"extraction": extraction, "request_id": "test-request", "cost_ngn": "0.00"},
                 "decision": decision},
    )
    repo.mark_routed(job_id)

    plan = build_revalidation_plan(
        root=root, drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now,
    )
    invoice = next(item for item in plan["invoices"] if item["job_id"] == job_id)
    discount = next(s for s in invoice["supplements_proposed"] if s["kind"] == "discount")
    assert discount["source"] == "verified_pdf_text"
    assert discount["verification_method"] == "pypdfium2_exact_line_parse"
    assert discount["discount_total"] == "10000.00"
    assert discount["discounts"][0]["rate"] == "10%"
    assert discount["discounts"][0]["application"] == "pre_tax"
    assert invoice["proposed_check_states"] == {
        "lines_match": "passed", "subtotal_matches": "passed", "discount_matches": "passed",
        "taxable_amount_matches": "passed", "tax_matches": "passed", "total_matches": "passed",
    }
    assert invoice["proposed_destination"] == REVIEW
    assert plan["summary"]["bridge_calls"] == 0
    assert plan["financial_reconciliation"]["additional_inference_cost_ngn"] == "0.00"
