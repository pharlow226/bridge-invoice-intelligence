from concurrent.futures import ThreadPoolExecutor
from hashlib import md5
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.drive_client import DriveClient, FOLDER_MIME_TYPE
from app.job_repository import InvoiceJobRepository
from app.reviewer_drive_storage import REVIEWER_FOLDERS, ReviewerDriveStorage

PDF = b"%PDF-1.4\nSynthetic reviewer invoice\n%%EOF"


class SandboxDrive:
    def __init__(self):
        self.api = Mock()
        self.files = self.api.files()
        self.files.get.side_effect = lambda fileId, **kw: self.reply(self.items[fileId])
        self.files.list.side_effect = self.list
        self.files.create.side_effect = self.create
        self.files.generateIds.side_effect = self.reserve
        self.files.get_media.side_effect = lambda fileId, **kw: self.reply(self.pdfs[fileId])
        self.files.update.side_effect = self.move
        self.files.delete.side_effect = self.delete
        self.api.permissions().list.side_effect = lambda fileId, **kw: self.reply({
            "permissions": [{"type": "anyone", "role": "reader"} if fileId in self.shared
                            else {"type": "user", "role": "owner"}],
        })
        self.items = {
            "reviewers": {"id": "reviewers", "name": "Demo Reviewer Workspace", "mimeType": FOLDER_MIME_TYPE},
            "admin": {"id": "admin", "name": "Bridge Invoice Intelligence", "mimeType": FOLDER_MIME_TYPE},
        }
        self.pdfs, self.shared = {}, set()
        self.counter = self.uploads = 0
        self.lose_upload = False
        self.lose_move = False

    @staticmethod
    def reply(value):
        return SimpleNamespace(execute=lambda: value)

    def reserve(self, **kwargs):
        self.counter += 1
        return self.reply({"ids": [f"reserved-{self.counter}"]})

    def list(self, q, **kwargs):
        parent = q.split("'")[1]
        matches = [row for row in self.items.values() if row.get("parents") == [parent]]
        if "name = '" in q:
            name = q.split("name = '")[1].split("'")[0]
            matches = [row for row in matches if row["name"] == name]
        return self.reply({"files": matches})

    def create(self, body, media_body=None, **kwargs):
        key = body["id"]
        if key not in self.items:
            self.items[key] = body.copy()
            if media_body:
                self.uploads += 1
                self.pdfs[key] = PDF
                self.items[key]["md5Checksum"] = md5(PDF, usedforsecurity=False).hexdigest()
                if self.lose_upload:
                    self.lose_upload = False
                    raise TimeoutError
        return self.reply(self.items[key])

    def move(self, fileId, addParents, **kwargs):
        self.items[fileId]["parents"] = [addParents]
        if self.lose_move:
            self.lose_move = False
            raise TimeoutError
        return self.reply(self.items[fileId])

    def delete(self, fileId, **kwargs):
        self.items.pop(fileId)
        self.pdfs.pop(fileId)
        return self.reply(None)


def setup(tmp_path, workspace="a" * 32, service=None):
    sandbox = service or SandboxDrive()
    repo = InvoiceJobRepository(tmp_path / f"{workspace}.sqlite")
    storage = ReviewerDriveStorage(DriveClient(sandbox.api, "reviewers"), tmp_path / workspace, workspace, "admin")
    return sandbox, repo, storage


def test_lost_upload_concurrent_replay_and_routing(tmp_path):
    drive, repo, storage = setup(tmp_path)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda doc: repo.register_document("portal", doc, "1", PDF, filename=doc),
                                ("first", "second")))
    assert len({job for job, _ in results}) == 1
    item = repo.portal_documents()[0]
    job = item["job_id"]
    drive.lose_upload = True
    with pytest.raises(TimeoutError):
        storage.prepare(repo, item)
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(lambda _: storage.prepare(repo, item), range(2))) == [PDF, PDF]
    assert storage.download(item) == PDF
    assert drive.uploads == 1
    assert repo.portal_pdf(item["document_id"]) is None
    assert repo.register_document("portal", "third", "1", PDF, filename="third") == (job, False)
    assert repo.portal_pdf("third") is None
    assert sorted(d["name"] for d in drive.items.values() if d.get("mimeType") == FOLDER_MIME_TYPE
                  and d.get("name") in REVIEWER_FOLDERS) == sorted(REVIEWER_FOLDERS)
    fence = repo.claim(job, "worker", 100, 10)
    assert repo.start_submission(job, "worker", fence, 100)
    assert repo.record_extraction(job, "worker", fence, 100, {"invoice_number": "synthetic"})
    drive.lose_move = True
    with pytest.raises(TimeoutError):
        storage.route(repo, item, "04_Human_Review")
    assert repo.trace_summary(job)["state"] == "extracted"
    storage.route(repo, item, "04_Human_Review")
    storage.route(repo, item, "04_Human_Review")
    assert drive.files.update.call_count == 2
    assert repo.trace_summary(job)["state"] == "routed"
    assert [event["stage"] for event in repo.events(job=job)].count("routing") == 1
    assert storage.expire(repo, item)
    assert not storage.expire(repo, item)
    assert storage.download(item) is None
    assert repo.trace_summary(job)["extraction_json"] is None
    assert "admin" in drive.items


def test_retention_recovers_a_lost_delete_response_and_serializes_retry(tmp_path):
    from googleapiclient.errors import HttpError

    drive, repo, storage = setup(tmp_path)
    repo.register_document("portal", "document", "1", PDF, filename="synthetic.pdf")
    item = repo.portal_documents()[0]
    assert storage.prepare(repo, item) == PDF
    original_get = drive.files.get.side_effect

    def get(fileId, **kwargs):
        if fileId not in drive.items:
            raise HttpError(SimpleNamespace(status=404, reason="Not Found"), b"")
        return original_get(fileId, **kwargs)

    def interrupted_delete(fileId, **kwargs):
        drive.delete(fileId, **kwargs)
        raise TimeoutError

    drive.files.get.side_effect = get
    drive.files.delete.side_effect = interrupted_delete
    with pytest.raises(TimeoutError):
        storage.expire(repo, item)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: storage.expire(repo, item), range(2))) == [False, True]
    assert drive.files.delete.call_count == 1
    assert storage.download(item) is None


def test_reviewer_root_and_workspace_fail_closed(tmp_path):
    drive, repo, first = setup(tmp_path)
    _, other_repo, other = setup(tmp_path, "b" * 32, drive)
    repo.register_document("portal", "first", "1", PDF, filename="first")
    other_repo.register_document("portal", "other", "1", PDF, filename="other")
    first_doc = repo.portal_documents()[0]
    assert first.prepare(repo, first_doc) == PDF
    assert other.download(other_repo.portal_documents()[0]) is None
    drive.items["reviewers"]["parents"] = ["admin"]
    with pytest.raises(ValueError, match="overlaps"):
        other.prepare(other_repo, other_repo.portal_documents()[0])
    drive.items["reviewers"].pop("parents")
    drive.shared.add("reviewers")
    with pytest.raises(ValueError, match="private"):
        first.download(first_doc)


def test_portal_proxy_rejects_cross_workspace_and_expired_documents(tmp_path):
    from datetime import datetime, timezone

    from fastapi.testclient import TestClient

    from app.portal import LOCAL_ORIGIN, create_portal
    from app.runtime_settings import RuntimeSettings

    now = [datetime.now(timezone.utc).timestamp()]
    password = "private-test-password"
    fake = Mock()
    fake.download.return_value = PDF
    app = create_portal(tmp_path, settings=RuntimeSettings(demo_password=password), clock=lambda: now[0],
                        reviewer_storage=lambda *_: fake)
    app.state.accounts.provision("someone@example.test", password, "reviewer")
    account = next(row for row in app.state.accounts.workspaces() if row["email"] == "demo@faloyesamuel.com")
    directory = tmp_path / account["workspace"]
    directory.mkdir()
    repo = InvoiceJobRepository(directory / "jobs.sqlite")
    repo.register_document("portal", "owned", "1", PDF, filename="private.pdf")
    received = repo.portal_documents()[0]["first_received"]
    now[0] = datetime.fromisoformat(received).replace(tzinfo=timezone.utc).timestamp()
    with TestClient(app, base_url=LOCAL_ORIGIN) as owner, TestClient(app, base_url=LOCAL_ORIGIN) as other:
        for browser, email in [(owner, account["email"]), (other, "someone@example.test")]:
            assert browser.post("/portal/login", headers={"origin": LOCAL_ORIGIN},
                                json={"email": email, "password": password}).status_code == 204
        assert owner.get("/portal/documents/owned/pdf").content == PDF
        assert other.get("/portal/documents/owned/pdf").status_code == 404
        assert other.get("/portal/traces/job:1").status_code == 404
        now[0] += 24 * 3600 + 1
        # Session expiry is independent. Sign in again to exercise the document cutoff.
        assert owner.post("/portal/login", headers={"origin": LOCAL_ORIGIN},
                          json={"email": account["email"], "password": password}).status_code == 204
        assert owner.get("/portal/documents/owned/pdf").status_code == 404
        assert owner.get("/portal/traces/job:1").status_code == 404
        assert "private.pdf" not in owner.get("/portal/report").text

def test_late_batch_result_does_not_restore_expired_original(tmp_path):
    drive, repo, storage = setup(tmp_path)
    job, _ = repo.register_document("portal", "sample", "1", PDF, filename="sample")
    item = repo.portal_documents()[0]
    assert storage.prepare(repo, item) == PDF
    fence = repo.claim(job, "batch", 100, 99)
    assert repo.start_submission(job, "batch", fence, 100)
    assert storage.expire(repo, item)
    assert repo.record_extraction(job, "batch", fence, 101, {"invoice_number": "synthetic"},
                                  cost_ngn="1.00")
    storage.route(repo, item, "03_Processed")
    storage.route(repo, item, "03_Processed")
    assert repo.processing_outcome(job) == {"retention_expired": True}
    assert repo.portal_documents()[0]["cost_ngn"] == "1.00"
    assert not drive.pdfs
    assert drive.files.update.call_count == 1

def test_queue_processes_reviewer_drive_original_once(tmp_path):
    from app.background_worker import PortalQueue
    from app.bridge_client import BridgeResult
    from app.runtime_settings import RuntimeSettings

    drive = SandboxDrive()
    queue = PortalQueue(tmp_path, RuntimeSettings(live_inference=True),
                        reviewer_storage=lambda root, workspace: ReviewerDriveStorage(
                            DriveClient(drive.api, "reviewers"), root / workspace, workspace, "admin"))
    queue.accounts.provision("reviewer@example.test", "secret-test-password", "reviewer")
    workspace, = queue.accounts.workspaces()
    directory = tmp_path / workspace["workspace"]
    directory.mkdir()
    jobs = InvoiceJobRepository(directory / "jobs.sqlite")
    jobs.register_document("portal", "a", "1", PDF, filename="first.pdf")
    jobs.register_document("portal", "b", "1", PDF, filename="duplicate.pdf")

    class Bridge:
        model = "mock-model"
        def __init__(self):
            self.calls = 0

        def complete(self, document, mime_type):
            self.calls += 1
            assert (document, mime_type) == (PDF, "application/pdf")
            return BridgeResult({}, 10, self.model, "reviewer-test-request", {}, "1.00")

    bridge = Bridge()
    assert queue.process(bridge) == 1
    assert queue.process(bridge) == 0
    assert bridge.calls == drive.uploads == 1
    assert jobs.trace_summary(1)["state"] == "routed"
    assert queue.usage.summary("reviewer@example.test")["reported"] == 100
