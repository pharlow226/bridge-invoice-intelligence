"""Read-only Gmail PDF intake into the authorized Drive inbox."""

import argparse
import base64
import binascii
import hashlib
import logging
import os
import re
import tempfile
import time
from collections import Counter
from email.utils import parseaddr
from pathlib import Path

from googleapiclient.errors import HttpError

from app.drive_oauth import authorize
from app.execution_events import TRIGGER, source_execution, stamp
from app.pdf_relevance import screen_pdf
from app.runtime_settings import flag, integer
from app.scan_history import attachment_decision, scan_counts, scan_increment

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
DEFAULT_QUERY = "in:inbox has:attachment filename:pdf -in:spam -in:trash"
ROOT = Path(__file__).resolve().parents[1]


class GmailIntake:
    def __init__(self, service, *, query, labels=(), max_bytes=5_000_000, max_pages=5,
                 senders=(), max_messages=50, max_attachments=50, lookback=7,
                 ignore_inline=True, screen=True, uncertain="review"):
        scopes = {"label", "from", "to", "subject", "rfc822msgid"}
        query_scoped = any(key.casefold() in scopes and value for key, _, value in
                           (term.lstrip("{").partition(":") for term in query.split()))
        if not labels and not senders and not query_scoped and query != DEFAULT_QUERY:
            raise ValueError("Configure the bounded inbox query or a scoped Gmail filter")
        if uncertain not in {"review", "bridge"}:
            raise ValueError("Invalid Gmail uncertainty policy")
        self.messages = service.users().messages()
        self.query, self.labels = query, list(labels)
        self.max_bytes, self.max_pages = max_bytes, max_pages
        self.senders = {address.casefold() for address in senders}
        self.max_messages, self.max_attachments, self.lookback = max_messages, max_attachments, lookback
        self.ignore_inline, self.screen, self.uncertain = ignore_inline, screen, uncertain
        self.stats = {}
        self.skip_reasons = Counter()
        self.screened_digests = set()

    @classmethod
    def from_environment(cls, settings):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        if os.getenv("GMAIL_AUTH_MODE", "oauth").lower() != "oauth":
            raise ValueError("Gmail intake requires read-only OAuth")
        if os.getenv("GMAIL_ALLOWED_FILE_TYPES", "pdf").lower() != "pdf":
            raise ValueError("Gmail intake supports PDF only")
        path = Path(os.environ["GMAIL_OAUTH_TOKEN_FILE"]).resolve()
        drive_path = os.getenv("GOOGLE_DRIVE_OAUTH_TOKEN_FILE")
        if drive_path and path == Path(drive_path).resolve():
            raise ValueError("Use separate Gmail and Drive credentials")
        credential = Credentials.from_authorized_user_file(str(path), scopes=[GMAIL_SCOPE])
        return cls(build("gmail", "v1", credentials=credential, cache_discovery=False),
                   query=os.getenv("GMAIL_SEARCH_QUERY") or os.getenv("GMAIL_QUERY") or DEFAULT_QUERY,
                   labels=[x.strip() for x in os.getenv("GMAIL_LABEL_IDS", "").split(",") if x.strip()],
                   senders=[x.strip() for x in os.getenv("GMAIL_ALLOWED_SENDERS", "").split(",") if x.strip()],
                   max_messages=integer(os.environ, "GMAIL_MAX_MESSAGES_PER_SCAN", 50, 1, 100),
                   max_attachments=integer(os.environ, "GMAIL_MAX_ATTACHMENTS_PER_SCAN", 50, 1, 100),
                   lookback=integer(os.environ, "GMAIL_LOOKBACK_DAYS", 7, 1, 90),
                   ignore_inline=flag(os.environ, "GMAIL_IGNORE_INLINE_ATTACHMENTS", True),
                   screen=flag(os.environ, "GMAIL_RELEVANCE_SCREENING_ENABLED", True),
                   uncertain=os.getenv("GMAIL_UNCERTAIN_POLICY") or "review",
                   max_bytes=settings.max_file_bytes, max_pages=settings.max_pages)

    def _message(self, message_id):
        message = self.messages.get(userId="me", id=message_id, format="full").execute()
        payload = message["payload"]
        headers = {h["name"].casefold(): h["value"] for h in payload.get("headers", [])}
        return payload, not self.senders or parseaddr(headers.get("from", ""))[1].casefold() in self.senders

    @staticmethod
    def _parts(payload):
        stack = [(payload, "0")]
        while stack:
            part, index = stack.pop()
            children = list(enumerate(part.get("parts", [])))
            stack.extend((child, f"{index}.{i}") for i, child in reversed(children))
            body = part.get("body", {})
            if part.get("filename") or body.get("attachmentId"):
                # Gmail retrieval tokens can change between reads. Use the MIME identity for checkpoints.
                yield part, body, part.get("partId") or index

    def _download(self, message_id, body):
        if body.get("attachmentId"):
            body = self.messages.attachments().get(userId="me", messageId=message_id,
                                                   id=body["attachmentId"]).execute()
        data = body.get("data")
        if not isinstance(data, str) or len(data) > 4 * ((self.max_bytes + 2) // 3):
            return None
        try:
            return base64.b64decode(data + "=" * (-len(data) % 4), altchars=b"-_", validate=True)
        except binascii.Error:
            return None

    def ingest(self, engine, drive, journal, *, scheduled_at=None, cursor_key="gmail_cursor"):
        repo = engine.jobs
        self.skip_reasons.clear()
        self.screened_digests.clear()
        self.stats = dict(messages=0, inspected=0, eligible=0, uploaded=0, skipped=0, duplicates=0, review=0, previous=0)
        scan_counts("gmail", discovered=0, messages=0, inspected=0, eligible=0, registered=0, duplicates=0,
                    skipped=0, transferred=0, review=0, previous=0)
        with journal.locked() as state:
            inbox = state["folders"]["01_Incoming_Invoices"] if drive is not None else None
            if drive is not None:
                drive.verify_workflow_folder(inbox, "01_Incoming_Invoices")
            checkpoints = state.setdefault("gmail_attachments", {})
            cursor = state.setdefault(cursor_key, {})
            policy = [self.query, self.labels, sorted(self.senders), self.lookback]
            if cursor.get("policy") != policy:
                cursor.clear()
                cursor["policy"] = policy
            if "after" not in cursor:
                now = int(time.time())
                cursor["after"] = min(now - self.lookback * 86400, cursor.get("last_scan_start", now) - 1)
                cursor["before"] = now
                journal.save()
            query = f"has:attachment after:{cursor['after']} before:{cursor['before']} -in:spam -in:trash {self.query}"
            while self.stats["messages"] < self.max_messages:
                options = {"userId": "me", "q": query, "labelIds": self.labels, "maxResults": 10}
                if cursor.get("token"):
                    options["pageToken"] = cursor["token"]
                queried = stamp()
                try:
                    page = self.messages.list(**options).execute()
                except Exception as error:
                    if cursor.get("token") and getattr(getattr(error, "resp", None), "status", None) == 400:
                        cursor.pop("token", None)
                        cursor.pop("offset", None)
                        journal.save()
                    raise
                items = page.get("messages", [])
                for index, item in enumerate(items[cursor.get("offset", 0):], cursor.get("offset", 0)):
                    if self.stats["messages"] >= self.max_messages:
                        return self.stats["uploaded"]
                    message_id = item["id"]
                    self.stats["messages"] += 1
                    scan_increment("gmail", "messages")
                    message_trace = source_execution("gmail", message_id)
                    repo.trace(message_trace, "gmail_authenticated", source="gmail", once=True)
                    repo.trace(message_trace, "gmail_query", source="gmail", started=queried, once=True)
                    if scheduled_at is not None:
                        repo.trace(message_trace, "scheduler_trigger", source="gmail", started=scheduled_at, once=True)
                    payload, eligible = self._message(message_id)
                    repo.trace(message_trace, "gmail_message", source="gmail", once=True)
                    if not eligible:
                        self.skip_reasons["SENDER_FILTER"] += 1
                        repo.trace(message_trace, "gmail_skip", source="gmail", status="skipped",
                                   code="SENDER_FILTER", once=True)
                    else:
                        failure = None
                        parts = sorted(self._parts(payload), key=lambda item:
                                       checkpoints.get(f"{message_id}:{item[2]}", {}).get("retry", False))
                        scan_increment("gmail", "discovered", len(parts))
                        for part, body, part_id in parts:
                            source = f"{message_id}:{part_id}"
                            existing = checkpoints.get(source)
                            if existing and existing["complete"]:
                                self.stats["previous"] += 1
                                scan_increment("gmail", "previous")
                                attachment_decision("GMAIL_ALREADY_SEEN", "previously_seen")
                                trigger = (TRIGGER.get() or {}).get("trigger_id")
                                if trigger:
                                    repo.trace(source_execution("gmail", f"{source}:{trigger}"), "gmail_skip",
                                               source="gmail", status="skipped",
                                               code="GMAIL_ALREADY_SEEN", once=True)
                                continue
                            if self.stats["inspected"] >= self.max_attachments:
                                return self.stats["uploaded"]
                            self.stats["inspected"] += 1
                            scan_increment("gmail", "inspected")
                            try:
                                self._inspect(engine, drive, journal, inbox, checkpoints, source, message_id,
                                              part, body, existing, queried=queried)
                            except (OSError, HttpError) as error:
                                failure = error
                                checkpoint = checkpoints.setdefault(source, {"complete": False})
                                checkpoint["retry"] = True
                                journal.save()
                                repo.trace(source_execution("gmail", source), "failure", source="gmail",
                                           status="failed", code="TRY_LATER")
                        if failure is not None:
                            raise failure
                    cursor["offset"] = index + 1
                    journal.save()
                if not page.get("nextPageToken"):
                    cursor.pop("token", None)
                    cursor.pop("offset", None)
                    cursor.pop("after", None)
                    cursor["last_scan_start"] = cursor.pop("before")
                    journal.save()
                    break
                cursor.update(token=page["nextPageToken"], offset=0)
                journal.save()
        return self.stats["uploaded"]

    def _inspect(self, engine, drive, journal, inbox, checkpoints, source, message_id, part, body, existing, *, queried):
        from fastapi import HTTPException

        from app.portal import validate_pdf

        repo = engine.jobs
        trace = source_execution("gmail", source)
        repo.trace(trace, "gmail_authenticated", source="gmail", once=True)
        repo.trace(trace, "gmail_query", source="gmail", started=queried, once=True)
        repo.trace(trace, "gmail_message", source="gmail", once=True)
        repo.trace(trace, "gmail_inspected", source="gmail", once=True)
        headers = {h["name"].casefold(): h["value"] for h in part.get("headers", [])}
        disposition = headers.get("content-disposition", "").partition(";")[0].strip().casefold()
        inline = disposition == "inline" or (not disposition and "content-id" in headers
                                              and part.get("mimeType", "").startswith("image/"))
        pdf_hint = part.get("filename", "").lower().endswith(".pdf") or part.get("mimeType") == "application/pdf"
        code = ("INLINE_ATTACHMENT" if inline and self.ignore_inline else
                "UNSUPPORTED_ATTACHMENT" if not pdf_hint else
                "SIZE_LIMIT" if not 0 < body.get("size", 0) <= self.max_bytes else None)

        def skip(reason, *, review=False):
            self.skip_reasons[reason] += 1
            repo.trace(trace, "gmail_skip", source="gmail", status="skipped", code=reason, once=True)
            checkpoints[source] = {"complete": True, "outcome": reason}
            outcome = "review" if review else "skipped"
            self.stats[outcome] += 1
            scan_increment("gmail", outcome)
            attachment_decision(reason, outcome)
            journal.save()

        if code:
            return skip(code)
        started = stamp()
        pdf = self._download(message_id, body)
        if not pdf or len(pdf) > self.max_bytes:
            return skip("INVALID_PDF")
        repo.trace(trace, "gmail_attachment", source="gmail", started=started, once=True)
        started = stamp()
        repo.trace(trace, "validation_started", source="gmail", status="running", started=started, once=True)
        try:
            validate_pdf(pdf, self.max_pages)
        except HTTPException as error:
            if error.status_code != 422:
                raise
            if isinstance(error.detail, dict) and error.detail.get("code") == "ENCRYPTED_PDF_REVIEW":
                return skip("ENCRYPTED_PDF_REVIEW", review=True)
            return skip("INVALID_PDF")
        repo.trace(trace, "file_validated", source="gmail", started=started, once=True)
        started = stamp()
        digest = hashlib.sha256(pdf).hexdigest()
        if drive is None:
            self.screened_digests.add(digest)
        repo.trace(trace, "fingerprint", source="gmail", started=started, once=True)
        started = stamp()
        known = repo.job_for_digest(digest)
        repo.trace(trace, "duplicate_check", source="gmail", started=started, once=True)
        if known is not None and (not existing or "file_id" not in existing):
            job, _ = engine.receive("gmail", source, "1", pdf)
            reference = repo.drive_reference(job)
            if reference or repo.trace_summary(job)["state"] != "queued":
                checkpoints[source] = {"complete": True, "outcome": "DUPLICATE_CONTENT",
                                       "attachment_id": body.get("attachmentId")}
                if reference:
                    repo.trace(trace, "drive_link", job=job, source="gmail", once=True)
                self.stats["duplicates"] += 1
                scan_increment("gmail", "duplicates")
                attachment_decision("DUPLICATE_CONTENT", "duplicate")
                journal.save()
                return
        started = stamp()
        relevance = screen_pdf(pdf) if self.screen else "likely"
        if self.screen:
            repo.trace(trace, "relevance", source="gmail", started=started,
                       metadata={"relevance": relevance}, once=True)
        if relevance == "irrelevant":
            return skip("IRRELEVANT_PDF")
        if relevance == "multiple":
            return skip("MULTIPLE_INVOICES_REVIEW", review=True)
        if relevance == "uncertain" and self.uncertain == "review":
            return skip("RELEVANCE_REVIEW", review=True)
        self.stats["eligible"] += 1
        scan_increment("gmail", "eligible")
        if drive is None:
            return
        job, created = engine.receive("gmail", source, "1", pdf)
        if created:
            scan_increment("gmail", "registered")
        transfers = journal.values.setdefault("content_handoffs", {})
        key = str(job)
        if existing is None or "file_id" not in existing:
            if key not in transfers:
                transfers[key] = drive._reserve_id()
            existing = checkpoints[source] = {"file_id": transfers[key], "complete": False,
                                              "attachment_id": body.get("attachmentId")}
        else:
            transfers.setdefault(key, existing["file_id"])
            if transfers[key] != existing["file_id"]:
                raise RuntimeError("Conflicting Drive transfer intent requires review")
        journal.save()
        repo.trace(trace, "drive_intent", job=job, source="gmail", once=True)
        started = stamp()
        result = drive.upload_smoke_pdf(inbox, f"Gmail invoice {job}.pdf", pdf, existing["file_id"])
        if (result.get("id") != existing["file_id"]
                or not isinstance(result.get("modifiedTime"), str)):
            raise ValueError("Gmail handoff did not return the reserved Drive reference")
        repo.discover(existing["file_id"], result["modifiedTime"], pdf, transfer=True)
        repo.trace(trace, "drive_link", job=job, source="gmail", once=True)
        repo.trace(trace, "gmail_handoff", job=job, source="gmail", started=started, once=True)
        existing["complete"] = True
        journal.save()
        self.stats["uploaded"] += 1
        scan_increment("gmail", "transferred")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--approve-gmail-readonly", action="store_true")
    mode.add_argument("--inspect-message-id", help="Screen one synthetic email by its Message-ID without transferring it.")
    parser.add_argument("--expected-pdf", type=Path, help="Compare the screened attachment with this local synthetic fixture.")
    args = parser.parse_args()
    if args.expected_pdf and not args.inspect_message_id:
        parser.error("--expected-pdf requires --inspect-message-id.")
    if args.inspect_message_id:
        from app.drive_state import DriveState
        from app.job_repository import InvoiceJobRepository
        from app.processing_engine import ProcessingEngine
        from app.runtime_settings import RuntimeSettings

        message_id = args.inspect_message_id.removeprefix("<").removesuffix(">")
        if not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+", message_id):
            parser.error("Use the single Message-ID from the synthetic email's Show original page.")
        logging.disable(logging.CRITICAL)
        try:
            expected_digest = hashlib.sha256(args.expected_pdf.read_bytes()).hexdigest() if args.expected_pdf else None
            os.environ.update(
                GMAIL_SEARCH_QUERY=f"in:inbox rfc822msgid:{message_id}", GMAIL_LABEL_IDS="",
                GMAIL_ALLOWED_SENDERS="", GMAIL_MAX_MESSAGES_PER_SCAN="1", GMAIL_LOOKBACK_DAYS="1",
                GMAIL_MAX_ATTACHMENTS_PER_SCAN="10", GMAIL_RELEVANCE_SCREENING_ENABLED="true",
                GMAIL_IGNORE_INLINE_ATTACHMENTS="true", GMAIL_UNCERTAIN_POLICY="review",
                GMAIL_OAUTH_TOKEN_FILE=str(ROOT / "credentials/gmail-oauth-token.json"),
            )
            intake = GmailIntake.from_environment(RuntimeSettings())
            with tempfile.TemporaryDirectory() as directory:
                state = Path(directory)
                repo = InvoiceJobRepository(state / "screening.sqlite")
                intake.ingest(ProcessingEngine(repo, lambda: int(time.time())), None,
                              DriveState(state / "screening.json", "gmail-screening"))
        except Exception:
            parser.exit(1, "Gmail screening failed. Check the credential and synthetic email.\n")
        print(", ".join(f"{key}={value}" for key, value in intake.stats.items()))
        print("skip_reasons=" + (", ".join(f"{code}:{count}" for code, count in sorted(intake.skip_reasons.items()))
                                 or "none"))
        if expected_digest:
            matches = intake.screened_digests == {expected_digest}
            print("fixture_sha256=" + ("match" if matches else "mismatch_or_unavailable"))
            if not matches:
                parser.exit(2)
        if not intake.stats["messages"]:
            parser.exit(2, "No matching inbox message was found.\n")
        return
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
