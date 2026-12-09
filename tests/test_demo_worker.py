import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.bridge_client import BridgeClient, BridgeError, BridgeResult
from app.demo_dashboard import ORIGIN, create_dashboard
from app.demo_worker import DemoRun, FAILED, INBOX, PROCESSING, PROCESSED, REVIEW
from app.main import app as public_app
from app.native_batches import NativeBatches
from app.runtime_settings import RuntimeSettings
from app.usage_ledger import UsageLedger

CASES = Path(__file__).resolve().parents[1] / "evaluation/practice/expected_answers"
EXPECTED = json.loads((CASES / "invoice-001.json").read_bytes())
FOLDERS = {name: name for name in (INBOX, PROCESSING, PROCESSED, REVIEW, FAILED)}


class Drive:
    root_id = "demo-root"

    def __init__(self):
        self.documents = {}
        self.moves = []
        self.fail = None

    def upload(self, name, document):
        self.documents[name] = (document, INBOX)

    def verify_workflow_folder(self, file_id, name):
        assert file_id == name

    def discover_invoices(self, folder):
        return [self.metadata(file_id) for file_id, (_, parent) in self.documents.items() if parent == folder]

    def metadata(self, file_id):
        return {"parents": [self.documents[file_id][1]], "modifiedTime": str(len(self.moves)),
                "mimeType": "application/pdf", "id": file_id, "name": file_id + ".pdf",
                "size": str(len(self.documents[file_id][0]))}

    def download(self, file_id):
        return self.documents[file_id][0]

    def move(self, file_id, source, destination):
        document, parent = self.documents[file_id]
        if parent == destination:
            return
        assert parent == source
        self.moves.append((file_id, destination))
        if self.fail == (destination, "before"):
            raise TimeoutError
        self.documents[file_id] = (document, destination)
        if self.fail == (destination, "after"):
            raise TimeoutError


class Bridge:
    def __init__(self, result=None, uncertain=False):
        self.result = result or dict(EXPECTED, category="Office Supplies")
        self.uncertain = uncertain
        self.calls = []

    def complete(self, document, media_type):
        assert media_type == "application/pdf"
        self.calls.append(document)
        if self.uncertain:
            raise BridgeError("timeout")
        return BridgeResult(self.result, 150, "model", str(len(self.calls)), {"total_tokens": 40}, "0.25")


@pytest.fixture
def setup(tmp_path):
    drive = Drive()
    state = tmp_path / "drive.json"
    state.write_text(json.dumps({"root_id": drive.root_id, "folders": FOLDERS}))
    hashes = {hashlib.sha256(x).hexdigest() for x in (b"%PDF-1.4\nclear\n%%EOF", b"%PDF-1.4\nreview\n%%EOF")}
    return drive, DemoRun(drive, state, hashes=hashes)


def test_authorized_batch_binds_original_and_recovers_routing_without_resubmission(setup, tmp_path):
    drive, demo = setup
    pdf = (CASES.parent / "documents" / "invoice-015.pdf").read_bytes()
    drive.upload("invalid", b"%PDF-1.4\ninvalid\n%%EOF")
    drive.upload("invoice", pdf)
    assert demo.enqueue("batch") == 0
    usage = UsageLedger(tmp_path / "usage.sqlite", RuntimeSettings(admin_admission="authorized"), lambda: 100)
    worker = DemoRun(drive, demo.journal.path, usage=usage, admin_account="admin@example.test")
    assert worker.enqueue("batch") == 1
    [job] = worker.jobs.demo_snapshot()["jobs"]
    assert job["file_id"] == "invoice" and job["mode"] == "batch"
    account = {"role": "admin", "workspace": "local-drive-pilot", "email": "admin@example.test"}
    requests = []

    def provider(request):
        if request.method == "POST":
            requests.append(request)
            assert drive.documents["invoice"][1] == PROCESSING
            assert worker.jobs.demo_snapshot()["jobs"][0]["state"] == "submitting"
            assert worker.jobs.administrator_drive_original("drive-job:1") == pdf
            return httpx.Response(200, json={"id": "one-batch"})
        if request.url.path.endswith("/results"):
            return httpx.Response(200, text=json.dumps({
                "custom_id": "1", "response": {"status_code": 200, "request_id": "one-result",
                    "body": {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}}
            }))
        return httpx.Response(200, json={"status": "completed"})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        bridge = BridgeClient(client=client, api_key="mock", base_url="https://bridge.example/v1",
                              model="gemini-3.5-flash-lite", prompt="extract")
        path = tmp_path / "batch.sqlite"
        with closing(worker.batch_candidates()) as candidates:
            assert NativeBatches(path, bridge, usage, lambda: 100).submit(
                account, worker.jobs, candidates) == "one-batch"
        drive.fail = (FAILED, "before")
        reopened = NativeBatches(path, bridge, usage, lambda: 100)
        route = lambda batch, repo, job, outcome: worker.route_batch(job, outcome)
        with pytest.raises(TimeoutError):
            reopened.poll({account["workspace"]: worker.jobs}, route=route)
        drive.fail = None
        assert reopened.poll({account["workspace"]: worker.jobs}, route=route) == 1
        assert reopened.poll({account["workspace"]: worker.jobs}, route=route) == 0
    assert len(requests) == 1
    assert drive.documents["invoice"][1] == FAILED
    assert worker.jobs.trace_summary(1)["state"] == "routed"


@pytest.mark.parametrize(("change", "folder"), [
    ({}, PROCESSED),
    ({"review_required": True}, REVIEW),
    ({"total": "1.00"}, REVIEW),
    ({"subtotal": None}, REVIEW),
    ({"line_items": []}, REVIEW),
    ({"unexpected": "key"}, FAILED),
])
def test_decisions_and_duplicate_replay(setup, change, folder):
    drive, worker = setup
    drive.upload("invoice", b"%PDF-1.4\nclear\n%%EOF")
    bridge = Bridge({**EXPECTED, "category": "Office Supplies", **change})
    plan = worker.preview()
    worker.run(plan, bridge)
    assert drive.documents["invoice"] == (b"%PDF-1.4\nclear\n%%EOF", folder)
    drive.upload("copy", b"%PDF-1.4\nclear\n%%EOF")
    assert worker.preview() == {}
    worker.run({}, bridge)
    evidence = worker.jobs.demo_snapshot()
    assert len(evidence["jobs"]) == 1
    assert sum(event["event"] == "duplicate_seen" for event in evidence["events"]) == 1
    assert bridge.calls == [b"%PDF-1.4\nclear\n%%EOF"]


@pytest.mark.parametrize("timing", ["before", "after"])
def test_lost_route_response_reuses_persisted_extraction(setup, timing):
    drive, worker = setup
    drive.upload("invoice", b"%PDF-1.4\nclear\n%%EOF")
    drive.fail = (PROCESSED, timing)
    bridge = Bridge()
    plan = worker.preview()
    if timing == "before":
        with pytest.raises(TimeoutError):
            worker.run(plan, bridge)
        assert worker.jobs.demo_snapshot()["jobs"][0]["state"] == "extracted"
    else:
        worker.run(plan, bridge)
    drive.fail = None
    worker.run(worker.preview(), bridge)
    assert drive.documents["invoice"] == (b"%PDF-1.4\nclear\n%%EOF", PROCESSED)
    assert len(bridge.calls) == 1


def test_request_cap_concurrent_replay_and_uncertain_submission(setup):
    drive, worker = setup
    drive.upload("a", b"%PDF-1.4\nclear\n%%EOF")
    drive.upload("b", b"%PDF-1.4\nreview\n%%EOF")
    drive.upload("unapproved", b"%PDF-1.4\nprivate\n%%EOF")
    bridge = Bridge(uncertain=True)
    plan = worker.preview()
    assert len(plan) == 1

    def attempt():
        try:
            worker.run(plan, bridge)
        except ValueError as error:
            assert "Preview again" in str(error)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: attempt(), range(2)))
    assert bridge.calls == [b"%PDF-1.4\nclear\n%%EOF"]
    assert worker.jobs.demo_snapshot()["jobs"][0]["state"] == "uncertain"
    assert list(worker.preview()) == ["b"]
    assert drive.documents["unapproved"][1] == INBOX


def test_dashboard_requires_local_host_preview_and_explicit_approval(setup):
    drive, worker = setup
    drive.upload("invoice", b"%PDF-1.4\nclear\n%%EOF")
    bridge = Bridge()
    dashboard = create_dashboard(lambda: worker, lambda _: bridge, worker.jobs)
    with TestClient(dashboard, base_url=ORIGIN) as client:
        assert client.get("/", headers={"host": "external.example"}).status_code == 400
        assert client.post("/preview").status_code == 403
        token = re.search(r'"X-Demo-Token": "([^"]+)"', client.get("/").text)[1]
        headers = {"x-demo-token": token}
        assert client.post("/preview", headers={**headers, "origin": "https://external.example"}).status_code == 403
        plan = client.post("/preview", headers=headers).json()
        assert plan["maximum_new_requests"] == 1
        url = "/run?ticket=" + plan["ticket"]
        assert client.post(url, headers=headers).status_code == 403
        assert bridge.calls == []
        assert client.post(url + "&approve_live=true", headers=headers).status_code == 200
        assert client.post(url + "&approve_live=true", headers=headers).status_code == 409
        status = client.get("/status", headers=headers).json()
        assert status["counts"]["Processed"] == 1
        assert status["reported_total_ngn"] == "0.25"
        assert status["submission_intents"] == 1
    with TestClient(public_app) as client:
        assert client.post("/run").status_code == 404
        assert client.get("/status").status_code == 404

def test_restart_after_lost_move_to_processing(setup):
    drive, worker = setup
    drive.upload("invoice", b"%PDF-1.4\nclear\n%%EOF")
    bridge = Bridge()
    drive.fail = (PROCESSING, "after")
    with pytest.raises(TimeoutError):
        worker.run(worker.preview(), bridge)
    assert bridge.calls == []
    assert drive.documents["invoice"][1] == PROCESSING
    restarted = DemoRun(drive, worker.journal.path, hashes=worker.hashes)
    drive.fail = None
    restarted.run(restarted.preview(), bridge)
    assert drive.documents["invoice"] == (b"%PDF-1.4\nclear\n%%EOF", PROCESSED)
    assert bridge.calls == [b"%PDF-1.4\nclear\n%%EOF"]


def test_changed_plan_is_rejected_before_bridge_call(setup):
    drive, worker = setup
    drive.upload("invoice", b"%PDF-1.4\nclear\n%%EOF")
    plan = worker.preview()
    drive.documents["invoice"] = (b"%PDF-1.4\nreview\n%%EOF", INBOX)
    bridge = Bridge()
    with pytest.raises(ValueError):
        worker.run(plan, bridge)
    assert bridge.calls == []
    assert drive.moves == []


def test_expired_submission_is_quarantined_on_restart(setup):
    drive, worker = setup
    drive.upload("invoice", b"%PDF-1.4\nclear\n%%EOF")
    worker.preview()
    job_id = worker.jobs.demo_snapshot()["jobs"][0]["id"]
    assert worker.jobs.bind_demo_file(job_id, "invoice", "invoice.pdf")
    fence = worker.jobs.claim(job_id, "crashed", 1, 5)
    assert worker.jobs.start_submission(job_id, "crashed", fence, 2)
    drive.move("invoice", INBOX, PROCESSING)
    restarted = DemoRun(drive, worker.journal.path, clock=lambda: 10, hashes=worker.hashes)
    bridge = Bridge()
    restarted.run(restarted.preview(), bridge)
    assert bridge.calls == []
    assert worker.jobs.demo_snapshot()["jobs"][0]["state"] == "uncertain"
