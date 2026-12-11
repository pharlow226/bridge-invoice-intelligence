"""Stage 9B.3: date normalization, centralized finding registry, PO and payment references."""

import csv
import io
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.financial_normalization import (
    normalize_date_display,
    normalize_date_iso,
    normalize_invoice_dates,
)
from app.finding_registry import FINDING_RULES, make_finding, normalize_finding_label
from app.invoice_interpretation import interpret_invoice
from app.invoice_policy import PROCESSED, REVIEW, VALIDATION_VERSION, decide
from app.job_repository import InvoiceJobRepository
from app.portal import create_portal
from app.runtime_settings import RuntimeSettings
from tests.test_stage9b_multitax import base


def test_date_normalization_iso_display_sibling_disambiguation_and_ambiguity():
    # Unambiguous formats
    assert normalize_date_iso("2026-12-31") == "2026-12-31"
    assert normalize_date_display("2026-12-31") == "31 Dec 2026"
    assert normalize_date_iso("10 December 2026") == "2026-12-10"
    assert normalize_date_display("10 December 2026") == "10 Dec 2026"
    assert normalize_date_iso("18/12/2026") == "2026-12-18"
    assert normalize_date_display("18/12/2026") == "18 Dec 2026"

    # Standalone ambiguous numeric date is NEVER guessed
    assert normalize_date_iso("04/12/2026") is None
    assert normalize_date_display("04/12/2026") == "04/12/2026"
    standalone = normalize_invoice_dates("04/12/2026", None)
    assert standalone["iso"]["invoice_date"] is None
    assert standalone["display"]["invoice_date"] == "04/12/2026"
    assert standalone["ambiguous_dates"] == ["invoice_date"]

    # Revalo & Zaveli verified sibling-date evidence: 04/12/2026 paired with 18/12/2026 -> DMY -> 04 Dec 2026
    sibling_dmy = normalize_invoice_dates("04/12/2026", "18/12/2026")
    assert sibling_dmy["iso"] == {"invoice_date": "2026-12-04", "due_date": "2026-12-18"}
    assert sibling_dmy["display"] == {"invoice_date": "04 Dec 2026", "due_date": "18 Dec 2026"}
    assert sibling_dmy["resolution"]["inferred_order"] == "DMY"
    assert sibling_dmy["ambiguous_dates"] == []

    # Conflicting sibling date conventions remain unguessed
    conflicting = normalize_invoice_dates("04/12/2026", "12/25/2026")
    assert conflicting["iso"]["due_date"] == "2026-12-25"
    # Second date proves MDY -> 04/12/2026 resolves under MDY only when unambiguous MDY sibling exists;
    # if TWO conflicting unambiguous siblings existed (18/12 and 12/25), neither order is inferred:
    both_unambig_conflict = normalize_invoice_dates("18/12/2026", "12/25/2026")
    assert both_unambig_conflict["resolution"]["inferred_order"] is None

    # Both numeric dates ambiguous -> neither guessed
    both_ambig = normalize_invoice_dates("04/10/2026", "05/11/2026")
    assert both_ambig["iso"] == {"invoice_date": None, "due_date": None}
    assert both_ambig["ambiguous_dates"] == ["invoice_date", "due_date"]


def test_centralized_finding_registry_normalizes_missing_tin_and_separates_ai_observations():
    assert VALIDATION_VERSION == 3
    for variant in (
        "Missing supplier tax ID",
        "Missing supplier_tax_id",
        "supplier_tax_id is missing",
        "absent supplier_tax_id",
    ):
        assert normalize_finding_label(variant) == "Missing supplier tax ID"

    # Three invoices with different AI review_reasons wording produce identical authoritative finding
    for ai_text in ("Missing supplier tax ID", "Missing supplier_tax_id", "supplier_tax_id is missing"):
        raw = base(
            tax_components=[], tax_rate="7.5%", subtotal="50,000.00", tax="3,750.00", total="53,750.00",
            line_items=[{"description": "Stationery", "quantity": "4", "unit_price": "12,500.00", "amount": "50,000.00"}],
            supplier_tax_id=None, missing_fields=["supplier_tax_id"],
            review_required=True, review_reasons=[ai_text],
        )
        dec = decide(raw)
        codes = [f["code"] for f in dec["findings"]]
        labels = [f["label"] for f in dec["findings"]]
        assert "MISSING_SUPPLIER_TAX_ID" in codes
        assert "Missing supplier tax ID" in labels
        # Original AI observation preserved separately for provenance
        assert dec["ai_observations"] == [ai_text]
        interp = interpret_invoice({"receipt": {"extraction": raw}, "decision": dec}, "routed", "direct")
        assert interp["backend_findings"] == ["Missing supplier tax ID"]


def test_finding_registry_distinguishes_all_required_conditions():
    required_codes = {
        "MISSING_TAX_INFORMATION",
        "INCOMPLETE_TAX_COMPONENT_EXTRACTION",
        "TAX_CALCULATION_DISCREPANCY",
        "AGGREGATE_TAX_DISCREPANCY",
        "TAX_EXEMPTION_DECLARED",
        "SYNTHETIC_DOCUMENT_CLASSIFICATION",
        "NOT_PAYABLE_MARKING",
        "AMBIGUOUS_DATE",
        "MISSING_MANDATORY_FIELDS",
        "MISSING_SUPPLIER_TAX_ID",
    }
    assert required_codes <= set(FINDING_RULES)

    # Ilavon-like missing tax -> MISSING_TAX_INFORMATION + subtotal_equals_total
    ilavon = base(
        tax_components=[], tax_rate=None, tax=None, tax_status="absent",
        subtotal="64800.00", total="64800.00", invoice_date="04/12/2026", due_date=None,
        line_items=[{"description": "Apron", "quantity": "9", "unit_price": "7200.00", "amount": "64800.00"}],
    )
    dec_i = decide(ilavon)
    i_codes = {f["code"] for f in dec_i["findings"]}
    assert {"MISSING_TAX_INFORMATION", "MISSING_DUE_DATE", "AMBIGUOUS_DATE"} <= i_codes
    assert dec_i["subtotal_equals_total"] is True

    # Aggregate tax discrepancy vs tax calculation discrepancy
    agg_mismatch = base(tax="10000.00", total="117000.00")
    dec_agg = decide(agg_mismatch)
    assert "AGGREGATE_TAX_DISCREPANCY" in {f["code"] for f in dec_agg["findings"]}

    tavren = base(
        tax_components=[], tax_rate="7.5%", subtotal="80,000.00", tax="7,500.00", total="87,500.00",
        line_items=[{"description": "Maint", "quantity": "2", "unit_price": "40,000.00", "amount": "80,000.00"}],
    )
    dec_tav = decide(tavren)
    assert "TAX_CALCULATION_DISCREPANCY" in {f["code"] for f in dec_tav["findings"]}

    # AI prose wording alone cannot escalate review_priority to high without NOT_PAYABLE_MARKING
    prose = base(tax_components=[], tax_rate="7.5%", subtotal="50000.00", tax="3750.00", total="53750.00",
                 line_items=[{"description": "Item", "quantity": "1", "unit_price": "50000.00", "amount": "50000.00"}],
                 review_required=True, review_reasons=["URGENT CRITICAL HIGH SEVERITY"])
    dec_prose = decide(prose)
    assert dec_prose["review_priority"] == "normal"


def test_optional_po_and_payment_reference_preserved_exposed_in_details_csv_and_search(tmp_path):
    now = int(datetime(2026, 12, 10, 9, 0, 0, tzinfo=ZoneInfo("Africa/Lagos")).timestamp())
    root = tmp_path / "portal"
    settings = RuntimeSettings(
        admin_email="admin@example.com", admin_password="AdminPassword123!",
        demo_email="reviewer@example.com", demo_password="ReviewerPassword123!",
        session_secret="s" * 40, enabled=True,
    )
    app = create_portal(root, settings=settings, clock=lambda: now)
    admin_ws = next(a["workspace"] for a in app.state.accounts.workspaces() if a["role"] == "admin")
    (root / admin_ws).mkdir(parents=True, exist_ok=True)
    repo = InvoiceJobRepository(root / admin_ws / "jobs.sqlite")

    # 1. Absence of PO / payment_reference does NOT trigger Human Review
    clean_v3 = base(
        tax_components=[], tax_rate="7.5%", subtotal="50000.00", tax="3750.00", total="53750.00",
        line_items=[{"description": "Folders", "quantity": "4", "unit_price": "12500.00", "amount": "50000.00"}],
        purchase_order_number=None, payment_reference=None,
    )
    assert decide(clean_v3)["folder"] == PROCESSED

    # 2. Punctuation and leading zeros preserved verbatim in Details, Search, and CSV
    meridale_v3 = dict(
        clean_v3,
        invoice_number="BII-20261210-E03-T01",
        invoice_date="04/12/2026",
        due_date="18/12/2026",
        purchase_order_number="PO-0042/DEMO-E03-01",
        payment_reference="00098-BII-20261210-E03-T01",
    )
    dec = decide(meridale_v3)
    assert dec["folder"] == PROCESSED
    assert dec["purchase_order_number"] == "PO-0042/DEMO-E03-01"
    assert dec["payment_reference"] == "00098-BII-20261210-E03-T01"
    assert dec["normalized_dates"]["iso"]["invoice_date"] == "2026-12-04"

    pdf_bytes = (Path(__file__).resolve().parents[1] / "evaluation/reliability_fixtures/cendrix-multi-item.pdf").read_bytes()
    jid, _ = repo.register_document("portal", "po-doc-1", "1", pdf_bytes, filename="meridale.pdf")
    fence = repo.claim(jid, "w", now - 60, 300)
    repo.start_submission(jid, "w", fence, now - 50)
    repo.record_extraction(
        jid, "w", fence, now - 40, meridale_v3, request_id="req-po-1", cost_ngn="1.57",
        outcome={"receipt": {"extraction": meridale_v3, "request_id": "req-po-1", "cost_ngn": "1.57", "usage": {}},
                 "decision": dec, "completed_at": now - 40},
    )
    repo.mark_routed(jid)
    orig_ts = sqlite3.connect(repo.path).execute("SELECT created_at FROM job_transitions WHERE job_id=?", (jid,)).fetchall()

    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        assert client.post("/portal/login", headers={"Origin": "http://127.0.0.1:8766"},
                           json={"email": "admin@example.com", "password": "AdminPassword123!"}).status_code == 204
        state_resp = client.get("/portal/state?q=PO-0042/DEMO-E03-01").json()
        assert state_resp["total"] == 1
        rec = state_resp["records"][0]
        assert rec["purchase_order_number"] == "PO-0042/DEMO-E03-01"
        assert rec["payment_reference"] == "00098-BII-20261210-E03-T01"
        assert rec["display_invoice_date"] == "04 Dec 2026"

        detail = client.get(f"/portal/documents/{rec['document_id']}").json()
        assert detail["interpretation"]["purchase_order_number"] == "PO-0042/DEMO-E03-01"
        assert detail["interpretation"]["payment_reference"] == "00098-BII-20261210-E03-T01"
        assert detail["interpretation"]["normalized_dates"]["invoice_date"] == "04 Dec 2026"
        assert detail["interpretation"]["normalized_dates"]["invoice_date_iso"] == "2026-12-04"
        assert detail["interpretation"]["invoice"]["invoice_date"] == "04/12/2026"  # Original preserved!

        rows = list(csv.DictReader(io.StringIO(client.get("/portal/report").text)))
        assert len(rows) == 1
        assert rows[0]["Purchase order"] == "PO-0042/DEMO-E03-01"
        assert rows[0]["Payment reference"] == "00098-BII-20261210-E03-T01"

    # Processing / transition timestamps untouched by rendering
    after_ts = sqlite3.connect(repo.path).execute("SELECT created_at FROM job_transitions WHERE job_id=?", (jid,)).fetchall()
    assert after_ts == orig_ts
