import html
from pathlib import Path
import re
import tomllib

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.portal import LOCAL_ORIGIN, create_portal

ROOT = Path(__file__).resolve().parent.parent
LICENSE_NOTICE = (
    "© 2026 Samuel Faloye. All rights reserved. "
    "Source-Available Evaluation Licence v1.0. Commercial use requires prior written permission."
)


@pytest.mark.parametrize(("route", "heading"), [
    ("/", "Automated supplier invoice processing"),
    ("/privacy", "Privacy Policy"),
    ("/terms", "Terms of Service"),
    ("/license", "Software Licence"),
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
    assert 'href="/license"' in response.text
    assert ">Software Licence</a>" in response.text
    assert LICENSE_NOTICE in response.text
    assert "opensource.org/license/mit" not in response.text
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
        assert source + ">View GitHub Repository</a>" in response.text
        assert 'href="/license">View Software Licence</a>' in response.text
        assert "Source-Available Software" in response.text
        assert "Engineering capabilities" in response.text
        assert "Direct Google Drive uploads, Gmail PDF attachments and authenticated portal uploads" in response.text
        assert "release acceptance checklist" in response.text
        assert "Beyond Invoice Extraction" in response.text
        assert "Planned Development" in response.text
        assert "These capabilities are planned future improvements and are not currently available in the deployed application." in response.text
        assert 'href="https://github.com/pharlow226/bridge-invoice-intelligence/blob/main/docs/FUTURE_BRIDGE_LIFECYCLE_ROADMAP.md"' in response.text
    elif route == "/privacy":
        assert "Continuous Gmail collection is controlled by deployment settings" in response.text
    elif route == "/terms":
        assert "Gmail access requires separate authorization" in response.text
        assert 'href="/license"' in response.text
    elif route == "/license":
        assert "Source-Available Evaluation Licence v1.0" in response.text
        assert "bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733" in response.text
        assert "LICENSES/LICENSE-MIT-HISTORICAL.txt" in response.text
        assert "LICENSES/THIRD_PARTY_NOTICES.md" in response.text


def test_public_license_page_matches_authoritative_license_file_and_portal_mounts_it(tmp_path):
    authoritative = (ROOT / "LICENSE").read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    assert "Bridge Invoice Intelligence — Source-Available Evaluation Licence v1.0" in authoritative
    assert "Copyright (c) 2026 Samuel Faloye. All rights reserved." in authoritative
    assert "bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733" in authoritative

    historical = (ROOT / "LICENSES" / "LICENSE-MIT-HISTORICAL.txt").read_text(encoding="utf-8")
    assert "MIT License" in historical
    assert "Copyright (c) 2026 Samuel Faloye" in historical
    assert "Permission is hereby granted, free of charge" in historical
    assert "bbbc3bc60047ec74fb36dd3a155cf4a8bbc67733" in historical

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "Source-Available Evaluation Licence v1.0" in pyproject["project"]["license"]["text"]
    classifiers = pyproject["project"].get("classifiers", [])
    assert not any("OSI Approved" in c or "MIT License" in c for c in classifiers)

    portal = create_portal(tmp_path)
    with TestClient(portal, base_url=LOCAL_ORIGIN) as client:
        lic_res = client.get("/license")
        assert lic_res.status_code == 200
        match = re.search(
            r'<pre id="authoritative-license-text"[^>]*>(.*?)</pre>',
            lic_res.text,
            flags=re.DOTALL,
        )
        assert match is not None
        rendered_text = html.unescape(match.group(1)).replace("\r\n", "\n").strip()
        assert rendered_text == authoritative

        portal_res = client.get("/portal")
        assert portal_res.status_code == 200
        assert 'href="/license">Software Licence</a>' in portal_res.text
        assert LICENSE_NOTICE in portal_res.text
        assert "opensource.org/license/mit" not in portal_res.text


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
