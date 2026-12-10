from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Bridge Invoice Intelligence", version="0.1.0",
              docs_url=None, redoc_url=None, openapi_url=None)
PUBLIC = Path(__file__).with_name("public")
app.mount("/assets", StaticFiles(directory=PUBLIC / "assets"), name="public_assets")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def homepage() -> FileResponse:
    return FileResponse(PUBLIC / "index.html", media_type="text/html")


@app.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
def privacy() -> FileResponse:
    return FileResponse(PUBLIC / "privacy.html", media_type="text/html")


@app.get("/terms", response_class=HTMLResponse, include_in_schema=False)
def terms() -> FileResponse:
    return FileResponse(PUBLIC / "terms.html", media_type="text/html")


@app.get("/license", response_class=HTMLResponse, include_in_schema=False)
def software_license() -> FileResponse:
    return FileResponse(PUBLIC / "license.html", media_type="text/html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
