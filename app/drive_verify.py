"""One approved synthetic Google Drive integration check."""

import argparse
import hashlib
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values

from app.drive_client import FOLDER_NAMES, DriveClient
from app.drive_state import DriveState
from app.job_repository import InvoiceJobRepository

ROOT = Path(__file__).resolve().parents[1]
STATE_FILE = ROOT / "data" / "drive-stage4b.json"
PDF_NAME = "SYNTHETIC - Stage 4B - invoice-001.pdf"


def verify() -> None:
    def initialize():
        return DriveClient.from_environment().ensure_subfolders(STATE_FILE)

    drive = DriveClient.from_environment(refresh=True)
    if drive.resolve_root().get("name") != "Bridge Invoice Intelligence":
        raise ValueError("Unexpected configured Drive root")
    print("OAuth refresh and dedicated root verified.", flush=True)
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(initialize)
        second = workers.submit(initialize)
        folders = first.result()
        if second.result() != folders:
            raise RuntimeError("Concurrent initialization returned different IDs")
    if (any(initialize() != folders for _ in range(2)) or set(folders) != set(FOLDER_NAMES)
            or len(set(folders.values())) != len(FOLDER_NAMES)):
        raise RuntimeError("Folder initialization did not return seven stable IDs")
    print("Seven workflow folders verified across two concurrent and two sequential calls.", flush=True)

    evaluation = ROOT / "evaluation"
    pdf = (evaluation / "practice/documents/invoice-001.pdf").read_bytes()
    digest = hashlib.sha256(pdf).hexdigest()
    manifest = json.loads((evaluation / "metadata/cases.json").read_text(encoding="utf-8"))
    if digest != manifest["invoice-001"]["sha256"]:
        raise RuntimeError("Practice fixture hash does not match")
    inbox, processing = folders["01_Incoming_Invoices"], folders["02_Processing"]
    journal = DriveState(STATE_FILE, drive.root_id)
    with journal.locked() as state:
        if "smoke_pdf_id" not in state:
            state["smoke_pdf_id"] = drive._reserve_id()
            journal.save()
        file_id = state["smoke_pdf_id"]
        uploaded = drive.upload_smoke_pdf(inbox, PDF_NAME, pdf, file_id)
        if uploaded.get("name") != PDF_NAME or uploaded.get("id") != file_id:
            raise RuntimeError("Unexpected synthetic upload metadata")
        metadata = drive.metadata(file_id)
        if metadata["parents"] == [processing]:
            drive.move(file_id, processing, inbox)
        elif metadata["parents"] != [inbox]:
            raise RuntimeError("Synthetic fixture is outside the approved test folders")

        sightings = [item for _ in range(2) for item in drive.discover_invoices(inbox)
                     if item["id"] == file_id]
        if len(sightings) != 2:
            raise RuntimeError("Expected one synthetic invoice in each inbox scan")
        download = drive.download(file_id)
        if hashlib.sha256(download).hexdigest() != digest or metadata["name"] != PDF_NAME:
            raise RuntimeError("Downloaded synthetic invoice did not match the fixture")
        jobs = InvoiceJobRepository(STATE_FILE.with_suffix(".sqlite"))
        ids = {jobs.discover(item["id"], item["modifiedTime"], download) for item in sightings}
        if len(ids) != 1:
            raise RuntimeError("Repeated Drive sightings created more than one job")
        print("Synthetic upload, metadata, repeated discovery, deduplication and PDF SHA-256 verified.", flush=True)

        try:
            drive.move(file_id, inbox, drive.root_id)
        except ValueError:
            pass
        else:
            raise RuntimeError("Move outside workflow was not rejected")

        # Simulate losing the response after the actual Drive patch succeeds.
        update = drive.files.update

        def lost_response(**kwargs):
            request = update(**kwargs)
            execute = request.execute

            def execute_then_timeout():
                execute()
                raise TimeoutError("Simulated loss of successful move response")

            request.execute = execute_then_timeout
            return request

        with patch.object(drive.files, "update", side_effect=lost_response) as first_move:
            try:
                drive.move(file_id, inbox, processing)
            except TimeoutError:
                pass
            else:
                raise RuntimeError("Synthetic loss of response was not observed")
            first_move.assert_called_once()
        with patch.object(drive.files, "update", wraps=update) as retry:
            if drive.move(file_id, inbox, processing)["parents"] != [processing]:
                raise RuntimeError("Move reconciliation failed")
            retry.assert_not_called()
    print("Move, retry after simulated response loss, and out-of-workflow rejection verified.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-synthetic-drive-test", action="store_true")
    args = parser.parse_args()
    if not args.approve_synthetic_drive_test:
        parser.error("Explicit approval is required for the synthetic Drive smoke test.")
    config = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    if (config.get("GOOGLE_DRIVE_AUTH_MODE") != "oauth"
            or config.get("GOOGLE_DRIVE_OAUTH_TOKEN_FILE") != "credentials/drive-oauth-token.json"):
        parser.exit(2, "Expected the dedicated local OAuth configuration. No API request sent.\n")
    os.environ.update(
        GOOGLE_DRIVE_AUTH_MODE="oauth",
        GOOGLE_DRIVE_ROOT_ID=config.get("GOOGLE_DRIVE_ROOT_ID") or "",
        GOOGLE_DRIVE_OAUTH_TOKEN_FILE=str(ROOT / "credentials/drive-oauth-token.json"),
    )
    logging.disable(logging.CRITICAL)
    try:
        verify()
    except Exception as error:
        status = getattr(getattr(error, "resp", None), "status", None)
        parser.exit(1, f"Drive test stopped: {type(error).__name__}, HTTP status {status}.\n")


if __name__ == "__main__":
    main()
