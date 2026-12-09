from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.portal import LOCAL_ORIGIN, MAX_FILE, create_portal
from app.runtime_settings import RuntimeSettings

SAMPLE = Path(__file__).resolve().parents[1] / "evaluation/demo/clear-invoice.pdf"
PASSWORD = "local-test-password-only"
ORIGIN = {"origin": LOCAL_ORIGIN}


@pytest.fixture
def portal(tmp_path):
    app = create_portal(tmp_path / "portal")
    for name, role in (("reviewer", "reviewer"), ("second", "reviewer"), ("admin", "admin")):
        app.state.accounts.provision(name + "@example.test", PASSWORD, role)
    return app


def login(client, name="reviewer"):
    response = client.post("/portal/login", headers=ORIGIN,
                           json={"email": name + "@example.test", "password": PASSWORD})
    assert response.status_code == 204
    assert "HttpOnly" in response.headers["set-cookie"]
    csrf = client.get("/portal/state").json()["csrf"]
    return {**ORIGIN, "x-csrf-token": csrf}


def test_login_role_logout_and_request_protection(portal):
    with TestClient(portal, base_url=LOCAL_ORIGIN) as client:
        assert client.get("/").status_code == 200
        assert "/portal" in client.get("/").text
        assert client.get("/portal/state").status_code == 401
        assert client.post("/portal/login", json={"email": "reviewer@example.test",
                                                  "password": PASSWORD}).status_code == 403
        headers = login(client)
        assert client.get("/portal/settings").status_code == 403
        assert client.post("/portal/sample", headers=ORIGIN).status_code == 403
        assert client.post("/portal/logout", headers=headers).status_code == 204
        assert client.get("/portal/state").status_code == 401
        login(client, "admin")
        assert client.get("/portal/settings").status_code == 200


def test_workspace_isolation_dedup_and_persisted_pdf(portal, monkeypatch):
    from app.bridge_client import BridgeClient

    def forbid_inference(*args, **kwargs):
        pytest.fail("Reading invoice details must not submit inference")

    monkeypatch.setattr(BridgeClient, "complete", forbid_inference)
    with TestClient(portal, base_url=LOCAL_ORIGIN) as first, TestClient(portal, base_url=LOCAL_ORIGIN) as second:
        headers = login(first)
        login(second, "second")
        result = first.post("/portal/upload", headers=headers, data={"authorized": "yes"}, files=[
            ("files", ("=formula.pdf", SAMPLE.read_bytes(), "application/pdf")),
            ("files", ("../../invoice.pdf", SAMPLE.read_bytes(), "application/octet-stream")),
        ])
        assert result.status_code == 200, result.text
        queued = result.json()["queued"]
        assert queued[0]["job_id"] == queued[1]["job_id"]
        assert [row["new_job"] for row in queued] == [True, False]
        records = first.get("/portal/state").json()["records"]
        assert [r["filename"] for r in records] == ["=formula.pdf"]
        history = first.get("/portal/uploads/history").json()["records"]
        assert [(r["filename"], r["category"]) for r in history] == [
            ("invoice.pdf", "duplicate"), ("=formula.pdf", "original")]
        assert second.get("/portal/uploads/history").json()["records"] == []
        doc_id = records[0]["document_id"]
        assert first.get(f"/portal/documents/{doc_id}/pdf").content == SAMPLE.read_bytes()
        preview = first.get(f"/portal/documents/{doc_id}/pdf?preview=true")
        assert preview.content == SAMPLE.read_bytes()
        assert preview.headers["content-disposition"].startswith("inline")
        assert second.get(f"/portal/documents/{doc_id}/pdf?preview=true").status_code == 404
        assert first.get(f"/portal/documents/{doc_id}").json()["interpretation"]["status"] == "Waiting for a result"
        markup = first.get("/portal").text
        assert '<details id="invoiceTechnical"><summary>Advanced technical details</summary>' in markup
        assert '<details id="traceTechnical"><summary>Technical execution timeline</summary>' in markup
        assert "No invoice analysis has been saved" in first.get(f"/portal/documents/{doc_id}").json()["interpretation"]["summary"]
        assert second.get(f"/portal/documents/{doc_id}").status_code == 404
        assert second.get(f"/portal/documents/{doc_id}/pdf").status_code == 404
        assert second.get("/portal/state").json()["records"] == []
        assert "'=formula.pdf" in first.get("/portal/report").text
        assert "invoice.pdf" not in second.get("/portal/report").text


@pytest.mark.parametrize("role", ["reviewer", "admin"])
def test_mixed_upload_preserves_pending_canonical_job(portal, role):
    with TestClient(portal, base_url=LOCAL_ORIGIN) as client:
        headers = login(client, role)
        content = SAMPLE.read_bytes()
        response = client.post("/portal/upload", headers=headers, data={"authorized": "yes"}, files=[
            ("files", ("original.pdf", content, "application/pdf")),
            ("files", ("duplicate.pdf", content, "application/pdf")),
            ("files", ("invalid.pdf", b"invalid", "application/pdf")),
        ])
        assert response.status_code == 200
        accepted = response.json()
        new, duplicate = accepted["queued"]
        assert new["new_job"] and not duplicate["new_job"]
        assert new["job_id"] == duplicate["job_id"]
        assert duplicate["existing"]["source"] == "portal"
        assert duplicate["existing"]["state"] == "queued"
        assert accepted["rejected"][0]["filename"] == "invalid.pdf"
        doc_id = duplicate["existing"]["document_id"]
        intake = client.get(f"/portal/documents/{doc_id}").json()["interpretation"]["intake_history"]
        assert intake == {"original_source": "portal", "counts": [
            {"category": "duplicate", "source": "portal", "count": 1}
        ]}


def test_file_validation_and_opt_in(portal):
    import pypdfium2 as pdfium
    import io

    with pdfium.PdfDocument.new() as pdf:
        for _ in range(6):
            pdf.new_page(100, 100).close()
        buffer = io.BytesIO()
        pdf.save(buffer)
    with TestClient(portal, base_url=LOCAL_ORIGIN) as client:
        headers = login(client)
        cases = [(b"not a PDF", True, 422), (buffer.getvalue(), True, 422),
                 (b"x" * (MAX_FILE + 1), True, 413), (SAMPLE.read_bytes(), False, 400)]
        for document, authorized, status in cases:
            response = client.post("/portal/upload", headers=headers,
                                   data={"authorized": "yes" if authorized else "no"},
                                   files={"files": ("sample.pdf", document, "application/pdf")})
            assert response.status_code == status, response.text
        response = client.post("/portal/upload", headers=headers, data={"authorized": "yes"},
                               files=[("files", ("sample.pdf", b"a"))] * 4)
        assert response.status_code == 400
        assert client.get("/portal/state").json()["total"] == 0


def test_throttling_session_expiry_and_secure_cookie(tmp_path):
    now = [0]
    origin = "https://portal.example.test"
    portal = create_portal(tmp_path / "portal", origin=origin, clock=lambda: now[0],
                           settings=RuntimeSettings(session_secret="x" * 32, session_hours=1))
    portal.state.accounts.provision("reviewer@example.test", PASSWORD, "reviewer")
    with TestClient(portal, base_url=origin) as client:
        for _ in range(5):
            assert client.post("/portal/login", headers={"origin": origin},
                               json={"email": "reviewer@example.test", "password": "invalid"}).status_code == 401
        data = {"email": "reviewer@example.test", "password": PASSWORD}
        assert client.post("/portal/login", headers={"origin": origin}, json=data).status_code == 429
        now[0] = 901
        response = client.post("/portal/login", headers={"origin": origin}, json=data)
        assert response.status_code == 204 and "Secure" in response.headers["set-cookie"]
        assert client.get("/portal/state").status_code == 200
        now[0] += 3601
        assert client.get("/portal/state").status_code == 401
