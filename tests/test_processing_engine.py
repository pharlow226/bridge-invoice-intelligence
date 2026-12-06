import hashlib
import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.bridge_client import BridgeError, BridgeResult
from app.invoice_policy import FAILED, PROCESSED, REVIEW, decide
from app.job_repository import InvoiceJobRepository
from app.processing_engine import ProcessingEngine

EXPECTED = json.loads((Path(__file__).resolve().parents[1]
                       / "evaluation/practice/expected_answers/invoice-001.json").read_bytes())
RAW = {**EXPECTED, "category": "Materials and Stock"}


def pdf(label):
    return b"%PDF-1.4\n" + label.encode() + b"\n%%EOF"


class Bridge:
    def __init__(self, raw=RAW, error=None):
        self.raw = raw
        self.error = error
        self.calls = 0

    def complete(self, document, media_type):
        assert media_type == "application/pdf"
        self.calls += 1
        if self.error:
            raise BridgeError(self.error, latency_ms=10)
        return BridgeResult(self.raw, 110, "baseline", "req", {"total_tokens": 80}, "0.30")


@pytest.fixture
def engine(tmp_path):
    return ProcessingEngine(InvoiceJobRepository(tmp_path / "workspace.sqlite"), lambda: 10)


def test_cross_source_same_bytes_share_one_job_and_atomic_claim(engine):
    document = pdf("same")
    with ThreadPoolExecutor(10) as threads:
        sightings = list(threads.map(
            lambda index: engine.receive(("drive", "gmail", "portal")[index % 3], str(index), "1", document),
            range(100),
        ))
        assert sum(created for _, created in sightings) == 1
        job_id, = {job for job, _ in sightings}
        claims = list(threads.map(lambda i: engine.jobs.claim(job_id, str(i), 10, 20), range(10)))
    owner, fence = next((str(i), fence) for i, fence in enumerate(claims) if fence is not None)
    assert sum(f is not None for f in claims) == 1
    bridge = Bridge()
    outcome = engine.submit(job_id, owner, fence, document, bridge)
    assert outcome["decision"]["folder"] == PROCESSED
    with pytest.raises(ValueError):
        engine.submit(job_id, owner, fence, document, bridge)
    assert bridge.calls == 1
    with sqlite3.connect(engine.jobs.path) as db:
        assert db.execute("SELECT COUNT(*) FROM document_sightings").fetchone() == (100,)
        assert db.execute("SELECT COUNT(*) FROM demo_events WHERE event='DUPLICATE_CONTENT'").fetchone() == (99,)
        assert db.execute("SELECT next_state FROM job_transitions ORDER BY id").fetchall() == [
            ("queued",), ("claimed",), ("submitting",), ("extracted",),
        ]


def test_workspace_boundary_and_revision_conflict(engine, tmp_path):
    doc = pdf("original")
    engine.receive("portal", "upload", "v1", doc)
    with pytest.raises(ValueError):
        engine.receive("portal", "upload", "v1", pdf("changed"))
    with pytest.raises(ValueError):
        engine.receive("portal", "bad", "v1", b"text only")
    separate = ProcessingEngine(InvoiceJobRepository(tmp_path / "reviewer.sqlite"), lambda: 10)
    assert separate.receive("portal", "upload", "v1", doc)[1]


def test_different_bytes_matching_identity_route_to_review(engine):
    for number in ("first", "second"):
        document = pdf(number)
        job_id, _ = engine.receive("portal", number, "1", document)
        fence = engine.jobs.claim(job_id, "worker", 10, 30)
        outcome = engine.submit(job_id, "worker", fence, document, Bridge())
    assert outcome["decision"]["folder"] == REVIEW
    assert outcome["decision"]["reason_codes"] == ["DUPLICATE_INVOICE_NUMBER"]
    assert len(outcome["decision"]["matching_jobs"]) == 1


@pytest.mark.parametrize(("edit", "code"), [
    ({"review_reasons": ["Document contains a NOT PAYABLE marking"]}, "NOT_PAYABLE_MARKING"),
    ({"review_reasons": ["Credit note"]}, "CREDIT_NOTE"),
    ({"review_reasons": ["Proforma invoice"]}, "PROFORMA_DOCUMENT"),
    ({"review_reasons": ["Invoice is already paid"]}, "ALREADY_PAID"),
    ({"review_reasons": ["Invoice is not already paid"]}, "MODEL_REVIEW_REQUIRED"),
    ({"ambiguous_fields": [{"field": "document_type", "reason": "unclear"}]}, "DOCUMENT_TYPE_UNCERTAIN"),
    ({"supplier_name": None}, "MISSING_REQUIRED_FIELD"),
    ({"total": "0.01"}, "ARITHMETIC_MISMATCH"),
])
def test_exception_evidence(edit, code):
    decision = decide({**RAW, **edit})
    assert decision["version"] == 1 and decision["folder"] == REVIEW
    assert code in decision["reason_codes"]
    if code == "MODEL_REVIEW_REQUIRED":
        assert decision["stated_payment_status"] is None
        assert "ALREADY_PAID" not in decision["reason_codes"]


@pytest.mark.parametrize(("error", "state", "code"), [
    ("timeout", "uncertain", "UNCERTAIN_API_SUBMISSION"),
    ("invalid_response", "extracted", "INVALID_AI_RESPONSE"),
])
def test_durable_provider_failure_and_hash_guard(engine, error, state, code):
    doc = pdf("original")
    job_id, _ = engine.receive("drive", "file", "1", doc)
    fence = engine.jobs.claim(job_id, "worker", 10, 30)
    bridge = Bridge(error=error)
    with pytest.raises(ValueError):
        engine.submit(job_id, "worker", fence, pdf("changed"), bridge)
    assert bridge.calls == 0
    outcome = engine.submit(job_id, "worker", fence, doc, bridge)
    assert outcome == engine.jobs.processing_outcome(job_id)
    assert code in outcome.get("decision", outcome)["reason_codes"]
    assert engine.jobs.demo_snapshot()["jobs"][0]["state"] == state
    assert engine.jobs.claim(job_id, "next", 100, 30) is None
    assert bridge.calls == 1
    if error == "invalid_response":
        assert outcome["decision"]["folder"] == FAILED


def test_legacy_drive_sightings_are_backfilled(engine):
    doc = pdf("legacy")
    job_id = engine.jobs.discover("old", "v1", doc)
    with sqlite3.connect(engine.jobs.path) as db:
        db.execute("DROP TABLE document_sightings")
    restarted = InvoiceJobRepository(engine.jobs.path)
    assert restarted.register_document("drive", "old", "v1", doc) == (job_id, False)
    assert restarted.register_document("gmail", "message:part", "v1", doc) == (job_id, False)

def test_legacy_imported_receipt_participates_in_business_duplicate_check(engine):
    old, _ = engine.receive("drive", "old", "1", pdf("legacy"))
    digest = hashlib.sha256(pdf("legacy")).hexdigest()
    engine.jobs.import_receipt(old, digest, {"extraction": RAW, "request_id": "old-req", "cost_ngn": None},
                               {"folder": REVIEW})
    reopened = ProcessingEngine(InvoiceJobRepository(engine.jobs.path), lambda: 10)
    new, _ = reopened.receive("portal", "new", "1", pdf("different"))
    fence = reopened.jobs.claim(new, "worker", 10, 20)
    outcome = reopened.submit(new, "worker", fence, pdf("different"), Bridge())
    assert outcome["decision"]["matching_jobs"] == [old]
    assert outcome["decision"]["reason_codes"] == ["DUPLICATE_INVOICE_NUMBER"]


def test_separate_processes_share_one_fenced_claim(engine):
    job, _ = engine.receive("drive", "process", "1", pdf("process"))
    script = """
import sys
from pathlib import Path
from app.job_repository import InvoiceJobRepository
repo = InvoiceJobRepository(Path(sys.argv[1]))
print(repo.claim(int(sys.argv[2]), sys.argv[3], 10, 30))
"""
    with ThreadPoolExecutor(4) as threads:
        results = list(threads.map(lambda i: subprocess.check_output(
            [sys.executable, "-c", script, str(engine.jobs.path), str(job), str(i)], text=True,
        ).strip(), range(4)))
    assert sorted(results) == ["1", "None", "None", "None"]
