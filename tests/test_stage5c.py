import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

import pytest

from app.stage5c import route


@pytest.mark.parametrize("failure", ["none", "before", "after"])
def test_route_reuses_receipt_and_reconciles_move(tmp_path, failure):
    document = b"synthetic fixture"
    digest = hashlib.sha256(document).hexdigest()
    state = tmp_path / "drive.json"
    state.write_text(json.dumps({"root_id": "root-id", "smoke_pdf_id": "pdf",
                                 "folders": {"02_Processing": "source", "04_Human_Review": "review"}}))
    answers = Path(__file__).resolve().parents[1] / "evaluation/practice/expected_answers/invoice-001.json"
    extraction = json.loads(answers.read_text(encoding="utf-8"))
    extraction.update(category="Materials and Stock", review_required=True, review_reasons=["NOT PAYABLE"])
    receipt = {"request_id": "test-request", "extraction": extraction, "cost_ngn": "1.74"}

    class Drive:
        root_id = "root-id"
        parent = "source"
        moves = 0

        def metadata(self, file_id):
            return {"parents": [self.parent], "modifiedTime": str(self.moves)}

        def download(self, file_id):
            return document

        def move(self, file_id, source, destination):
            with sqlite3.connect(state.with_suffix(".sqlite")) as connection:
                assert connection.execute("SELECT state FROM invoice_jobs").fetchone() == ("extracted",)
            self.moves += 1
            if failure == "before" and self.moves == 1:
                raise TimeoutError
            self.parent = destination
            if failure == "after":
                raise TimeoutError

    drive = Drive()
    if failure == "before":
        with pytest.raises(TimeoutError):
            route(drive, state, digest, receipt)
    with ThreadPoolExecutor(2) as workers:
        jobs = list(workers.map(lambda _: route(drive, state, digest, receipt), range(2)))
    assert jobs[0] == jobs[1]
    assert drive.parent == "review"
    assert drive.moves == (2 if failure == "before" else 1)
    with sqlite3.connect(state.with_suffix(".sqlite")) as connection:
        assert connection.execute("SELECT state FROM invoice_jobs").fetchall() == [("routed",)]
        assert connection.execute("SELECT COUNT(*) FROM imported_receipts").fetchone() == (1,)
