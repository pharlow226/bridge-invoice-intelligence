"""Route the one previously extracted synthetic invoice without calling Bridge."""

import argparse
import hashlib
import json
from pathlib import Path

from dotenv import load_dotenv

from app.bridge_smoke import check_fixture_arithmetic
from app.drive_client import DriveClient
from app.drive_state import DriveState
from app.invoice_contract import InvoiceExtraction
from app.job_repository import InvoiceJobRepository

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "data/drive-stage4b.json"
RECEIPT_SHA256 = "97a64d0292390ae873eb5083e23d74133648134082c20762289f72eafe60af00"


def route(drive, state_path, digest, receipt):
    extraction = InvoiceExtraction.model_validate(receipt["extraction"])
    arithmetic = check_fixture_arithmetic(receipt["extraction"])
    if not extraction.review_required and all(arithmetic.values()):
        raise ValueError("Expected the synthetic review case")
    decision = {"folder": "04_Human_Review", "arithmetic": arithmetic,
                "model_review_required": extraction.review_required}
    with DriveState(state_path, drive.root_id).locked() as state:
        file_id = state["smoke_pdf_id"]
        source = state["folders"]["02_Processing"]
        destination = state["folders"][decision["folder"]]
        metadata = drive.metadata(file_id)
        parents = metadata["parents"]
        if parents not in ([source], [destination]):
            raise ValueError("Unexpected synthetic document location")
        document = drive.download(file_id)
        if hashlib.sha256(document).hexdigest() != digest:
            raise ValueError("Drive document hash does not match the verified fixture")
        jobs = InvoiceJobRepository(state_path.with_suffix(".sqlite"))
        job_id = jobs.discover(file_id, metadata["modifiedTime"], document)
        job_state = jobs.import_receipt(job_id, digest, receipt, decision)
        if parents == [source]:
            if job_state == "routed":
                raise ValueError("The routed document has been moved back")
            try:
                drive.move(file_id, source, destination)
            except Exception:
                # Inspect the existing file after response loss without resubmitting the move.
                if drive.metadata(file_id)["parents"] != [destination]:
                    raise
        if drive.metadata(file_id)["parents"] != [destination]:
            raise ValueError("Destination membership could not be verified")
        if job_state != "routed" and not jobs.mark_routed(job_id):
            raise RuntimeError("Could not record confirmed Drive routing")
        return job_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route-synthetic", action="store_true", required=True)
    parser.parse_args()
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig", interpolate=False)
    try:
        receipt_bytes = (ROOT / "data/bridge-smoke-invoice-001.json").read_bytes()
        if hashlib.sha256(receipt_bytes).hexdigest() != RECEIPT_SHA256:
            raise ValueError("The local historical receipt has changed")
        cases = json.loads((ROOT / "evaluation/metadata/cases.json").read_text(encoding="utf-8"))
        digest = cases["invoice-001"]["sha256"]
        local_pdf = ROOT / "data/stage5-invoice-001.pdf"
        if hashlib.sha256(local_pdf.read_bytes()).hexdigest() != digest:
            raise ValueError("Local document hash does not match the fixture")
        job_id = route(DriveClient.from_environment(), STATE, digest, json.loads(receipt_bytes))
    except Exception as error:
        parser.exit(1, f"Synthetic routing stopped ({type(error).__name__}). Inspect local state before retrying.\n")
    print(f"SQLite job {job_id} verified in 04_Human_Review.")


if __name__ == "__main__":
    main()
