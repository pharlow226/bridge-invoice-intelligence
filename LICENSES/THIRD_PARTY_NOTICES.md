# Third-Party Open-Source Notices — Bridge Invoice Intelligence

Bridge Invoice Intelligence does not bundle or vendor third-party library source code inside this repository. Runtime, optional integration, and testing packages are installed from standard Python Package Index (PyPI) distributions and remain governed by their respective upstream open-source licences.

## 1. Direct & Transitive Python Dependencies (`pyproject.toml`)

- **MIT / MIT-0 / MIT-CMU / ISC / Unlicense / PSF-2.0:**
  `fastapi`, `pydantic`, `pydantic-core`, `anyio`, `annotated-types`, `annotated-doc`, `h11`, `httplib2`, `charset-normalizer`, `urllib3`, `cffi`, `filelock`, `Pillow`, `requests-oauthlib`, `typing-extensions`, `typing-inspection`, `pytest`, `pluggy`, `iniconfig`, `pyparsing`.
- **BSD-2-Clause / BSD-3-Clause:**
  `uvicorn`, `starlette`, `httpx`, `httpcore`, `click`, `colorama`, `idna`, `oauthlib`, `python-dotenv`, `protobuf`, `pyasn1`, `pyasn1-modules`, `pycparser`, `Pygments`, `reportlab` (optional synthetic evaluation fixture generator).
- **Apache License 2.0 (or dual Apache-2.0 / BSD):**
  `google-api-python-client`, `google-api-core`, `google-auth`, `google-auth-httplib2`, `google-auth-oauthlib`, `googleapis-common-protos`, `proto-plus`, `python-multipart`, `requests`, `cryptography`, `packaging`, `uritemplate`, `playwright` (development/browser testing only).
- **PDFium / `pypdfium2`:**
  `pypdfium2` is licensed under `BSD-3-Clause` / `Apache-2.0` and distributes prebuilt binaries of Google's PDFium library (`BSD-3-Clause` / `Apache-2.0`) together with PDFium's bundled third-party notices included in the installed `pypdfium2` wheel metadata.
- **Mozilla Public License 2.0 (unmodified CA root bundle):**
  `certifi` (transitive dependency of `httpx` / `requests`) distributes Mozilla's root certificate bundle under `MPL-2.0` and is used unmodified from PyPI.

## 2. Fonts, Icons & Static Assets

- **Typography:** Public pages (`app/public/assets/site.css`) and the portal (`app/portal.html`) use native operating-system font stacks (`Inter, "Segoe UI", system-ui, sans-serif` and `Georgia, serif`). Zero third-party font files are bundled.
- **Graphics & Icons:** Inline SVG icons and static branding assets (`app/public/assets/favicon.png`, `app/public/assets/social-card.png`) are project-authored assets created for Bridge Invoice Intelligence, and sample invoices under `evaluation/` are fictional synthetic fixtures.
