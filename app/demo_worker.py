"""Manually run a bounded, single-host demonstration on approved synthetic PDFs."""

import hashlib
import json
import os
import re
import time
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from app.drive_client import FOLDER_NAMES
from app.drive_state import DriveState
from app.execution_events import TRIGGER, source_execution, stamp
from app.job_repository import InvoiceJobRepository
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.synthetic_demo import admin_synthetic_demo_authorization
from app.usage_ledger import AdmissionDenied
from app.scan_history import scan_counts, scan_increment

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "data/drive-stage4b.json"
DEMO_PDF = ROOT / "evaluation/demo/clear-invoice.pdf"
INBOX, PROCESSING, PROCESSED, REVIEW, FAILED, *_ = FOLDER_NAMES
MAX_REQUESTS = 1


class InvoiceRejected(ValueError):
    """The scoped source is accessible, but its document failed admission."""


def approved_hashes():
    cases = json.loads((ROOT / "evaluation/metadata/cases.json").read_bytes())
    configured = {value.strip().lower() for value in os.getenv("DRIVE_APPROVED_PDF_SHA256", "").split(",")
                  if value.strip()}
    if any(not re.fullmatch(r"[a-f0-9]{64}", value) for value in configured):
        raise ValueError("Drive approval list must contain SHA-256 digests")
    return configured | {cases["invoice-001"]["sha256"], hashlib.sha256(DEMO_PDF.read_bytes()).hexdigest()}


class DemoRun:
    def __init__(self, drive, state_path=STATE, clock=None, hashes=None, usage=None,
                 admin_account=None, admin_workspace="local-drive-pilot"):
        self.drive = drive
        self.journal = DriveState(state_path, drive.root_id)
        self.jobs = InvoiceJobRepository(state_path.with_suffix(".sqlite"))
        self.clock = clock or (lambda: int(time.time()))
        self.engine = ProcessingEngine(self.jobs, self.clock)
        self.usage = usage
        self.admin_account = admin_account
        self.admin_workspace = admin_workspace
        self.authorized = usage is not None and usage.settings.admin_admission == "authorized" and hashes is None
        self.hashes = approved_hashes() if hashes is None else hashes

    def _folders(self, state):
        folders = state["folders"]
        for name in (INBOX, PROCESSING, PROCESSED, REVIEW, FAILED):
            self.drive.verify_workflow_folder(folders[name], name)
        return folders

    def _document(self, file_id, parents):
        old = self.drive.metadata(file_id)
        if old["mimeType"] != "application/pdf" or old["parents"] not in [[p] for p in parents]:
            raise ValueError("Unexpected demo file location or type")
        if self.authorized:
            size = str(old.get("size", ""))
            if not size.isdecimal() or not 0 < int(size) <= self.usage.settings.max_file_bytes:
                raise InvoiceRejected("Drive PDF has a missing or out-of-range size")
        document = self.drive.download(file_id)
        if self.authorized:
            from app.portal import validate_pdf
            if len(document) > self.usage.settings.max_file_bytes:
                raise InvoiceRejected("PDF exceeds configured size limit")
            try:
                validate_pdf(document, self.usage.settings.max_pages)
            except HTTPException as error:
                if error.status_code != 422:
                    raise
                raise InvoiceRejected("PDF failed validation") from None
        new = self.drive.metadata(file_id)
        if any(old[key] != new[key] for key in ("parents", "modifiedTime", "mimeType")):
            raise ValueError("Drive file changed during verification")
        return new, document, hashlib.sha256(document).hexdigest()

    def _collect(self, folders, scheduled_at=None, eligible_file_ids=None, *, enqueue_mode=None):
        snapshot = self.jobs.demo_snapshot()
        jobs = {row["sha256"]: row for row in snapshot["jobs"]}
        candidates = {}
        used = set()
        for row in snapshot["jobs"]:
            if (row["file_id"] and row["state"] in {"queued", "claimed"} and (self.authorized or row["sha256"] in self.hashes)
                    and enqueue_mode is None and row["mode"] == "direct"
                    and (eligible_file_ids is None or row["file_id"] in eligible_file_ids)):
                _, _, digest = self._document(row["file_id"], (folders[INBOX], folders[PROCESSING]))
                if digest != row["sha256"]:
                    raise ValueError("Bound PDF no longer matches its job")
                candidates[row["file_id"]] = digest
                used.add(digest)
        scan_started = stamp()
        entries = self.drive.discover_invoices(folders[INBOX])
        scan_counts("drive", discovered=len(entries), eligible=0, registered=0, duplicates=0,
                    skipped=0, queued_candidates=0)
        scan_duration = stamp() - scan_started
        terminal_sightings = self.jobs.terminal_drive_sightings()
        known_checksums = self.jobs.drive_sighting_checksums()
        for entry in sorted(entries, key=lambda item: item["id"]):
            if entry["mimeType"] != "application/pdf":
                scan_increment("drive", "skipped")
                continue
            file_id = entry["id"]
            if eligible_file_ids is not None and file_id not in eligible_file_ids:
                continue
            entry_rev = entry.get("modifiedTime")
            entry_md5 = entry.get("md5Checksum")
            if isinstance(entry_rev, str) and entry_rev.strip():
                sig_key = (file_id, entry_rev)
                terminal = terminal_sightings.get(sig_key)
                saved_md5 = known_checksums.get(sig_key)
                md5_ok = (saved_md5 is None or entry_md5 is None or saved_md5 == entry_md5)
                if terminal is not None and md5_ok:
                    # Terminal-state metadata short-circuit: this exact (file_id, modifiedTime)
                    # was already hashed, deduplicated, and linked to a canonically routed job.
                    # Skip PDF download, SHA-256 hashing, redundant event writes, and inference.
                    scan_increment("drive", "previous")
                    continue
            started = stamp()
            try:
                metadata, document, digest = self._document(file_id, (folders[INBOX],))
            except InvoiceRejected:
                scan_increment("drive", "skipped")
                continue
            if not self.authorized and digest not in self.hashes:
                scan_increment("drive", "skipped")
                continue
            scan_increment("drive", "eligible")
            trigger_id = (TRIGGER.get() or {}).get("trigger_id")
            trace = source_execution("drive", f"{file_id}:{trigger_id}" if trigger_id else file_id)
            if scheduled_at is not None:
                self.jobs.trace(trace, "scheduler_trigger", source="drive", started=scheduled_at, once=True)
            self.jobs.trace(trace, "drive_scan", source="drive", started=scan_started,
                            duration=scan_duration, once=True)
            self.jobs.trace(trace, "drive_read", source="drive", started=started, once=True)
            job_id, created = self.engine.receive("drive", file_id, metadata["modifiedTime"], document)
            self.jobs.record_drive_checksum(file_id, metadata["modifiedTime"], metadata.get("md5Checksum"))
            scan_increment("drive", "registered" if created else "duplicates")
            if enqueue_mode:
                self.jobs.save_administrator_drive_original(job_id, document)
            if trigger_id:
                self.jobs.trace_bind(trace, job_id)
            job = jobs.get(digest)
            if file_id in candidates:
                continue
            if digest in used or (job and (job["file_id"] or job["state"] != "queued"
                                          or (enqueue_mode is None and job["mode"] != "direct"))):
                self.jobs.demo_event(job_id, file_id, "duplicate_seen")
                continue
            candidates[file_id] = digest
            used.add(digest)
            if enqueue_mode:
                self.jobs.bind_demo_file(job_id, file_id, metadata["name"], mode=enqueue_mode)
                scan_increment("drive", "queued_candidates")
        if enqueue_mode:
            return candidates
        return dict(list(candidates.items())[:MAX_REQUESTS])

    def enqueue(self, mode, *, scheduled_at=None, eligible_file_ids=None):
        if mode not in {"direct", "batch"}:
            raise ValueError("ADMIN_DRIVE_PROCESSING_MODE must be direct or batch")
        with self.journal.locked() as state:
            return len(self._collect(self._folders(state), scheduled_at, eligible_file_ids, enqueue_mode=mode))

    def _record_deferral(self, job_id, denial, *, mode="direct"):
        public = denial.public_for("admin")
        self.jobs.record_deferral(
            job_id, code=public["code"], scope=public["scope"], reason=public["message"],
            now=int(self.clock()), mode=mode, trace_code=denial.trace_code_for("admin"),
        )

    def drain(self, bridge):
        with self.journal.locked() as state:
            folders = self._folders(state)
            self.jobs.recover_expired(self.clock())
            if self.usage is not None:
                self.usage.recover_workspace(self.admin_workspace, self.jobs, role="admin")
            processed = 0
            failed = False
            for row in self.jobs.demo_snapshot()["jobs"]:
                if not row["file_id"] or row["mode"] != "direct":
                    continue
                job = row["id"]
                try:
                    if row["state"] == "extracted" and row["outcome_json"]:
                        outcome = json.loads(row["outcome_json"])
                        self._record_usage(job, outcome)
                        self._route(folders, job, row["file_id"], row["sha256"], outcome["decision"]["folder"])
                    elif row["state"] == "queued":
                        if self.usage is not None:
                            denial = self.usage.check_admission(
                                workspace=self.admin_workspace, role="admin", mode="direct", job=job,
                            )
                            if denial is not None:
                                if denial.code != "DUPLICATE_ATTEMPT":
                                    self._record_deferral(job, denial, mode="direct")
                                continue
                        processed += bool(self._process(
                            folders, row["file_id"], row["sha256"], uuid4().hex, bridge,
                            portal_upload=self.jobs.first_source(job) == "portal",
                        ))
                except Exception:
                    self.jobs.trace(f"drive-queue:{job}", "failure", job=job,
                                    source="drive", status="failed", code="DRIVE_QUEUE_ITEM_FAILED")
                    failed = True
            if failed:
                raise RuntimeError("One or more Drive jobs require recovery")
            return processed

    def batch_candidates(self):
        with self.journal.locked() as state:
            folders = self._folders(state)
            queued = [row for row in self.jobs.demo_snapshot()["jobs"]
                      if row["mode"] == "batch" and row["state"] == "queued" and row["file_id"]]
            if not queued:
                return
            if self.usage is not None:
                denial = self.usage.check_admission(
                    workspace=self.admin_workspace, role="admin", mode="batch",
                )
                if denial is not None:
                    for row in queued:
                        if denial.code != "DUPLICATE_ATTEMPT":
                            self._record_deferral(row["id"], denial, mode="batch")
                    return
            for row in queued:
                file_id = row["file_id"]
                try:
                    _, _, digest = self._document(file_id, (folders[INBOX], folders[PROCESSING]))
                    if digest != row["sha256"] or (not self.authorized and digest not in self.hashes
                                                   and self.jobs.first_source(row["id"]) != "portal"):
                        raise ValueError("Batch document changed or lacks approval")
                    self.drive.move(file_id, folders[INBOX], folders[PROCESSING])
                    _, document, digest = self._document(file_id, (folders[PROCESSING],))
                    if digest != row["sha256"]:
                        raise ValueError("Batch document changed before submission")
                    self.jobs.save_administrator_drive_original(row["id"], document)
                except Exception:
                    self.jobs.trace(f"drive-batch:{row['id']}", "failure", job=row["id"],
                                    source="drive", status="failed", code="DRIVE_PREPARATION_FAILED")
                    continue
                yield row["id"], document

    def route_batch(self, job, outcome):
        with self.journal.locked() as state:
            row = next(row for row in self.jobs.demo_snapshot()["jobs"] if row["id"] == job)
            if row["state"] == "routed":
                return
            self._route(self._folders(state), job, row["file_id"], row["sha256"],
                        outcome["decision"]["folder"])

    def preview(self, *, scheduled_at=None, eligible_file_ids=None):
        with self.journal.locked() as state:
            return self._collect(self._folders(state), scheduled_at, eligible_file_ids)

    def run(self, approved, bridge, *, eligible_file_ids=None):
        if len(approved) > MAX_REQUESTS:
            raise ValueError("Request limit exceeded")
        owner = uuid4().hex
        with self.journal.locked() as state:
            folders = self._folders(state)
            self.jobs.recover_expired(self.clock())
            for row in self.jobs.demo_snapshot()["jobs"]:
                if row["mode"] == "direct" and row["file_id"] and row["state"] == "extracted" and row["outcome_json"]:
                    outcome = json.loads(row["outcome_json"])
                    self._record_usage(row["id"], outcome)
                    self._route(folders, row["id"], row["file_id"], row["sha256"],
                                outcome["decision"]["folder"])
            if self._collect(folders, eligible_file_ids=eligible_file_ids) != approved:
                raise ValueError("Incoming candidates changed. Preview again.")
            for file_id, digest in approved.items():
                self._process(folders, file_id, digest, owner, bridge)

    def _process(self, folders, file_id, digest, owner, bridge, *, portal_upload=False):
        started = stamp()
        metadata, document, actual = self._document(file_id, (folders[INBOX], folders[PROCESSING]))
        if actual != digest or (not self.authorized and digest not in self.hashes and not portal_upload):
            raise ValueError("Approved document changed")
        job_id, _ = self.engine.receive("drive", file_id, metadata["modifiedTime"], document)
        self.jobs.save_administrator_drive_original(job_id, document)
        execution = f"drive-preparation:{job_id}:{owner}"
        self.jobs.trace(execution, "drive_read", job=job_id, source="drive", started=started,
                        duration=stamp() - started)
        if not self.jobs.bind_demo_file(job_id, file_id, metadata["name"]):
            return
        fence = self.jobs.claim(job_id, owner, self.clock(), 300)
        if fence is None:
            return
        try:
            started = stamp()
            self.drive.move(file_id, folders[INBOX], folders[PROCESSING])
            self.jobs.trace(execution, "drive_move_processing", job=job_id, source="drive", started=started,
                            duration=stamp() - started)
            started = stamp()
            _, document, actual = self._document(file_id, (folders[PROCESSING],))
            if actual != digest:
                raise ValueError("Document changed or lease expired before submission")
            self.jobs.trace(execution, "drive_verify_processing", job=job_id, source="drive", started=started,
                            duration=stamp() - started)
        except Exception:
            self.jobs.release_claim(job_id, owner, fence)
            raise
        admission = None
        if self.usage is not None:
            workspace = self.admin_workspace
            demo_authorization = admin_synthetic_demo_authorization(
                self.usage.settings, "admin", document,
            )
            admission = ReviewerAdmission(self.usage, f"admin:{workspace}:{job_id}:{owner}", workspace,
                                          self.admin_account, self.jobs.first_source(job_id) or "drive",
                                          role="admin",
                                          synthetic_policy_override="allow_demo" if demo_authorization else None,
                                          synthetic_demo_authorization=demo_authorization)
        try:
            outcome = self.engine.submit(job_id, owner, fence, document, bridge, admission=admission)
        except AdmissionDenied as error:
            self.jobs.release_claim(job_id, owner, fence)
            if error.code != "DUPLICATE_ATTEMPT":
                self._record_deferral(job_id, error, mode="direct")
            return False
        if outcome.get("quarantined"):
            self.jobs.demo_event(job_id, file_id, "bridge_" + outcome["provider_error"])
            return
        self._record_usage(job_id, outcome)
        self._route(folders, job_id, file_id, digest, outcome["decision"]["folder"])
        return True

    def _record_usage(self, job_id, outcome):
        if self.usage is not None and "completed_at" in outcome:
            if attempt := outcome.get("billing_attempt"):
                self.usage.record_response(attempt, outcome["receipt"])
                return
            self.usage.record_admin_response(
                workspace="local-drive-pilot", account=self.admin_account, job=job_id,
                source=self.jobs.first_source(job_id) or "drive", mode="direct", receipt=outcome["receipt"],
                timestamp=outcome["completed_at"],
            )

    def _route(self, folders, job_id, file_id, digest, folder):
        destination = folders[folder]
        _, _, actual = self._document(file_id, (folders[PROCESSING], destination))
        if actual != digest:
            raise ValueError("Stored extraction no longer matches the Drive bytes")
        execution = f"drive-route:{job_id}"
        started = stamp()
        try:
            self.drive.move(file_id, folders[PROCESSING], destination)
        except Exception:
            if self.drive.metadata(file_id)["parents"] != [destination]:
                self.jobs.trace(execution, "failure", job=job_id, source="drive",
                                status="failed", code="ROUTING_FAILED", started=started)
                raise
        _, _, actual = self._document(file_id, (destination,))
        if actual == digest:
            self.jobs.trace(execution, "routing", job=job_id, source="drive", started=started,
                            metadata={"destination": folder}, once=True)
        if actual != digest or not self.jobs.mark_routed(job_id):
            raise ValueError("Routing confirmation failed")
        self.jobs.demo_event(job_id, file_id, "routed_" + folder)
