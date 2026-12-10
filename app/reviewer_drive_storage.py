"""Drive originals for isolated reviewer workspaces. No sharing links are created."""

import hashlib
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.drive_client import DriveClient, FOLDER_MIME_TYPE, FOLDER_NAMES, _literal
from app.drive_state import DriveState
from app.execution_events import stamp
from app.financial_normalization import extract_verified_not_payable_evidence

REVIEWER_FOLDERS = tuple(name for name in FOLDER_NAMES if name != "06_Evaluation_Dataset")


class ReviewerDriveStorage:
    def __init__(self, container, directory, workspace, admin_root):
        if not re.fullmatch(r"[a-f0-9]{32}", workspace):
            raise ValueError("Invalid reviewer workspace identity")
        if not admin_root or container.root_id == admin_root:
            raise ValueError("Reviewer and administrator Drive roots must differ")
        self.container, self.workspace, self.admin_root = container, workspace, admin_root
        self.directory = Path(directory)
        self.journal = DriveState(self.directory / "reviewer-storage.json", container.root_id)
        self.name = "Reviewer-" + workspace

    @classmethod
    def configured(cls, root, workspace):
        return cls(DriveClient.from_environment(reviewer=True), root / workspace, workspace,
                   os.environ["GOOGLE_DRIVE_ROOT_ID"])

    def _verify_container(self):
        parent = self.container.resolve_root()
        if parent.get("name") != "Demo Reviewer Workspace" or parent.get("driveId"):
            raise ValueError("Reviewer Drive requires the dedicated private container")
        self.container.require_owner_only(self.container.root_id)
        ancestors = parent.get("parents") or []
        visited = {self.container.root_id}
        while ancestors:
            if len(ancestors) != 1 or ancestors[0] == self.admin_root or ancestors[0] in visited:
                raise ValueError("Reviewer Drive container overlaps administrator storage")
            visited.add(ancestors[0])
            ancestors = self.container._get_metadata(ancestors[0]).get("parents") or []
        return parent

    def _workspace(self, state, *, create):
        parent = self._verify_container()
        workspace_id = state.get("workspace_id")
        if not workspace_id:
            if not create:
                return None, {}
            workspace_id = state.get("workspace_pending")
            if workspace_id is None:
                matches = list(self.container._children(
                    parent, f"name = {_literal(self.name)} and mimeType = {_literal(FOLDER_MIME_TYPE)}",
                ))
                if matches:
                    raise ValueError("Reviewer folder exists without its private journal")
                workspace_id = state["workspace_pending"] = self.container._reserve_id()
                self.journal.save()
            self.container._create_reserved({"id": workspace_id, "name": self.name,
                                             "mimeType": FOLDER_MIME_TYPE, "parents": [self.container.root_id]})
        reviewer = DriveClient(self.container.service, workspace_id, root_name=self.name, folder_names=REVIEWER_FOLDERS)
        actual = reviewer.resolve_root()
        if (workspace_id == self.admin_root or actual.get("name") != self.name
                or actual.get("parents") != [self.container.root_id]):
            raise ValueError("Reviewer folder escaped its assigned container")
        reviewer.require_owner_only(workspace_id)
        if "workspace_id" not in state:
            state["workspace_id"] = workspace_id
            self.journal.save()
        if create:
            folders = reviewer.ensure_subfolders(self.directory / "reviewer-folders.json")
            state["workflow"] = folders
            self.journal.save()
        else:
            folders = state.get("workflow", {})
        for name, folder in folders.items():
            reviewer.verify_workflow_folder(folder, name)
            reviewer.require_owner_only(folder)
        return reviewer, folders

    @staticmethod
    def expired(item, now, retention_hours):
        cutoff = datetime.fromtimestamp(now, timezone.utc) - timedelta(hours=retention_hours)
        received = datetime.fromisoformat(item["first_received"]).replace(tzinfo=timezone.utc)
        return received <= cutoff

    def prepare(self, jobs, item):
        """Stage one canonical PDF, then move and verify its bytes before inference."""
        job = item["job_id"]
        with self.journal.locked() as state:
            entries = state.setdefault("documents", {})
            entry = entries.get(str(job))
            if entry and entry.get("expired"):
                return None
            drive, folders = self._workspace(state, create=True)
            if entry is None:
                pdf = jobs.portal_pdf(item["document_id"])
                if not pdf:
                    return None
                if hashlib.sha256(pdf).hexdigest() != item["sha256"]:
                    raise ValueError("Staged PDF hash changed")
                entry = entries[str(job)] = {"id": drive._reserve_id(), "uploaded": False}
                self.journal.save()
            if not entry["uploaded"]:
                pdf = jobs.portal_pdf(item["document_id"])
                if not pdf or hashlib.sha256(pdf).hexdigest() != item["sha256"]:
                    raise ValueError("Reviewer staged PDF unavailable")
                started = stamp()
                drive.upload_smoke_pdf(folders[FOLDER_NAMES[0]], f"Reviewer invoice {job}.pdf", pdf, entry["id"])
                drive.require_owner_only(entry["id"])
                entry["uploaded"] = True
                self.journal.save()
                jobs.trace(f"reviewer-drive:{job}", "reviewer_drive_uploaded", job=job, source="drive",
                           started=started, once=True)
                # Preserve minimal hash-bound payment-restriction evidence before clearing staged PDF bytes.
                if hasattr(jobs, "save_supplement"):
                    evidence = extract_verified_not_payable_evidence(pdf)
                    jobs.save_supplement(
                        job_id=job,
                        workspace=self.workspace,
                        sha256=item["sha256"],
                        kind="payment_restriction",
                        source="verified_pdf_text",
                        page=evidence.get("page"),
                        supporting_text=evidence["supporting_text"],
                        verification_method=evidence["verification_method"],
                        payload={
                            "checked": evidence["checked"],
                            "has_not_payable": evidence["has_not_payable"],
                        },
                        recorded_at=int(time.time()),
                        correction_version=1,
                    )
            jobs.clear_staged_pdf(job)
            started = stamp()
            drive.move(entry["id"], folders[FOLDER_NAMES[0]], folders[FOLDER_NAMES[1]])
            if drive.metadata(entry["id"])["parents"] != [folders[FOLDER_NAMES[1]]]:
                raise ValueError("Reviewer Processing move could not be verified")
            jobs.trace(f"reviewer-drive:{job}", "drive_processing", job=job, source="drive",
                       started=started, once=True)
            return self._verified_download(drive, entry, item)

    @staticmethod
    def _verified_download(drive, entry, item):
        drive.require_owner_only(entry["id"])
        data = drive.download(entry["id"])
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("Reviewer Drive content hash changed")
        return data

    def download(self, item):
        with self.journal.locked() as state:
            entry = state.get("documents", {}).get(str(item["job_id"]))
            if not entry or entry.get("expired") or not entry.get("uploaded"):
                return None
            drive, folders = self._workspace(state, create=False)
            if not folders:
                raise ValueError("Reviewer workflow is unavailable")
            return self._verified_download(drive, entry, item)

    def route(self, jobs, item, folder):
        job = item["job_id"]
        if folder not in FOLDER_NAMES[2:5]:
            raise ValueError("Invalid reviewer routing destination")
        with self.journal.locked() as state:
            entry = state["documents"][str(job)]
            if entry.get("expired"):
                jobs.redact_reviewer_job(job, settled=True)
                return
            drive, folders = self._workspace(state, create=False)
            self._verified_download(drive, entry, item)
            started = stamp()
            drive.move(entry["id"], folders[FOLDER_NAMES[1]], folders[folder])
            if drive.metadata(entry["id"])["parents"] != [folders[folder]]:
                raise ValueError("Reviewer destination could not be verified")
            jobs.trace(f"reviewer-drive:{job}", "routing", job=job, source="drive", started=started,
                       metadata={"destination": folder}, once=True)
        jobs.mark_routed(job)

    def expire(self, jobs, item, *, settled=False):
        job = item["job_id"]
        with self.journal.locked() as state:
            entry = state.get("documents", {}).get(str(job))
            if entry and entry.get("expired"):
                jobs.redact_reviewer_job(job, settled=settled)
                return False
            if entry:
                drive, folders = self._workspace(state, create=False)
                if not folders:
                    raise ValueError("Reviewer workflow unavailable for retention")
                drive.delete_reviewer_pdf(entry["id"], item["sha256"])
            state.setdefault("documents", {})[str(job)] = {"expired": True}
            self.journal.save()
            jobs.redact_reviewer_job(job, settled=settled)
            return True
