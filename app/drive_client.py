"""Google Drive v3 operations for a dedicated, explicitly configured folder."""

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

from app.bridge_client import DOCUMENT_TYPES

FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
FOLDER_NAMES = (
    "01_Incoming_Invoices", "02_Processing", "03_Processed", "04_Human_Review",
    "05_Failed", "06_Evaluation_Dataset", "07_Reports",
)
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
FILE_FIELDS = "id,name,mimeType,parents,driveId,trashed,size,md5Checksum,modifiedTime"


def _literal(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


class DriveClient:
    def __init__(self, service, root_id: str, *, root_name="Bridge Invoice Intelligence", folder_names=FOLDER_NAMES):
        if not root_id.strip() or root_id.strip() == "root":
            raise ValueError("GOOGLE_DRIVE_ROOT_ID must identify a dedicated folder")
        self.service = service
        self.files = service.files()
        self.root_id = root_id.strip()
        self.root_name = root_name
        self.folder_names = folder_names

    @classmethod
    def from_environment(cls, *, refresh: bool = False, reviewer=False) -> "DriveClient":
        from google.oauth2 import credentials, service_account
        from googleapiclient.discovery import build

        root_id = os.getenv("REVIEWER_DRIVE_ROOT_ID" if reviewer else "GOOGLE_DRIVE_ROOT_ID", "").strip()
        if not root_id or root_id == "root":
            raise ValueError("GOOGLE_DRIVE_ROOT_ID must identify a dedicated folder")
        mode = "oauth" if reviewer else os.getenv("GOOGLE_DRIVE_AUTH_MODE")
        if mode == "oauth":
            token_path = os.getenv("REVIEWER_DRIVE_OAUTH_TOKEN_FILE" if reviewer else "GOOGLE_DRIVE_OAUTH_TOKEN_FILE")
            if not token_path:
                raise ValueError("GOOGLE_DRIVE_OAUTH_TOKEN_FILE is required")
            if reviewer:
                admin_token = os.getenv("GOOGLE_DRIVE_OAUTH_TOKEN_FILE")
                if (not os.getenv("GOOGLE_DRIVE_ROOT_ID") or root_id == os.getenv("GOOGLE_DRIVE_ROOT_ID")
                        or (admin_token and Path(token_path).resolve() == Path(admin_token).resolve())):
                    raise ValueError("Reviewer Drive requires a separate root and credential file")
            identity = credentials.Credentials.from_authorized_user_file(token_path, scopes=[DRIVE_SCOPE])
        elif mode == "service_account":
            credential_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            if not credential_path:
                raise ValueError("GOOGLE_APPLICATION_CREDENTIALS is required")
            identity = service_account.Credentials.from_service_account_file(
                credential_path, scopes=[DRIVE_SCOPE],
            )
        else:
            raise ValueError("GOOGLE_DRIVE_AUTH_MODE must be oauth or service_account")
        if refresh:
            from google.auth.transport.requests import Request

            identity.refresh(Request())
        return cls(build("drive", "v3", credentials=identity, cache_discovery=False), root_id,
                   root_name="Demo Reviewer Workspace" if reviewer else "Bridge Invoice Intelligence")

    def _get_metadata(self, file_id: str) -> dict:
        return self.files.get(
            fileId=file_id, fields=FILE_FIELDS, supportsAllDrives=True,
        ).execute()

    def resolve_root(self) -> dict:
        folder = self._get_metadata(self.root_id)
        if folder.get("mimeType") != FOLDER_MIME_TYPE or folder.get("trashed"):
            raise ValueError("Configured Drive root must be an active folder")
        return folder

    def _children(self, parent: dict, filter_query: str) -> Iterator[dict]:
        options = {
            "q": f"{_literal(parent['id'])} in parents and trashed = false and ({filter_query})",
            "fields": f"nextPageToken,incompleteSearch,files({FILE_FIELDS})",
            "supportsAllDrives": True,
            "includeItemsFromAllDrives": True,
            "spaces": "drive",
            "pageSize": 100,
        }
        if parent.get("driveId"):
            options.update(corpora="drive", driveId=parent["driveId"])
        while True:
            page = self.files.list(**options).execute()
            if page.get("incompleteSearch"):
                raise RuntimeError("Drive folder search was incomplete")
            yield from page.get("files", [])
            token = page.get("nextPageToken")
            if not token:
                return
            options["pageToken"] = token

    def ensure_subfolders(self, state_path: Path) -> dict[str, str]:
        from app.drive_state import DriveState

        journal = DriveState(state_path, self.root_id)
        with journal.locked() as state:
            result = self._ensure_subfolders(journal, state)
            journal.save()
        return result

    def bind_existing_subfolders(self, state_path: Path) -> dict[str, str]:
        """Initialize the Drive journal from existing folders without changing Drive."""
        from app.drive_state import DriveState

        journal = DriveState(state_path, self.root_id)
        with journal.locked() as state:
            _, children = self._workflow_children()
            bindings = {}
            for name, ids in children.items():
                if len(ids) != 1:
                    raise ValueError(f"Expected one existing Drive workflow folder named {name}")
                folder_id = ids[0]
                for recorded in (state["folders"].get(name), state["pending"].get(name)):
                    if recorded and recorded != folder_id:
                        raise ValueError(f"Conflicting Drive workflow binding for {name}")
                self.verify_workflow_folder(folder_id, name)
                bindings[name] = folder_id
            if any(state["folders"].get(name) != folder_id or name in state["pending"]
                   for name, folder_id in bindings.items()):
                state["folders"].update(bindings)
                for name in bindings:
                    state["pending"].pop(name, None)
                journal.save()
            return bindings

    def _workflow_children(self):

        root = self.resolve_root()
        if root.get("name") != self.root_name:
            raise ValueError("Configured Drive root is not the named project folder")
        children = {name: [] for name in self.folder_names}
        for folder in self._children(root, f"mimeType = {_literal(FOLDER_MIME_TYPE)}"):
            if folder["name"] in children:
                children[folder["name"]].append(folder["id"])
        return root, children

    def _ensure_subfolders(self, journal, state: dict) -> dict[str, str]:
        root, children = self._workflow_children()
        if any(len(ids) > 1 for ids in children.values()):
            raise ValueError("Duplicate workflow folders require manual reconciliation")
        folders = state["folders"]
        pending = state["pending"]
        for name, ids in children.items():
            known = folders.get(name) or pending.get(name)
            if ids and known and ids[0] != known:
                raise ValueError("Drive workflow folder ID changed; manual reconciliation is required")
            if not ids and name in folders:
                raise ValueError("Recorded workflow folder is missing; manual reconciliation is required")
        for name, ids in children.items():
            if not ids:
                if name not in pending:
                    pending[name] = self._reserve_id()
                    journal.save()
                file_id = pending[name]
                folder = self._create_reserved(
                    {"id": file_id, "name": name, "mimeType": FOLDER_MIME_TYPE, "parents": [root["id"]]},
                )
                if (folder["id"] != file_id or folder.get("name") != name
                        or folder.get("mimeType") != FOLDER_MIME_TYPE
                        or folder.get("parents") != [root["id"]] or folder.get("trashed")):
                    raise ValueError("Drive folder creation could not be reconciled")
                ids.append(file_id)
            folders[name] = ids[0]
            pending.pop(name, None)
            journal.save()
        return dict(folders)

    def _reserve_id(self) -> str:
        return self.files.generateIds(count=1, space="drive", type="files").execute()["ids"][0]

    def _create_reserved(self, body: dict, **kwargs) -> dict:
        from googleapiclient.errors import HttpError

        try:
            return self.files.create(
                body=body, fields=FILE_FIELDS, supportsAllDrives=True, **kwargs,
            ).execute()
        except HttpError as error:
            if error.resp.status != 409:
                raise
            return self._get_metadata(body["id"])

    def upload_smoke_pdf(self, inbox_id: str, name: str, document: bytes, file_id: str) -> dict:
        from io import BytesIO

        from googleapiclient.http import MediaIoBaseUpload

        if self._workflow_folder(inbox_id)["name"] != FOLDER_NAMES[0]:
            raise ValueError("Smoke test upload requires the workflow inbox")
        media = MediaIoBaseUpload(BytesIO(document), mimetype="application/pdf", resumable=False)
        result = self._create_reserved(
            {"id": file_id, "name": name, "mimeType": "application/pdf", "parents": [inbox_id]},
            media_body=media,
        )
        parents = result.get("parents") or []
        if (result.get("id") != file_id or len(parents) != 1
                or result.get("mimeType") != "application/pdf" or result.get("trashed")):
            raise RuntimeError("Reserved Drive PDF could not be reconciled")
        if parents[0] != inbox_id:
            # A previously accepted upload may already have entered a later workflow folder.
            self._workflow_folder(parents[0])
        checksum = result.get("md5Checksum")
        if checksum is not None:
            if checksum != hashlib.md5(document, usedforsecurity=False).hexdigest():
                raise RuntimeError("Reserved Drive PDF content changed")
        elif self.download(file_id) != document:
            raise RuntimeError("Reserved Drive PDF content did not match")
        return result

    def discover_invoices(self, incoming_id: str) -> list[dict]:
        folder = self._workflow_folder(incoming_id)
        if folder.get("name") != FOLDER_NAMES[0]:
            raise ValueError("Invoice discovery requires the active incoming folder under the configured root")
        types = " or ".join(f"mimeType = {_literal(kind)}" for kind in sorted(DOCUMENT_TYPES))
        return list(self._children(folder, types))

    def _workflow_folder(self, folder_id: str) -> dict:
        folder = self._get_metadata(folder_id)
        if (folder.get("mimeType") != FOLDER_MIME_TYPE or folder.get("trashed")
                or folder.get("parents") != [self.root_id] or folder.get("name") not in self.folder_names):
            raise ValueError("Drive folder is outside the configured workflow")
        return folder

    def verify_workflow_folder(self, folder_id: str, name: str) -> None:
        if self._workflow_folder(folder_id)["name"] != name:
            raise ValueError("Drive workflow folder name does not match its recorded role")

    def metadata(self, file_id: str) -> dict:
        item = self._get_metadata(file_id)
        parents = item.get("parents", [])
        if item.get("trashed") or item.get("mimeType") not in DOCUMENT_TYPES or len(parents) != 1:
            raise ValueError("Expected an active PDF or JPEG in a workflow folder")
        self._workflow_folder(parents[0])
        return item

    def download(self, file_id: str) -> bytes:
        self.metadata(file_id)
        return self.files.get_media(fileId=file_id, supportsAllDrives=True).execute()

    def require_owner_only(self, file_id: str) -> None:
        permissions = self.service.permissions().list(
            fileId=file_id, supportsAllDrives=True, includePermissionsForView="published",
            fields="nextPageToken,permissions(type,role,view)",
        ).execute()
        grants = permissions.get("permissions", [])
        if (permissions.get("nextPageToken") or len(grants) != 1
                or grants[0].get("type") != "user" or grants[0].get("role") != "owner"
                or grants[0].get("view")):
            raise ValueError("Reviewer Drive storage must be private and owner-only")

    def delete_reviewer_pdf(self, file_id: str, digest: str) -> None:
        from googleapiclient.errors import HttpError

        try:
            original = self.download(file_id)
            if hashlib.sha256(original).hexdigest() != digest:
                raise ValueError("Reviewer file changed before retention cleanup")
            self.files.delete(fileId=file_id, supportsAllDrives=True).execute()
        except HttpError as error:
            if error.resp.status != 404:
                raise

    def move(self, file_id: str, source_id: str, destination_id: str) -> dict:
        """Move after the caller has durably recorded the intended transition."""
        metadata = self.metadata(file_id)
        parents = metadata.get("parents", [])
        if parents == [destination_id]:
            return metadata
        if parents != [source_id]:
            raise ValueError("Document is no longer in the expected source folder")
        self._workflow_folder(destination_id)
        return self.files.update(
            fileId=file_id, addParents=destination_id, removeParents=source_id,
            fields=FILE_FIELDS, supportsAllDrives=True,
        ).execute()
