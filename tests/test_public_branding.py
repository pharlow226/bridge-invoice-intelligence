import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize(("route", "heading"), [
    ("/", "Automated supplier invoice processing"),
    ("/privacy", "Privacy Policy"),
    ("/terms", "Terms of Service"),
])
def test_public_branding_pages(route, heading):
    with TestClient(app) as client:
        response = client.get(route)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert heading in response.text
    assert 'href="/assets/site.css"' in response.text
    assert 'href="/privacy"' in response.text
    assert 'href="/terms"' in response.text
    assert 'href="/">Home<' in response.text or 'href="/" aria-current="page">Home<' in response.text
    assert f'<link rel="canonical" href="https://bridge.faloyesamuel.com{route}">' in response.text
    assert 'content="https://bridge.faloyesamuel.com/assets/social-card.png"' in response.text
    assert 'href="mailto:samuel@faloyesamuel.com"' in response.text
    assert 'href="https://faloyesamuel.com" target="_blank" rel="noopener noreferrer">Samuel Faloye</a>' in response.text
    assert "hello.automatrik.ai@gmail.com" not in response.text
    source = 'href="https://github.com/pharlow226/bridge-invoice-intelligence"'
    assert response.text.count(source + ">GitHub</a>") == 2
    if route == "/":
        assert source + ">View source code</a>" in response.text
        assert "Engineering capabilities" in response.text
        assert "Direct Google Drive uploads, Gmail PDF attachments and authenticated portal uploads" in response.text
        assert "release acceptance checklist" in response.text
        assert "Beyond Invoice Extraction" in response.text
        assert "Planned Development" in response.text
        assert "These capabilities are planned future improvements and are not currently available in the deployed application." in response.text
        assert 'href="https://github.com/pharlow226/bridge-invoice-intelligence/blob/main/docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md"' in response.text
    elif route == "/privacy":
        assert "Continuous Gmail collection is controlled by deployment settings" in response.text
    else:
        assert "Gmail access requires separate authorization" in response.text


def test_public_assets_are_scoped_and_processing_has_no_public_route():
    with TestClient(app) as client:
        assert client.get("/assets/site.css").headers["content-type"].startswith("text/css")
        for asset in ("favicon.png", "social-card.png"):
            response = client.get(f"/assets/{asset}")
            assert response.status_code == 200
            assert response.headers["content-type"] == "image/png"
        assert client.get("/assets/index.html").status_code == 404
        assert client.get("/health").json() == {"status": "ok"}
        for route in ("/docs", "/redoc", "/openapi.json", "/process"):
            assert client.get(route).status_code == 404
        assert client.post("/process").status_code == 404
