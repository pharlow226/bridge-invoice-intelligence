"""Stage 9B.5: Historical V3 supplements, digest-bound V3 revalidation plan, and 7-invoice isolated snapshot simulation."""

import hashlib
import json
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.financial_normalization import extract_verified_pdf_discount, extract_verified_pdf_v3_supplement
from app.historical_revalidation import (
    PlanValidationError,
    apply_reviewed_plan,
    build_revalidation_plan,
    compute_plan_digest,
)
from app.invoice_policy import PROCESSED, REVIEW, VALIDATION_VERSION, decide
from app.job_repository import InvoiceJobRepository
from app.portal import create_portal
from app.runtime_settings import RuntimeSettings
from evaluation.reliability_fixtures.generate_fixtures import build_simple_pdf

ROOT = Path(__file__).resolve().parents[1]
RIVERMARK_PDF = ROOT / "evaluation/demo/clear-invoice.pdf"
ILAVON_PDF = ROOT / "evaluation/practice/documents/invoice-018.pdf"
REVALO_PDF = ROOT / "evaluation/practice/documents/invoice-015.pdf"
ZAVELI_PDF = ROOT / "evaluation/practice/documents/invoice-016.pdf"
AROVIA_PDF = ROOT / "evaluation/practice/documents/invoice-001.pdf"


def _v1_base(**overrides) -> dict:
    payload = {
        "supplier_name": "Rivermark Office Demo Ltd",
        "supplier_tax_id": "DEMO-TAX-005",
        "invoice_number": "DEMO-2026-005",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "NGN",
        "line_items": [
            {"description": "Document folders", "quantity": "4", "unit_price": "12500.00", "amount": "50000.00"},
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


def _build_rehearsal_pdf(supplier: str, inv_no: str, po_no: str, line_desc: str, qty: str, unit: str, amt: str,
                         vat: str, total: str, *, due_date: str | None = "24 December 2026") -> bytes:
    lines = [
        "Synthetic test document | Not payable",
        f"Supplier: {supplier}",
        f"Invoice Number: {inv_no}",
        "Invoice Date: 10 December 2026",
    ]
    if due_date:
        lines.append(f"Due Date: {due_date}")
    lines.extend([
        f"Purchase Order: {po_no}",
        f"Payment Reference: {inv_no}",
        "Currency: NGN",
        "Description Qty Unit Price Amount",
        f"{line_desc} {qty} {unit} {amt}",
        f"Subtotal: {amt}",
        f"VAT (7.5%): {vat}",
        f"Total: {total}",
    ])
    return build_simple_pdf(lines)


def test_verified_pdf_v3_supplement_extracts_zaveli_levy_and_never_balances_tavren():
    # Zaveli PDF explicitly prints VAT 7.5% 8025.00 AND Levy 2% 2140.00
    zaveli_v1 = _v1_base(
        supplier_name="Zaveli Web Studio", supplier_tax_id="TEST-TIN-016",
        invoice_number="ZWS-26-81", invoice_date="04/12/2026", due_date="18/12/2026",
        line_items=[
            {"description": "Website maintenance", "quantity": "2", "unit_price": "44000.00", "amount": "88000.00"},
            {"description": "Domain renewal", "quantity": "1", "unit_price": "19000.00", "amount": "19000.00"},
        ],
        subtotal="107000.00", tax_rate="7.5%", tax="10165.00", total="117165.00",
    )
    z_supp = extract_verified_pdf_v3_supplement(ZAVELI_PDF.read_bytes(), extraction=zaveli_v1, expected_currency="NGN")
    assert z_supp is not None
    assert len(z_supp["tax_components"]) == 2
    assert z_supp["tax_components"][0]["name"] == "VAT" and z_supp["tax_components"][0]["amount"] == "8025.00"
    assert z_supp["tax_components"][1]["name"] == "Levy" and z_supp["tax_components"][1]["amount"] == "2140.00"
    assert z_supp["date_disambiguation"]["invoice_date_iso"] == "2026-12-04"

    # Tavren PDF has only single VAT (7.5%): 7,500.00 on 80,000.00 subtotal -> NEVER fabricates a balancing 1,500 levy!
    tavren_pdf = _build_rehearsal_pdf(
        "Tavren Facility Services", "BII-20261210-E02-T01", "PO-DEMO-E02-01",
        "Facility maintenance", "2", "40,000.00", "80,000.00", "7,500.00", "87,500.00",
    )
    tavren_v1 = _v1_base(
        supplier_name="Tavren Facility Services", supplier_tax_id=None,
        invoice_number="BII-20261210-E02-T01", invoice_date="10 December 2026", due_date="24 December 2026",
        line_items=[{"description": "Facility maintenance", "quantity": "2", "unit_price": "40,000.00", "amount": "80,000.00"}],
        subtotal="80,000.00", tax_rate="7.5%", tax="7,500.00", total="87,500.00",
    )
    t_supp = extract_verified_pdf_v3_supplement(tavren_pdf, extraction=tavren_v1, expected_currency="NGN")
    assert t_supp is not None
    assert "tax_components" not in t_supp
    assert t_supp["purchase_order_number"] == "PO-DEMO-E02-01"
    assert t_supp["payment_reference"] == "BII-20261210-E02-T01"


def test_historical_v3_revalidation_7_admin_and_2_expired_reviewer_snapshot(tmp_path, monkeypatch):
    """Simulate the exact 9-invoice production baseline (7 Admin + 2 expired Reviewer + prior v2 history + ₦13.39 ledger)."""
    monkeypatch.setenv("ADMIN_SHARED_DRIVE_QUEUE", "true")
    drive_state = tmp_path / "drive-state.json"
    monkeypatch.setenv("DRIVE_STATE_FILE", str(drive_state))
    # Verify under allow_demo first so routing_changes_required == 0 (matching Rivermark's historical 03_Processed),
    # and also test default review policy routing-change gate separately!
    monkeypatch.setenv("INVOICE_SYNTHETIC_POLICY", "allow_demo")

    now = int(datetime(2026, 12, 11, 3, 0, 0, tzinfo=ZoneInfo("Africa/Lagos")).timestamp())
    root = tmp_path / "portal"
    settings = RuntimeSettings(
        admin_email="samuel@faloyesamuel.com", admin_password="AdminPassword123456!",
        demo_email="demo@faloyesamuel.com", demo_password="ReviewerPassword123!",
        live_inference=True,
        session_secret="s" * 40, enabled=True, retention_hours=24, synthetic_policy="allow_demo",
    )
    app = create_portal(root, settings=settings, clock=lambda: now)
    accounts = app.state.accounts.workspaces()
    admin_ws = next(a["workspace"] for a in accounts if a["role"] == "admin")
    rev_ws = next(a["workspace"] for a in accounts if a["role"] == "reviewer")
    (root / rev_ws).mkdir(parents=True, exist_ok=True)

    admin_repo = InvoiceJobRepository(drive_state.with_suffix(".sqlite"))
    rev_repo = InvoiceJobRepository(root / rev_ws / "jobs.sqlite")

    meridale_pdf = _build_rehearsal_pdf(
        "Meridale Print Works", "BII-20261210-E03-T01", "PO-DEMO-E03-01",
        "Printed brochures", "200", "350.00", "70,000.00", "5,250.00", "75,250.00", due_date=None,
    )
    tavren_pdf = _build_rehearsal_pdf(
        "Tavren Facility Services", "BII-20261210-E02-T01", "PO-DEMO-E02-01",
        "Facility maintenance", "2", "40,000.00", "80,000.00", "7,500.00", "87,500.00",
    )
    norvessa_pdf = _build_rehearsal_pdf(
        "Norvessa Office Supply", "BII-20261210-E01-T01", "PO-DEMO-E01-01",
        "Office stationery", "4", "12,500.00", "50,000.00", "3,750.00", "53,750.00",
    )

    admin_specs = [
        ("portal", "riv", RIVERMARK_PDF.read_bytes(), _v1_base(), "1.45", "direct", None, "req-1", PROCESSED),
        ("gmail", "ila", ILAVON_PDF.read_bytes(), _v1_base(
            supplier_name="Ilavon Uniform Works", supplier_tax_id="TEST-TIN-018", invoice_number="IU-018-B",
            invoice_date="04/12/2026", due_date=None,
            line_items=[{"description": "Workshop apron", "quantity": "9", "unit_price": "7200.00", "amount": "64800.00"}],
            subtotal="64800.00", tax_rate=None, tax=None, total="64800.00",
            missing_fields=["due_date", "tax_rate", "tax"], review_required=True,
            review_reasons=["Invoice is marked as synthetic fixture - not payable"],
        ), "1.51", "direct", None, "req-2", REVIEW),
        ("gmail", "rev", REVALO_PDF.read_bytes(), _v1_base(
            supplier_name="Revalo Event Hire", supplier_tax_id="TEST-TIN-015", invoice_number="REH/26/500",
            invoice_date="04/12/2026", due_date="18/12/2026",
            line_items=[
                {"description": "Folding table hire", "quantity": "10", "unit_price": "3500.00", "amount": "35000.00"},
                {"description": "Projector hire", "quantity": "1", "unit_price": "26000.00", "amount": "26000.00"},
            ],
            subtotal="61000.00", tax_rate="7.5%", tax="4125.00", total="59125.00",
            review_required=True, review_reasons=["Invoice is marked as synthetic fixture - not payable"],
        ), None, "batch", "batch_70b934b7", "req-3", REVIEW),
        ("gmail", "zav", ZAVELI_PDF.read_bytes(), _v1_base(
            supplier_name="Zaveli Web Studio", supplier_tax_id="TEST-TIN-016", invoice_number="ZWS-26-81",
            invoice_date="04/12/2026", due_date="18/12/2026",
            line_items=[
                {"description": "Website maintenance", "quantity": "2", "unit_price": "44000.00", "amount": "88000.00"},
                {"description": "Domain renewal", "quantity": "1", "unit_price": "19000.00", "amount": "19000.00"},
            ],
            subtotal="107000.00", tax_rate="7.5%", tax="10165.00", total="117165.00",
        ), "1.67", "direct", None, "req-4", REVIEW),
        ("gmail", "mer", meridale_pdf, _v1_base(
            supplier_name="Meridale Print Works", supplier_tax_id=None, invoice_number="BII-20261210-E03-T01",
            invoice_date="10 December 2026", due_date=None,
            line_items=[{"description": "Printed brochures", "quantity": "200", "unit_price": "350.00", "amount": "70,000.00"}],
            subtotal="70,000.00", tax_rate="7.5%", tax="5,250.00", total="75,250.00",
            missing_fields=["supplier_tax_id", "due_date"], review_required=True,
            review_reasons=["Missing supplier tax ID", "Missing due date"],
        ), "1.57", "direct", None, "req-5", REVIEW),
        ("gmail", "tav", tavren_pdf, _v1_base(
            supplier_name="Tavren Facility Services", supplier_tax_id=None, invoice_number="BII-20261210-E02-T01",
            invoice_date="10 December 2026", due_date="24 December 2026",
            line_items=[{"description": "Facility maintenance", "quantity": "2", "unit_price": "40,000.00", "amount": "80,000.00"}],
            subtotal="80,000.00", tax_rate="7.5%", tax="7,500.00", total="87,500.00",
            missing_fields=["supplier_tax_id"], review_required=True, review_reasons=["Missing supplier_tax_id"],
        ), "1.56", "direct", None, "req-6", REVIEW),
        ("gmail", "nor", norvessa_pdf, _v1_base(
            supplier_name="Norvessa Office Supply", supplier_tax_id=None, invoice_number="BII-20261210-E01-T01",
            invoice_date="10 December 2026", due_date="24 December 2026",
            line_items=[{"description": "Office stationery", "quantity": "4", "unit_price": "12,500.00", "amount": "50,000.00"}],
            subtotal="50,000.00", tax_rate="7.5%", tax="3,750.00", total="53,750.00",
            missing_fields=["supplier_tax_id"], review_required=True, review_reasons=["supplier_tax_id is missing"],
        ), "1.56", "direct", None, "req-7", REVIEW),
    ]

    ledger = app.state.usage
    saved_extractions_before: dict[int, str] = {}

    for idx, (src, tag, pdf_b, ext, cost, mode, batch_id, req_id, v2_folder) in enumerate(admin_specs, start=1):
        jid, _ = admin_repo.register_document(src, f"adm-{tag}", "1", pdf_b, filename=f"{tag}.pdf" if src == "portal" else None, mode=mode)
        if src != "portal":
            admin_repo.register_document("drive", f"drv-{tag}", "1", pdf_b, transfer=True)
            admin_repo.save_administrator_drive_original(jid, pdf_b)
        fence = admin_repo.claim(jid, "w", now - 5000, 600)
        admin_repo.start_submission(jid, "w", fence, now - 4990)
        v2_dec = {"version": 1, "validation_version": 2, "folder": v2_folder, "arithmetic": {"lines_match": True}, "reason_codes": [] if v2_folder == PROCESSED else ["NOT_PAYABLE_MARKING"], "reasons": []}
        outcome = {
            "receipt": {"extraction": ext, "model": "gemini-3.5-flash-lite", "request_id": req_id, "cost_ngn": cost, "usage": {"prompt_tokens": 800, "completion_tokens": 320, "total_tokens": 1120}},
            "original_decision": v2_dec,
            "decision": v2_dec,
            "completed_at": now - 4900,
        }
        if batch_id:
            outcome["batch_id"] = batch_id
        admin_repo.record_extraction(jid, "w", fence, now - 4900, ext, request_id=req_id, cost_ngn=cost, outcome=outcome)
        admin_repo.mark_routed(jid)

        # Pre-seed existing v2 revalidation history row + existing Revalo discount supplement (matching production f372530!)
        sha = hashlib.sha256(pdf_b).hexdigest()
        supp_id = None
        if tag == "rev":
            disc = extract_verified_pdf_discount(pdf_b, expected_currency="NGN")
            supp_id, _ = admin_repo.save_supplement(
                job_id=jid, workspace=admin_ws, sha256=sha, kind="discount", source="verified_pdf_text",
                page=disc["page"], supporting_text=disc["supporting_text"],
                verification_method=disc["verification_method"],
                payload={"discounts": disc["discounts"], "discount_total": disc["discount_total"]},
                recorded_at=now - 3000, correction_version=1,
            )
        with sqlite3.connect(admin_repo.path) as db:
            db.execute(
                """INSERT INTO revalidation_history
                   (job_id, workspace, sha256, validation_version, revalidated_at,
                    previous_decision_json, new_decision_json, evidence_json, supplement_id, idempotency_key)
                   VALUES (?,?,?,2,?,?,?,?,?,?)""",
                (jid, admin_ws, sha, now - 3000, json.dumps(v2_dec), json.dumps(v2_dec), "{}", supp_id, f"v2-hist-{jid}"),
            )
            saved_extractions_before[jid] = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (jid,)).fetchone()[0]

        # Seed usage.sqlite to exact ₦10.19 admin total across 7 attempts (7,840 tokens)
        tok = 1120
        ledger.record_admin_response(
            workspace=admin_ws, account=settings.admin_email, job=jid, source=src, mode=mode,
            receipt={"request_id": req_id, "cost_ngn": cost, "model": "gemini-3.5-flash-lite",
                     "usage": {"prompt_tokens": 800, "completion_tokens": 320, "total_tokens": tok}},
            timestamp=now - 4900, batch_id=batch_id,
        )
        if batch_id:
            ledger.settle_batch_charge(
                workspace=admin_ws, account=settings.admin_email, role="admin", job=jid,
                batch_id=batch_id, request_id=req_id, amount=Decimal("0.87"), historical=True, apply=True,
            )

    # Seed 2 expired Reviewer tombstones (₦1.45 + ₦1.75 = ₦3.20; 1,122 + 1,122 = 2,244 tokens -> 10,084 total tokens, ₦13.39 total)
    for r_idx, (r_pdf, r_cost) in enumerate(((RIVERMARK_PDF.read_bytes(), "1.45"), (AROVIA_PDF.read_bytes(), "1.75")), start=1):
        rj, _ = rev_repo.register_document("portal", f"rev-exp-{r_idx}", "1", r_pdf, filename=f"exp-{r_idx}.pdf")
        rf = rev_repo.claim(rj, "w", now - 200000, 600)
        rev_repo.start_submission(rj, "w", rf, now - 199990)
        rev_repo.record_extraction(rj, "w", rf, now - 199900, _v1_base(), request_id=f"req-rev-{r_idx}", cost_ngn=r_cost,
                                   outcome={"receipt": {"extraction": _v1_base(), "request_id": f"req-rev-{r_idx}", "cost_ngn": r_cost, "usage": {}},
                                            "decision": {"folder": PROCESSED, "reason_codes": []}})
        rev_repo.mark_routed(rj)
        rev_repo.redact_reviewer_job(rj, settled=True)
        ledger.reserve(attempt=f"rev-att-{r_idx}", workspace=rev_ws, account=settings.demo_email, job=rj,
                       model="gemini-3.5-flash-lite", source="portal", mode="direct", role="reviewer")
        ledger.record_response(f"rev-att-{r_idx}", {
            "request_id": f"req-rev-{r_idx}", "cost_ngn": r_cost, "model": "gemini-3.5-flash-lite",
            "usage": {"prompt_tokens": 800, "completion_tokens": 322, "total_tokens": 1122},
        })

    usage_bytes_before = (root / "usage.sqlite").read_bytes()

    # 1. Build V3 dry-run plan under allow_demo -> 0 routing changes
    plan = build_revalidation_plan(root=root, drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)
    assert plan["validation_version"] == 3 == VALIDATION_VERSION
    assert plan["summary"]["canonical_total"] == 9
    assert plan["summary"]["admin_total"] == 7
    assert plan["summary"]["reviewer_total"] == 2
    assert plan["summary"]["eligible"] == 7
    assert plan["summary"]["skipped_retention_expired"] == 2
    assert plan["summary"]["routing_changes_required"] == 0
    assert plan["summary"]["bridge_calls"] == 0
    assert plan["financial_reconciliation"]["platform_expenditure_ngn"] == "13.39"
    assert plan["financial_reconciliation"]["admin_expenditure_ngn"] == "10.19"
    assert plan["financial_reconciliation"]["reviewer_expenditure_ngn"] == "3.20"
    assert plan["financial_reconciliation"]["inference_attempts"] == 9
    assert plan["financial_reconciliation"]["total_tokens"] == 10084

    by_job = {item["job_id"]: item for item in plan["invoices"] if item["role"] == "admin"}
    # #1 Rivermark: SYNTHETIC classification
    assert by_job[1]["document_classification"] == "SYNTHETIC"
    assert by_job[1]["proposed_destination"] == PROCESSED
    # #2 Ilavon: absent tax status, lines & subtotal passed, tax & total uncheckable
    assert by_job[2]["tax_status"] == "absent"
    assert by_job[2]["proposed_check_states"]["lines_match"] == "passed"
    assert by_job[2]["proposed_check_states"]["tax_matches"] == "uncheckable"
    # #3 Revalo: 6 checks passed via preserved v2 discount supplement + v3 sibling-date disambiguation (2026-12-04)
    assert all(v == "passed" for v in by_job[3]["proposed_check_states"].values())
    assert by_job[3]["proposed_decision"]["normalized_dates"]["iso"]["invoice_date"] == "2026-12-04"
    # #4 Zaveli: VAT 8,025 + Levy 2,140 = 10,165 -> ALL financial checks PASS (₦0.00 discrepancy!) while Not Payable keeps REVIEW!
    assert by_job[4]["proposed_check_states"]["tax_components_match"] == "passed"
    assert by_job[4]["proposed_check_states"]["tax_matches"] == "passed"
    assert by_job[4]["proposed_check_states"]["total_matches"] == "passed"
    assert "ARITHMETIC_MISMATCH" not in by_job[4]["proposed_reason_codes"]
    assert "NOT_PAYABLE_MARKING" in by_job[4]["proposed_reason_codes"]
    assert by_job[4]["proposed_destination"] == REVIEW
    # #5 Meridale: PO and payment_reference recovered
    assert by_job[5]["purchase_order_number"] == "PO-DEMO-E03-01"
    assert by_job[5]["payment_reference"] == "BII-20261210-E03-T01"
    # #6 Tavren: Genuine ₦1,500 VAT discrepancy PRESERVED + PO recovered + normalized missing TIN finding
    assert by_job[6]["proposed_check_states"]["tax_matches"] == "failed"
    assert "ARITHMETIC_MISMATCH" in by_job[6]["proposed_reason_codes"]
    assert by_job[6]["purchase_order_number"] == "PO-DEMO-E02-01"
    # #7 Norvessa: Consistent MISSING_SUPPLIER_TAX_ID finding + PO recovered
    assert by_job[7]["purchase_order_number"] == "PO-DEMO-E01-01"
    assert any(f["code"] == "MISSING_SUPPLIER_TAX_ID" and f["label"] == "Missing supplier tax ID"
               for f in by_job[7]["proposed_structured_findings"])

    # 2. Tampered plan rejected with 0 writes
    tampered = json.loads(json.dumps(plan))
    tampered["invoices"][3]["proposed_destination"] = PROCESSED
    with pytest.raises(PlanValidationError):
        apply_reviewed_plan(root=root, plan=tampered, approved_plan_digest=plan["plan_digest"],
                            drive_state_file=drive_state, shared_admin=True, settings=settings, clock=lambda: now)

    # 3. Apply reviewed V3 plan -> preserves byte-identical v1 extractions, preserves all 7 prior v2 history rows, adds 7 v3 history rows!
    applied = apply_reviewed_plan(
        root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
        drive_state_file=drive_state, shared_admin=True, actor="stage9b-test",
        settings=settings, clock=lambda: now,
    )
    assert applied["overall_status"] == "applied"
    assert applied["summary"]["applied"] == 7
    assert applied["summary"]["bridge_calls"] == 0

    for jid in range(1, 8):
        with sqlite3.connect(admin_repo.path) as db:
            raw_after = db.execute("SELECT extraction_json FROM invoice_jobs WHERE id=?", (jid,)).fetchone()[0]
        assert raw_after == saved_extractions_before[jid]
        hist = admin_repo.revalidation_history(jid)
        assert [h["validation_version"] for h in hist] == [2, 3]

    # Revalo keeps its prior discount supplement; the new sibling-date evidence is separate,
    # hash-bound to the same canonical PDF, and carries source provenance without duplication.
    revalo_supplements = admin_repo._latest_supplement_by_kind(3, "discount")
    revalo_v3 = admin_repo._latest_supplement_by_kind(3, "v3_evidence")
    assert revalo_supplements["discount_total"] == "6000.00"
    assert revalo_supplements["sha256"] == hashlib.sha256(REVALO_PDF.read_bytes()).hexdigest()
    assert revalo_v3["date_disambiguation"]["method"] == "verified_sibling_date"
    assert revalo_v3["sha256"] == hashlib.sha256(REVALO_PDF.read_bytes()).hexdigest()
    assert revalo_v3["source"] == "verified_pdf_text"
    assert admin_repo.merged_evidence_supplement(3)["discount_total"] == "6000.00"
    assert admin_repo.merged_evidence_supplement(3)["date_disambiguation"]["invoice_date_iso"] == "2026-12-04"

    # Expired reviewer records remain untouched tombstones
    for r_id in (1, 2):
        assert rev_repo.processing_outcome(r_id) == {"retention_expired": True}
        assert rev_repo.revalidation_history(r_id) == []

    # 4. Idempotent replay applies 0 rows
    replay = apply_reviewed_plan(
        root=root, plan=plan, approved_plan_digest=plan["plan_digest"],
        drive_state_file=drive_state, shared_admin=True, actor="stage9b-test",
        settings=settings, clock=lambda: now + 60,
    )
    assert replay["overall_status"] == "already_current"
    assert replay["summary"]["applied"] == 0
    assert replay["summary"]["supplements_recorded"] == 0
    for jid in range(1, 8):
        with sqlite3.connect(admin_repo.path) as db:
            count = db.execute("SELECT COUNT(*) FROM extraction_supplements WHERE job_id=?", (jid,)).fetchone()[0]
        assert count == (2 if jid == 3 else 1)

    # 5. Portal Details endpoint renders Zaveli's reconciled VAT + Levy with 0 discrepancies and Meridale's PO/Payment Ref!
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        assert client.post("/portal/login", headers={"Origin": "http://127.0.0.1:8766"},
                           json={"email": settings.admin_email, "password": settings.admin_password}).status_code == 204
        zav_detail = client.get("/portal/documents/drive-job:4").json()
        assert len(zav_detail["interpretation"]["tax_components"]) == 2
        assert zav_detail["interpretation"]["check_states"]["tax_components_match"] == "passed"
        assert zav_detail["interpretation"]["check_states"]["tax_matches"] == "passed"
        mer_detail = client.get("/portal/documents/drive-job:5").json()
        assert mer_detail["interpretation"]["purchase_order_number"] == "PO-DEMO-E03-01"
        assert mer_detail["interpretation"]["payment_reference"] == "BII-20261210-E03-T01"

    # 6. Under default INVOICE_SYNTHETIC_POLICY=review, Rivermark proposes 03_Processed -> 04_Human_Review (routing_changes_required=1),
    # which apply_reviewed_plan rejects unless allow_routing_changes=True is explicitly supplied!
    monkeypatch.setenv("INVOICE_SYNTHETIC_POLICY", "review")
    review_settings = RuntimeSettings(
        admin_email="samuel@faloyesamuel.com", admin_password="AdminPassword123456!",
        demo_email="demo@faloyesamuel.com", demo_password="ReviewerPassword123!",
        session_secret="s" * 40, enabled=True, retention_hours=24, synthetic_policy="review",
    )
    review_plan = build_revalidation_plan(
        root=root, drive_state_file=drive_state, shared_admin=True,
        settings=review_settings, clock=lambda: now + 120,
    )
    assert review_plan["synthetic_policy"] == "review"
    assert review_plan["summary"]["routing_changes_required"] == 1
    with pytest.raises(PlanValidationError, match="routing changes"):
        apply_reviewed_plan(
            root=root, plan=review_plan, approved_plan_digest=review_plan["plan_digest"],
            drive_state_file=drive_state, shared_admin=True, allow_routing_changes=False,
            settings=review_settings, clock=lambda: now + 120,
        )
