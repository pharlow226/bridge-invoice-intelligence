"""Read-only Gmail PDF intake into the authorized Drive inbox."""

import argparse
import base64
import binascii
import logging
import os
from pathlib import Path

from app.drive_oauth import authorize
from app.execution_events import source_execution, stamp

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
ROOT = Path(__file__).resolve().parents[1]


class GmailIntake:
    def __init__(self, service, *, query, labels=(), max_bytes=5_000_000, max_pages=5):
        if not query.strip() and not labels:
            raise ValueError("Configure a dedicated Gmail label or query")
        self.messages = service.users().messages()
        self.query = query
        self.labels = list(labels)
        self.max_bytes = max_bytes
        self.max_pages = max_pages

    @classmethod
    def from_environment(cls, settings):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        path = Path(os.environ["GMAIL_OAUTH_TOKEN_FILE"]).resolve()
        drive_path = os.getenv("GOOGLE_DRIVE_OAUTH_TOKEN_FILE")
        if drive_path and path == Path(drive_path).resolve():
            raise ValueError("Use separate Gmail and Drive credentials")
        credential = Credentials.from_authorized_user_file(str(path), scopes=[GMAIL_SCOPE])
        return cls(build("gmail", "v1", credentials=credential, cache_discovery=False),
                   query=os.getenv("GMAIL_QUERY", ""),
                   labels=[x.strip() for x in os.getenv("GMAIL_LABEL_IDS", "").split(",") if x.strip()],
                   max_bytes=settings.max_file_bytes, max_pages=settings.max_pages)

    def attachments(self):
        options = {"userId": "me", "q": f"has:attachment {self.query}".strip(),
                   "labelIds": self.labels, "maxResults": 100}
        while True:
            page = self.messages.list(**options).execute()
            for item in page.get("messages", []):
                yield from self._message(item["id"])
            token = page.get("nextPageToken")
            if not token:
                break
            options["pageToken"] = token

    def _message(self, message_id):
        message = self.messages.get(userId="me", id=message_id, format="full").execute()
        parts = [(message["payload"], "0")]
        while parts:
            part, index = parts.pop()
            parts.extend((child, f"{index}.{i}") for i, child in enumerate(part.get("parts", [])))
            name, body = part.get("filename"), part.get("body", {})
            if not name or not name.lower().endswith(".pdf") or not 0 < body.get("size", 0) <= self.max_bytes:
                continue
            attachment = body.get("attachmentId")
            if attachment:
                body = self.messages.attachments().get(userId="me", messageId=message_id,
                                                       id=attachment).execute()
            data = body.get("data")
            if not isinstance(data, str) or len(data) > 4 * ((self.max_bytes + 2) // 3):
                continue
            try:
                pdf = base64.b64decode(data + "=" * (-len(data) % 4), altchars=b"-_", validate=True)
            except binascii.Error:
                continue
            if len(pdf) <= self.max_bytes:
                yield f"{message_id}:{attachment or index}", pdf

    def ingest(self, engine, drive, journal, *, scheduled_at=None):
        from fastapi import HTTPException

        from app.portal import validate_pdf

        uploaded = 0
        with journal.locked() as state:
            inbox = state["folders"]["01_Incoming_Invoices"]
            drive.verify_workflow_folder(inbox, "01_Incoming_Invoices")
            checkpoints = state.setdefault("gmail_attachments", {})
            queried = stamp()
            for source, pdf in self.attachments():
                pending = checkpoints.get(source)
                if pending and pending["complete"]:
                    continue
                trace, started = source_execution("gmail", source), stamp()
                if scheduled_at is not None:
                    engine.jobs.trace(trace, "scheduler_trigger", source="gmail", started=scheduled_at, once=True)
                engine.jobs.trace(trace, "gmail_query", source="gmail", started=queried, once=True)
                engine.jobs.trace(trace, "gmail_attachment", source="gmail", once=True)
                engine.jobs.trace(trace, "validation_started", source="gmail", status="running", started=started, once=True)
                try:
                    validate_pdf(pdf, self.max_pages)
                except HTTPException as error:
                    if error.status_code != 422:
                        raise
                    engine.jobs.trace(trace, "failure", source="gmail", status="failed",
                                      code="INVALID_PDF", started=started, once=True)
                    continue
                engine.jobs.trace(trace, "file_validated", source="gmail", started=started, once=True)
                if pending is None:
                    pending = checkpoints[source] = {"file_id": drive._reserve_id(), "complete": False}
                    journal.save()
                job, _ = engine.receive("gmail", source, "1", pdf)
                # The same reserved Drive ID is used after a lost response.
                drive.upload_smoke_pdf(inbox, f"Gmail invoice {job}.pdf", pdf, pending["file_id"])
                engine.jobs.trace(trace, "gmail_handoff", job=job, source="gmail", once=True)
                pending["complete"] = True
                journal.save()
                uploaded += 1
        return uploaded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve-gmail-readonly", action="store_true", required=True)
    args = parser.parse_args()
    if args.approve_gmail_readonly:
        logging.disable(logging.CRITICAL)
        try:
            authorize(ROOT / "credentials/gmail-oauth-client.json",
                      ROOT / "credentials/gmail-oauth-token.json", scope=GMAIL_SCOPE)
        except Exception:
            parser.exit(1, "Gmail consent did not complete. Check local files and configuration.\n")
        print("Gmail read-only token saved privately.")


if __name__ == "__main__":
    main()
