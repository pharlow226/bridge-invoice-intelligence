import base64
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

import pypdfium2 as pdfium
import pytest

from app.drive_state import DriveState
from app.execution_events import triggered
from app.gmail_intake import DEFAULT_QUERY, GmailIntake
from app.job_repository import InvoiceJobRepository
from app.pdf_relevance import screen_pdf
from app.portal_drive_intake import handoff_portal
from app.processing_engine import ProcessingEngine
from app.operator_requests import OperatorRequests
from app.scan_history import ScanHistory, stamp

PDF = (Path(__file__).resolve().parents[1] / "evaluation/demo/clear-invoice.pdf").read_bytes()


def encode(content):
    return base64.urlsafe_b64encode(content).decode().rstrip("=")


def fixture(tmp_path):
    api = Mock()
    gmail = api.users().messages()
    gmail.list.return_value.execute.return_value = {"messages": [{"id": "msg"}]}
    drive = Mock()
    drive._reserve_id.return_value = "reserved"
    drive.upload_smoke_pdf.return_value = {"id": "reserved", "parents": ["inbox"], "modifiedTime": "v1"}
    journal = DriveState(tmp_path / "drive.json", "root")
    with journal.locked() as state:
        state["folders"] = {"01_Incoming_Invoices": "inbox"}
        journal.save()
    repo = InvoiceJobRepository(tmp_path / "jobs.sqlite")
    return api, gmail, drive, journal, repo


def test_gmail_inline_sender_filter_and_repeated_scan(tmp_path):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    gmail.get.return_value.execute.return_value = {"payload": {
        "headers": [{"name": "From", "value": "Authorized Supplier <supplier@example.test>"}],
        "parts": [
            {"filename": "invoice.pdf", "body": {"size": len(PDF), "attachmentId": "invoice-part"}},
            {"filename": "logo.png", "headers": [{"name": "Content-Disposition", "value": "inline"}],
             "body": {"size": 5, "attachmentId": "inline-part"}},
        ],
    }}
    gmail.attachments().get.return_value.execute.return_value = {"data": encode(PDF)}
    engine = ProcessingEngine(repo, lambda: 10)
    intake = GmailIntake(api, query="label:Bridge-Invoices", senders=["supplier@example.test"])
    history = ScanHistory(OperatorRequests(tmp_path / "operator.sqlite"))
    with triggered("manual", "op:demo"), history.observe("op:demo", "admin", "gmail", "manual"):
        assert intake.ingest(engine, drive, journal) == 1
    saved = history.scans("admin", "gmail", stamp(), 25, 0)["records"][0]
    assert saved["counts"]["discovered"] == 2
    assert saved["counts"]["registered"] == saved["counts"]["eligible"] == saved["counts"]["transferred"] == 1
    observations = history.attachments("admin", stamp(), 25, 0)["records"]
    assert [(row["reason"], row["eligibility"]) for row in observations] == [("INLINE_ATTACHMENT", "skipped")]
    assert "logo.png" not in json.dumps(observations)
    assert "inline-part" not in json.dumps(observations)
    assert intake.stats["skipped"] == 1
    assert intake.stats["eligible"] == 1
    assert gmail.attachments().get.call_count == 1
    assert gmail.attachments().get.call_args.kwargs["id"] == "invoice-part"
    with triggered("scheduled", "scheduled:again"):
        assert intake.ingest(engine, drive, journal) == 0
    assert gmail.attachments().get.call_count == 1
    assert repo.first_source(1) == "gmail"
    assert repo.drive_reference(1) == "reserved"
    assert any(row["code"] == "INLINE_ATTACHMENT" for row in repo.events(execution="op:demo"))
    assert "supplier@example.test" not in json.dumps(repo.events(execution="op:demo"))
    blocked = GmailIntake(api, query="label:Bridge-Invoices", senders=["other@example.test"])
    assert blocked.ingest(engine, drive, journal) == 0
    assert gmail.attachments().get.call_count == 1


def test_gmail_uncertain_scan_and_existing_content(tmp_path):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    with pdfium.PdfDocument.new() as doc:
        doc.new_page(200, 200).close()
        stream = io.BytesIO()
        doc.save(stream)
    scanned = stream.getvalue()
    assert screen_pdf(scanned) == "uncertain"
    engine = ProcessingEngine(repo, lambda: 10)
    existing = repo.discover("drive-existing", "1", PDF)
    gmail.get.return_value.execute.return_value = {"payload": {"parts": [
        {"filename": "copy.pdf", "body": {"size": len(PDF), "data": encode(PDF)}},
        {"filename": "image-only.pdf", "body": {"size": len(scanned), "data": encode(scanned)}},
    ]}}
    intake = GmailIntake(api, query="label:Bridge-Invoices")
    history = ScanHistory(OperatorRequests(tmp_path / "operator.sqlite"))
    with history.observe("op:duplicate", "admin", "gmail", "manual"):
        assert intake.ingest(engine, drive, journal) == 0
    assert {row["reason"] for row in history.attachments("admin", stamp(), 25, 0)["records"]} == {
        "DUPLICATE_CONTENT", "RELEVANCE_REVIEW"
    }
    drive._reserve_id.assert_not_called()
    assert intake.stats["duplicates"] == 1 and intake.stats["review"] == 1
    assert repo.first_source(existing) == "drive"


def test_portal_handoff_reuses_reserved_reference_and_two_channels_share_job(tmp_path):
    _, _, drive, journal, repo = fixture(tmp_path)
    first, _ = repo.register_document("portal", "upload", "1", PDF, filename="invoice.pdf")
    drive.upload_smoke_pdf.side_effect = [TimeoutError, drive.upload_smoke_pdf.return_value]
    try:
        handoff_portal(repo, drive, journal)
    except TimeoutError:
        pass
    assert handoff_portal(repo, drive, journal) == 1
    assert handoff_portal(repo, drive, journal) == 0
    assert drive._reserve_id.call_count == 1
    assert repo.first_source(first) == "portal"
    assert repo.discover("reserved", "v1", PDF) == first
    assert len(repo.demo_snapshot()["jobs"]) == 1

def test_gmail_scan_cap_resumes_attachment_without_redownload(tmp_path):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    gmail.get.return_value.execute.return_value = {"payload": {"parts": [
        {"filename": "invoice.pdf", "body": {"size": len(PDF), "attachmentId": "first"}},
        {"filename": "another.pdf", "body": {"size": len(PDF), "attachmentId": "second"}},
    ]}}
    gmail.attachments().get.return_value.execute.return_value = {"data": encode(PDF)}
    engine = ProcessingEngine(repo, lambda: 10)
    intake = GmailIntake(api, query="label:Bridge-Invoices", max_attachments=1)
    assert intake.ingest(engine, drive, journal) == 1
    assert intake.ingest(engine, drive, journal) == 0
    assert intake.stats["duplicates"] == 1
    assert [call.kwargs["id"] for call in gmail.attachments().get.call_args_list] == ["first", "second"]
    assert drive._reserve_id.call_count == 1


def test_portal_reuses_uncertain_gmail_transfer_for_same_bytes(tmp_path):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    gmail.get.return_value.execute.return_value = {"payload": {"parts": [
        {"filename": "invoice.pdf", "body": {"size": len(PDF), "data": encode(PDF)}},
    ]}}
    drive.upload_smoke_pdf.side_effect = [TimeoutError, drive.upload_smoke_pdf.return_value]
    intake = GmailIntake(api, query="label:Bridge-Invoices")
    engine = ProcessingEngine(repo, lambda: 10)
    try:
        intake.ingest(engine, drive, journal)
    except TimeoutError:
        pass
    first, created = repo.register_document("portal", "manual", "1", PDF, filename="invoice.pdf")
    assert first == 1 and not created
    assert handoff_portal(repo, drive, journal) == 1
    assert drive._reserve_id.call_count == 1
    assert {call.args[-1] for call in drive.upload_smoke_pdf.call_args_list} == {"reserved"}
    assert repo.first_source(first) == "gmail"

@pytest.mark.parametrize("pdf_headers", [
    [],
    [{"name": "Content-Disposition", "value": 'Attachment; filename="clear-.pdf"'},
     {"name": "Content-ID", "value": "<pdf-id>"}],
    [{"name": "Content-ID", "value": "<pdf-id>"}],
])
def test_default_inbox_screen_accepts_unknown_sender_and_generic_subject(tmp_path, monkeypatch, pdf_headers):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    gmail.get.return_value.execute.return_value = {"payload": {
        "headers": [{"name": "From", "value": "unknown@example.test"},
                    {"name": "Subject", "value": "Documents"}],
        "parts": [
            {"filename": "clear-.pdf", "mimeType": "application/pdf", "headers": pdf_headers,
             "body": {"size": len(PDF), "data": encode(PDF)}},
            {"filename": "brochure.pdf", "body": {"size": len(PDF), "data": encode(PDF)}},
            {"filename": "signature.png", "mimeType": "image/png",
             "headers": [{"name": "Content-ID", "value": "<image-id>"}], "body": {"size": 10}},
        ],
    }}
    screening = Mock(side_effect=["likely", "irrelevant"])
    monkeypatch.setattr("app.gmail_intake.screen_pdf", screening)
    intake = GmailIntake(api, query=DEFAULT_QUERY)
    with triggered("manual", "op:screening"):
        assert intake.ingest(ProcessingEngine(repo, lambda: 10), None, journal) == 0
    assert intake.stats["eligible"] == 1 and intake.stats["skipped"] == 2
    assert intake.screened_digests == {hashlib.sha256(PDF).hexdigest()}
    assert intake.skip_reasons == {"INLINE_ATTACHMENT": 1, "IRRELEVANT_PDF": 1}
    events = repo.events(execution="op:screening")
    assert {event["code"] for event in events if event["stage"] == "gmail_skip"} == set(intake.skip_reasons)
    assert not repo.demo_snapshot()["jobs"]
    assert gmail.list.call_args.kwargs["labelIds"] == []
    assert DEFAULT_QUERY in gmail.list.call_args.kwargs["q"]
    drive.upload_smoke_pdf.assert_not_called()

def attachment(content, *, name="same.pdf", part_id=None):
    part = {"filename": name, "body": {"size": len(content), "data": encode(content)}}
    if part_id:
        part["partId"] = part_id
    return part


def distinct_pdf(index):
    return PDF.rstrip()[:-5] + f"% synthetic observation {index}\n%%EOF".encode()


@pytest.mark.parametrize("count", [2, 5])
def test_nested_multi_attachment_email_creates_one_job_per_distinct_pdf(tmp_path, count):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    documents = [distinct_pdf(index) for index in range(count)]
    parts = [attachment(document) for document in documents]
    parts += [attachment(documents[0], name="renamed.pdf"), attachment(b"invalid", name="corrupt.pdf")]
    gmail.get.return_value.execute.return_value = {"payload": {"parts": [
        {"mimeType": "message/rfc822", "parts": [{"mimeType": "multipart/mixed", "parts": parts}]}
    ]}}
    drive._reserve_id.side_effect = [str(index) for index in range(count)]
    drive.upload_smoke_pdf.side_effect = lambda parent, name, pdf, file_id: {"id": file_id, "modifiedTime": "1"}
    engine = ProcessingEngine(repo, lambda: 10)
    def run():
        return GmailIntake(api, query=DEFAULT_QUERY).ingest(engine, drive, journal)

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: run(), range(2))) == [0, count]
    assert len(repo.demo_snapshot()["jobs"]) == count
    assert drive.upload_smoke_pdf.call_count == count
    assert all(repo.first_source(job["id"]) == "gmail" for job in repo.demo_snapshot()["jobs"])


@pytest.mark.parametrize("failure", ["download", "upload"])
def test_failed_attachment_does_not_block_second_and_restart_reuses_intent(tmp_path, failure):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    one, two = distinct_pdf(1), distinct_pdf(2)
    first = {"filename": "same.pdf", "partId": "first", "body": {"size": len(one), "attachmentId": "token-1"}}
    gmail.get.return_value.execute.return_value = {"payload": {"parts": [first, attachment(two, part_id="second")]}}
    retries = iter([TimeoutError(), {"data": encode(one)}] if failure == "download" else [{"data": encode(one)}] * 2)
    gmail.attachments().get.return_value.execute.side_effect = retries
    drive._reserve_id.side_effect = ["first-reservation", "second-reservation"]
    uploads = []
    def upload(parent, name, pdf, file_id):
        uploads.append((pdf, file_id))
        if failure == "upload" and len(uploads) == 1:
            raise TimeoutError
        return {"id": file_id, "modifiedTime": "1"}

    drive.upload_smoke_pdf.side_effect = upload
    with pytest.raises(TimeoutError):
        GmailIntake(api, query=DEFAULT_QUERY).ingest(ProcessingEngine(repo, lambda: 10), drive, journal)
    assert uploads[-1][0] == two
    first["body"]["attachmentId"] = "token-2"
    reopened = DriveState(journal.path, journal.root_id)
    assert GmailIntake(api, query=DEFAULT_QUERY).ingest(ProcessingEngine(repo, lambda: 11), drive, reopened) == 1
    assert len(repo.demo_snapshot()["jobs"]) == 2
    assert sum(pdf == two for pdf, _ in uploads) == 1
    assert len({file_id for pdf, file_id in uploads if pdf == one}) == 1

def test_combined_pdf_routes_to_intake_review(tmp_path):
    api, gmail, drive, journal, repo = fixture(tmp_path)
    with pdfium.PdfDocument.new() as combined:
        for name in ("invoice-015.pdf", "invoice-016.pdf"):
            with pdfium.PdfDocument(Path(__file__).resolve().parents[1] / "evaluation/practice/documents" / name) as doc:
                combined.import_pages(doc)
        stream = io.BytesIO()
        combined.save(stream)
    gmail.get.return_value.execute.return_value = {"payload": {"parts": [attachment(stream.getvalue())]}}
    intake = GmailIntake(api, query=DEFAULT_QUERY)
    assert intake.ingest(ProcessingEngine(repo, lambda: 10), drive, journal) == 0
    assert intake.stats["review"] == 1 and not repo.demo_snapshot()["jobs"]
    assert intake.skip_reasons == {"MULTIPLE_INVOICES_REVIEW": 1}
    drive.upload_smoke_pdf.assert_not_called()
