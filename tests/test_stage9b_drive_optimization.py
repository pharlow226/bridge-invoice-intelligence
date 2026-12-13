"""Stage 9B.4: Drive terminal-state metadata short-circuit and duplicate disposition verification."""

import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.bridge_client import BridgeResult
from app.demo_worker import DemoRun, FAILED, INBOX, PROCESSING, PROCESSED, REVIEW
from app.execution_events import stamp, triggered
from app.operator_requests import OperatorRequests
from app.scan_history import ScanHistory

ROOT = Path(__file__).resolve().parents[1]
ZAVELI_PDF = ROOT / "evaluation/practice/documents/invoice-016.pdf"
VELMORA_PDF = ROOT / "evaluation/reliability_fixtures/velmora-standard.pdf"
FOLDERS = {name: name for name in (INBOX, PROCESSING, PROCESSED, REVIEW, FAILED)}


class InstrumentedDrive:
    root_id = "demo-root"

    def __init__(self):
        self.documents: dict[str, tuple[bytes, str, str]] = {}  # file_id -> (bytes, parent, rev)
        self.downloads = 0
        self.metadata_calls = 0
        self.deletes = 0
        self.moves: list[tuple[str, str]] = []
        self.fail_move = None

    def upload(self, file_id: str, document: bytes, rev: str = "2026-12-09T09:41:00Z"):
        self.documents[file_id] = (document, INBOX, rev)

    def modify(self, file_id: str, new_document: bytes, new_rev: str):
        _, parent, _ = self.documents[file_id]
        self.documents[file_id] = (new_document, parent, new_rev)

    def verify_workflow_folder(self, file_id: str, name: str):
        assert file_id == name

    def discover_invoices(self, folder: str) -> list[dict]:
        items = []
        for file_id, (doc, parent, rev) in self.documents.items():
            if parent == folder:
                items.append({
                    "id": file_id,
                    "name": f"{file_id}.pdf",
                    "mimeType": "application/pdf",
                    "parents": [parent],
                    "modifiedTime": rev,
                    "size": str(len(doc)),
                    "md5Checksum": hashlib.md5(doc, usedforsecurity=False).hexdigest(),
                })
        return items

    def metadata(self, file_id: str) -> dict:
        self.metadata_calls += 1
        doc, parent, rev = self.documents[file_id]
        return {
            "id": file_id,
            "name": f"{file_id}.pdf",
            "mimeType": "application/pdf",
            "parents": [parent],
            "modifiedTime": rev,
            "size": str(len(doc)),
            "md5Checksum": hashlib.md5(doc, usedforsecurity=False).hexdigest(),
        }

    def download(self, file_id: str) -> bytes:
        self.downloads += 1
        return self.documents[file_id][0]

    def move(self, file_id: str, source: str, destination: str):
        doc, parent, rev = self.documents[file_id]
        if parent == destination:
            return
        assert parent == source
        if self.fail_move == destination:
            raise TimeoutError("Simulated routing failure")
        self.moves.append((file_id, destination))
        self.documents[file_id] = (doc, destination, rev)


class MockBridge:
    def __init__(self, payload: dict):
        self.payload = payload
        self.calls = 0

    def complete(self, document: bytes, media_type: str):
        assert media_type == "application/pdf"
        self.calls += 1
        return BridgeResult(self.payload, 120, "gemini-3.5-flash-lite", f"req-{self.calls}", {"total_tokens": 1100}, "1.50")


def _sample_v1_extraction(**overrides) -> dict:
    payload = json.loads((ROOT / "evaluation/practice/expected_answers/invoice-001.json").read_text(encoding="utf-8"))
    payload["category"] = "IT and Software"
    payload.update(overrides)
    return payload


def test_terminal_duplicate_in_inbox_short_circuits_without_downloads_hashing_events_or_inference(tmp_path):
    """Reproduce Zaveli's duplicate-in-01_Incoming scenario and verify measurable before/after savings."""
    drive = InstrumentedDrive()
    state = tmp_path / "drive.json"
    state.write_text(json.dumps({"root_id": drive.root_id, "folders": FOLDERS}), encoding="utf-8")
    zaveli_bytes = ZAVELI_PDF.read_bytes()
    velmora_bytes = VELMORA_PDF.read_bytes()
    hashes = {
        hashlib.sha256(zaveli_bytes).hexdigest(),
        hashlib.sha256(velmora_bytes).hexdigest(),
    }
    worker = DemoRun(drive, state, hashes=hashes)
    bridge = MockBridge(_sample_v1_extraction(review_required=True, review_reasons=["NOT PAYABLE"]))
    history = ScanHistory(OperatorRequests(tmp_path / "operator.sqlite"))

    # 1. Canonical Zaveli file discovered, processed once, and routed to 04_Human_Review
    drive.upload("canonical-zaveli", zaveli_bytes, rev="2026-12-09T09:40:00Z")
    assert worker.enqueue("direct") == 1
    assert worker.drain(bridge) == 1
    assert bridge.calls == 1
    assert drive.documents["canonical-zaveli"][1] == REVIEW

    # 2. Earlier/duplicate copy of identical Zaveli bytes remains in 01_Incoming
    drive.upload("duplicate-zaveli", zaveli_bytes, rev="2026-12-09T09:41:00Z")
    # First sighting of duplicate-zaveli downloads once, verifies SHA-256 deduplication, and links sighting
    with history.observe("scan:dup-first", "admin", "drive", "scheduled"), triggered("scheduled", "scan:dup-first"):
        assert worker.enqueue("direct", scheduled_at=1000) == 0
    assert bridge.calls == 1  # Zero new inference
    # Duplicate PDF is NEVER automatically deleted from 01_Incoming
    assert drive.deletes == 0 and drive.documents["duplicate-zaveli"][1] == INBOX

    with sqlite3.connect(worker.jobs.path) as db:
        events_after_first_dup = db.execute("SELECT COUNT(*) FROM execution_events").fetchone()[0]
    downloads_before_repeats = drive.downloads
    metadata_before_repeats = drive.metadata_calls

    # 3. Run 50 repeated scheduled scans (simulating 5-minute polling against the unchanged duplicate in 01_Incoming)
    for tick in range(1, 51):
        scan_id = f"scan:repeat-{tick}"
        with history.observe(scan_id, "admin", "drive", "scheduled"), triggered("scheduled", scan_id):
            assert worker.enqueue("direct", scheduled_at=1000 + tick * 300) == 0

    with sqlite3.connect(worker.jobs.path) as db:
        events_after_50_scans = db.execute("SELECT COUNT(*) FROM execution_events").fetchone()[0]

    # Measurable verification: ZERO PDF downloads, ZERO metadata roundtrips, ZERO new execution_events rows, ZERO inference!
    assert drive.downloads == downloads_before_repeats
    assert drive.metadata_calls == metadata_before_repeats
    assert events_after_50_scans == events_after_first_dup
    assert bridge.calls == 1
    assert drive.deletes == 0

    latest_scan = history.scans("admin", "drive", stamp(), 1, 0)["records"][0]
    assert latest_scan["counts"]["discovered"] == 1
    assert latest_scan["counts"]["previous"] == 1
    assert latest_scan["counts"]["duplicates"] == 0


def test_short_circuit_preserves_changed_versions_new_files_routing_recovery_and_concurrency(tmp_path):
    drive = InstrumentedDrive()
    state = tmp_path / "drive.json"
    state.write_text(json.dumps({"root_id": drive.root_id, "folders": FOLDERS}), encoding="utf-8")
    zaveli_bytes = ZAVELI_PDF.read_bytes()
    velmora_bytes = VELMORA_PDF.read_bytes()
    modified_bytes = b"%PDF-1.4\nmodified-invoice-content\n%%EOF"
    hashes = {
        hashlib.sha256(zaveli_bytes).hexdigest(),
        hashlib.sha256(velmora_bytes).hexdigest(),
        hashlib.sha256(modified_bytes).hexdigest(),
    }
    worker = DemoRun(drive, state, hashes=hashes)
    velmora_spec = json.loads((ROOT / "evaluation/reliability_fixtures/velmora-standard.json").read_text(encoding="utf-8"))
    bridge = MockBridge(velmora_spec["extraction"])

    # A. This explicitly synthetic fixture correctly routes to Human Review; an unresolved
    # move to that destination must remain retryable and must not be suppressed.
    drive.upload("unrouted-item", velmora_bytes, rev="v1")
    assert worker.enqueue("direct") == 1
    drive.fail_move = REVIEW
    try:
        worker.drain(bridge)
    except RuntimeError:
        pass
    assert bridge.calls == 1
    assert worker.jobs.demo_snapshot()["jobs"][0]["state"] == "extracted"
    # Recovery drain succeeds without re-calling Bridge
    drive.fail_move = None
    assert worker.drain(bridge) == 0
    assert bridge.calls == 1
    assert worker.jobs.demo_snapshot()["jobs"][0]["state"] == "routed"
    assert drive.documents["unrouted-item"][1] == REVIEW

    # B. Terminal duplicate in 01_Incoming short-circuits, then file is modified in place (new modifiedTime + new content) -> detected!
    drive.upload("editable-file", velmora_bytes, rev="v1")
    assert worker.enqueue("direct") == 0  # First duplicate sighting
    dl_before = drive.downloads
    assert worker.enqueue("direct") == 0  # Short-circuited
    assert drive.downloads == dl_before

    # Now modify file version & content in 01_Incoming: short-circuit MUST NOT suppress changed revision!
    drive.modify("editable-file", modified_bytes, new_rev="v2")
    assert worker.enqueue("direct") == 1
    assert drive.downloads > dl_before

    # C. Genuine new submission alongside terminal duplicate is discovered normally
    drive.upload("brand-new", zaveli_bytes, rev="v1")
    assert worker.enqueue("direct") == 1

    # D. Concurrent duplicate observations remain atomic with 1 canonical job per SHA-256
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(
            lambda idx: worker.jobs.register_document("drive", f"conc-{idx}", "v1", velmora_bytes),
            range(4),
        ))
    assert all(job_id == 1 and not created for job_id, created in results)
