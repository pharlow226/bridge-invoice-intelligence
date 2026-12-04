"""Google Drive v3 operations for a dedicated, explicitly configured folder."""

import os
from collections.abc import Iterator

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
    def __init__(self, service, root_id: str):
        if not root_id.strip() or root_id.strip() == "root":
            raise ValueError("GOOGLE_DRIVE_ROOT_ID must identify a dedicated folder")
        self.files = service.files()
        self.root_id = root_id.strip()

    @classmethod
    def from_environment(cls) -> "DriveClient":
        from google.oauth2 import credentials, service_account
        from googleapiclient.discovery import build

        root_id = os.getenv("GOOGLE_DRIVE_ROOT_ID", "").strip()
        if not root_id or root_id == "root":
            raise ValueError("GOOGLE_DRIVE_ROOT_ID must identify a dedicated folder")
        mode = os.getenv("GOOGLE_DRIVE_AUTH_MODE")
        if mode == "oauth":
            token_path = os.getenv("GOOGLE_DRIVE_OAUTH_TOKEN_FILE")
            if not token_path:
                raise ValueError("GOOGLE_DRIVE_OAUTH_TOKEN_FILE is required")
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
        return cls(build("drive", "v3", credentials=identity, cache_discovery=False), root_id)

    def metadata(self, file_id: str) -> dict:
        return self.files.get(
            fileId=file_id, fields=FILE_FIELDS, supportsAllDrives=True,
        ).execute()

    def resolve_root(self) -> dict:
        folder = self.metadata(self.root_id)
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

    def ensure_subfolders(self) -> dict[str, str]:
        root = self.resolve_root()
        children = {name: [] for name in FOLDER_NAMES}
        for folder in self._children(root, f"mimeType = {_literal(FOLDER_MIME_TYPE)}"):
            if folder["name"] in children:
                children[folder["name"]].append(folder["id"])
        if any(len(ids) > 1 for ids in children.values()):
            raise ValueError("Duplicate workflow folders require manual reconciliation")
        result = {}
        for name, ids in children.items():
            if ids:
                result[name] = ids[0]
            else:
                folder = self.files.create(
                    body={"name": name, "mimeType": FOLDER_MIME_TYPE, "parents": [root["id"]]},
                    fields="id", supportsAllDrives=True,
                ).execute()
                result[name] = folder["id"]
        return result

    def discover_invoices(self, incoming_id: str) -> list[dict]:
        folder = self.metadata(incoming_id)
        if (folder.get("mimeType") != FOLDER_MIME_TYPE or folder.get("trashed")
                or self.root_id not in folder.get("parents", [])
                or folder.get("name") != FOLDER_NAMES[0]):
            raise ValueError("Invoice discovery requires the active incoming folder under the configured root")
        types = " or ".join(f"mimeType = {_literal(kind)}" for kind in sorted(DOCUMENT_TYPES))
        return list(self._children(folder, types))

    def download(self, file_id: str) -> bytes:
        return self.files.get_media(fileId=file_id, supportsAllDrives=True).execute()

    def move(self, file_id: str, source_id: str, destination_id: str) -> dict:
        """Move after the caller has durably recorded the intended transition."""
        metadata = self.metadata(file_id)
        if metadata.get("trashed"):
            raise ValueError("Cannot move a trashed document")
        parents = metadata.get("parents", [])
        if parents == [destination_id]:
            return metadata
        if parents != [source_id]:
            raise ValueError("Document is no longer in the expected source folder")
        return self.files.update(
            fileId=file_id, addParents=destination_id, removeParents=source_id,
            fields=FILE_FIELDS, supportsAllDrives=True,
        ).execute()
