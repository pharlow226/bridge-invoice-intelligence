"""Regression tests for Reviewer workspace 24-hour expired document visibility and retention UX."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

from fastapi.testclient import TestClient

from app.job_repository import InvoiceJobRepository
from app.portal import LOCAL_ORIGIN, create_portal
from app.runtime_settings import RuntimeSettings

SAMPLE_PDF = (
    b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj\n"
    b"trailer << /Root 1 0 R >>\n%%EOF\n"
)


def _login(client: TestClient, email: str, password: str) -> None:
    response = client.post(
        "/portal/login",
        headers={"origin": LOCAL_ORIGIN},
        json={"email": email, "password": password},
    )
    assert response.status_code == 204


def _seed_routed_invoice(
    repo: InvoiceJobRepository,
    *,
    doc_id: str,
    pdf: bytes,
    filename: str,
    supplier: str,
    invoice_number: str,
    total: str,
    cost_ngn: str,
    received_iso: str,
) -> int:
    job_id, created = repo.register_document("portal", doc_id, "1", pdf, filename=filename)
    assert created is True
    with repo._connect() as db:
        db.execute("UPDATE portal_documents SET created_at=? WHERE job_id=?", (received_iso, job_id))
    fence = repo.claim(job_id, "worker", 100, 99)
    assert fence is not None
    assert repo.start_submission(job_id, "worker", fence, 100)
    extraction = {
        "supplier_name": supplier,
        "invoice_number": invoice_number,
        "invoice_date": "10 Dec 2026",
        "due_date": "24 Dec 2026",
        "currency": "NGN",
        "subtotal": total,
        "tax": "0.00",
        "tax_rate": "0%",
        "total": total,
        "category": "Office Supplies",
        "line_items": [{"description": "Item", "quantity": "1", "unit_price": total, "amount": total}],
        "missing_fields": [],
        "ambiguous_fields": [],
    }
    assert repo.record_extraction(job_id, "worker", fence, 101, extraction, cost_ngn=cost_ngn)
    outcome = {
        "receipt": {
            "extraction": extraction,
            "model": "gpt-4o-mini",
            "request_id": f"req-{job_id}",
            "usage": {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700},
            "latency_ms": 1200,
            "cost_ngn": cost_ngn,
        },
        "decision": {
            "folder": "03_Processed",
            "validation_version": 2,
            "arithmetic": {"lines": True, "subtotal": True, "tax": True, "total": True},
            "reason_codes": [],
            "reasons": [],
        },
    }
    with repo._connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO processing_outcomes (job_id, outcome_json) VALUES (?, ?)",
            (job_id, json.dumps(outcome)),
        )
    assert repo.mark_routed(job_id) is True
    return job_id


def test_expired_reviewer_documents_hidden_across_apis_while_preserving_accounting(tmp_path):
    """Expired reviewer documents disappear from all active views, CSV, and direct endpoints,
    while historical expenditure, attempts, allowances, and non-sensitive expired counts persist."""
    base_dt = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
    now = [base_dt.timestamp()]
    password = "private-retention-test-pw"
    settings = RuntimeSettings(
        admin_password=password,
        demo_password=password,
        retention_hours=24,
        live_inference=True,
    )
    app = create_portal(tmp_path, settings=settings, clock=lambda: now[0])

    rev_acct = next(w for w in app.state.accounts.workspaces() if w["role"] == "reviewer")
    rev_dir = tmp_path / rev_acct["workspace"]
    rev_dir.mkdir(parents=True, exist_ok=True)
    rev_repo = InvoiceJobRepository(rev_dir / "jobs.sqlite")

    # Seed two reviewer invoices uploaded 30 hours ago (expired) and one uploaded 2 hours ago (active).
    expired_iso = (base_dt - timedelta(hours=30)).strftime("%Y-%m-%d %H:%M:%S")
    active_iso = (base_dt - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")

    j1 = _seed_routed_invoice(
        rev_repo, doc_id="rev-exp-1", pdf=SAMPLE_PDF + b"\n%exp1", filename="secret-old-one.pdf",
        supplier="Old Rivermark Ltd", invoice_number="OLD-001", total="53750.00", cost_ngn="1.60",
        received_iso=expired_iso,
    )
    j2 = _seed_routed_invoice(
        rev_repo, doc_id="rev-exp-2", pdf=SAMPLE_PDF + b"\n%exp2", filename="secret-old-two.pdf",
        supplier="Old Arovia Ltd", invoice_number="OLD-002", total="42000.00", cost_ngn="1.60",
        received_iso=expired_iso,
    )
    j3 = _seed_routed_invoice(
        rev_repo, doc_id="rev-act-3", pdf=SAMPLE_PDF + b"\n%act3", filename="active-fresh.pdf",
        supplier="Fresh Active Supplier", invoice_number="ACT-003", total="25000.00", cost_ngn="1.50",
        received_iso=active_iso,
    )

    # Record historical usage in usage.sqlite for all 3 attempts (₦1.60 + ₦1.60 + ₦1.50 = ₦4.70).
    for job_id, minor, ts in (
        (j1, 160, (base_dt - timedelta(hours=30)).timestamp()),
        (j2, 160, (base_dt - timedelta(hours=30)).timestamp()),
        (j3, 150, (base_dt - timedelta(hours=2)).timestamp()),
    ):
        now[0] = ts
        attempt = f"rev-attempt-{job_id}"
        app.state.usage.reserve(
            attempt=attempt, workspace=rev_acct["workspace"], account=rev_acct["email"],
            job=job_id, model="gpt-4o-mini", source="portal", mode="direct", role="reviewer",
        )
        app.state.usage.record_response(
            attempt,
            {
                "model": "gpt-4o-mini",
                "request_id": f"req-rev-{job_id}",
                "usage": {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700},
                "cost_ngn": f"{minor / 100:.2f}",
            },
        )
    now[0] = base_dt.timestamp()

    # Also redact expired rows via local retention purge to test redacted tombstones alongside cutoff checks.
    cutoff_iso = (base_dt - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    assert rev_repo.expire_portal_pdfs(cutoff_iso) == 2

    with TestClient(app, base_url=LOCAL_ORIGIN) as reviewer:
        _login(reviewer, rev_acct["email"], password)

        # 1. /portal/state: only active invoice returned; expired_documents == 2; no leaked metadata.
        st = reviewer.get("/portal/state").json()
        assert st["active_documents"] == 1
        assert st["expired_documents"] == 2
        assert st["total"] == 1
        assert len(st["records"]) == 1
        assert st["records"][0]["document_id"] == "rev-act-3"
        expected_exp_ms = int((base_dt - timedelta(hours=2) + timedelta(hours=24)).timestamp() * 1000)
        assert st["records"][0]["expires_at_ms"] == expected_exp_ms
        assert st["usage"]["active_documents"] == 1
        assert st["usage"]["expired_documents"] == 2
        state_blob = json.dumps(st)
        for secret in ("Expired document", "secret-old-one.pdf", "Old Rivermark", "OLD-001", "Old Arovia", "OLD-002"):
            assert secret not in state_blob

        # Search for expired supplier / filename / "Expired document" returns 0 results.
        for q in ("Expired", "Rivermark", "Arovia", "OLD-001", "secret-old"):
            assert reviewer.get(f"/portal/state?q={q}").json()["total"] == 0
            assert reviewer.get(f"/portal/analytics/invoices?q={q}").json()["records"] == []

        # 2. /portal/analytics/overview: active unique == 1, expired_documents == 2,
        #    while historical usage preserves all 3 attempts (₦4.70 = 470 minor, 2100 tokens).
        ov = reviewer.get("/portal/analytics/overview").json()
        assert ov["totals"]["unique"] == 1
        assert ov["totals"]["expired_documents"] == 2
        assert ov["totals"]["usage"]["reported_minor"] == 470
        assert ov["totals"]["usage"]["direct_items"] == 3
        assert ov["totals"]["usage"]["total_tokens"] == 2100

        # 3. Secondary listing endpoints exclude expired documents.
        assert [r["job_id"] for r in reviewer.get("/portal/analytics/invoices").json()["records"]] == [j3]
        assert [r["job_id"] for r in reviewer.get("/portal/uploads/history").json()["records"]] == [j3]
        assert reviewer.get("/portal/duplicates").json()["records"] == []
        assert reviewer.get("/portal/executions/active").json()["records"] == []
        exec_hist = reviewer.get("/portal/executions/history").json()["records"]
        assert all(r["job_id"] == j3 for r in exec_hist)

        # 4. CSV export excludes expired rows completely.
        csv_text = reviewer.get("/portal/report").text
        assert "active-fresh.pdf" in csv_text
        for forbidden in ("Expired document", "secret-old-one.pdf", "secret-old-two.pdf", "OLD-001", "OLD-002"):
            assert forbidden not in csv_text

        # 5. Active document details expose expires_at_ms; expired documents/PDFs/traces return 404.
        active_detail = reviewer.get("/portal/documents/rev-act-3").json()
        assert active_detail["timestamps"]["expires_at_ms"] == expected_exp_ms
        assert reviewer.get("/portal/documents/rev-act-3/pdf").status_code == 200
        assert reviewer.get(f"/portal/traces/job:{j3}").status_code == 200

        for exp_doc, exp_job in (("rev-exp-1", j1), ("rev-exp-2", j2)):
            assert reviewer.get(f"/portal/documents/{exp_doc}").status_code == 404
            assert reviewer.get(f"/portal/documents/{exp_doc}/pdf").status_code == 404
            assert reviewer.get(f"/portal/traces/job:{exp_job}").status_code == 404

        # 6. Advance clock past j3's 24-hour window without running background purge yet:
        #    j3 must disappear IMMEDIATELY at query/API level while allowances & expenditure stay intact!
        now[0] = (base_dt + timedelta(hours=22, seconds=5)).timestamp()
        _login(reviewer, rev_acct["email"], password)

        st2 = reviewer.get("/portal/state").json()
        assert st2["active_documents"] == 0
        assert st2["expired_documents"] == 3
        assert st2["total"] == 0
        assert st2["records"] == []
        assert st2["usage"]["monthly_reported_minor"] == 470
        assert st2["usage"]["monthly_remaining_minor"] == 35000 - 470

        assert reviewer.get("/portal/documents/rev-act-3").status_code == 404
        assert reviewer.get("/portal/documents/rev-act-3/pdf").status_code == 404
        assert reviewer.get(f"/portal/traces/job:{j3}").status_code == 404

        csv_empty = reviewer.get("/portal/report").text.strip().splitlines()
        assert len(csv_empty) == 1  # Header row only; zero expired rows exported.

        ov2 = reviewer.get("/portal/analytics/overview").json()
        assert ov2["totals"]["unique"] == 0
        assert ov2["totals"]["expired_documents"] == 3
        assert ov2["totals"]["usage"]["reported_minor"] == 470

        # 7. Duplicate protection preserved: canonical SHA-256 job ID is still reused on re-upload.
        re_job, re_created = rev_repo.register_document("portal", "rev-dup-after-exp", "1", SAMPLE_PDF + b"\n%act3", filename="reupload.pdf")
        assert re_created is False
        assert re_job == j3


def test_administrator_retention_and_visibility_unaffected_by_reviewer_expiry(tmp_path):
    """Administrator invoices older than 24 hours remain fully visible in all views, Details, PDF, and CSV."""
    base_dt = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
    now = [base_dt.timestamp()]
    password = "private-admin-retention-pw"
    settings = RuntimeSettings(admin_password=password, demo_password=password, retention_hours=24)
    app = create_portal(tmp_path, settings=settings, clock=lambda: now[0])

    admin_acct = next(w for w in app.state.accounts.workspaces() if w["role"] == "admin")
    admin_dir = tmp_path / admin_acct["workspace"]
    admin_dir.mkdir(parents=True, exist_ok=True)
    admin_repo = InvoiceJobRepository(admin_dir / "jobs.sqlite")

    old_iso = (base_dt - timedelta(hours=72)).strftime("%Y-%m-%d %H:%M:%S")
    j_admin = _seed_routed_invoice(
        admin_repo, doc_id="adm-old-1", pdf=SAMPLE_PDF + b"\n%adm", filename="admin-72h-old.pdf",
        supplier="Admin Longterm Supplier", invoice_number="ADM-72H", total="87500.00", cost_ngn="1.56",
        received_iso=old_iso,
    )

    with TestClient(app, base_url=LOCAL_ORIGIN) as admin:
        _login(admin, admin_acct["email"], password)
        st = admin.get("/portal/state").json()
        assert st["active_documents"] == 1
        assert st["expired_documents"] == 0
        assert st["total"] == 1
        assert st["records"][0]["document_id"] == "adm-old-1"
        assert "expires_at_ms" not in st["records"][0]

        ov = admin.get("/portal/analytics/overview").json()
        assert ov["totals"]["unique"] == 1
        assert ov["totals"]["expired_documents"] == 0

        detail = admin.get("/portal/documents/adm-old-1").json()
        assert "expires_at_ms" not in detail["timestamps"]
        assert admin.get("/portal/documents/adm-old-1/pdf").status_code == 200
        assert admin.get(f"/portal/traces/job:{j_admin}").status_code == 200
        assert "admin-72h-old.pdf" in admin.get("/portal/report").text
