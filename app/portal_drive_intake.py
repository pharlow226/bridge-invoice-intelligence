"""Transfer approved administrator portal documents to the shared Drive inbox."""

from app.execution_events import stamp


def handoff_portal(jobs, drive, journal):
    uploaded = 0
    with journal.locked() as state:
        inbox = state["folders"]["01_Incoming_Invoices"]
        drive.verify_workflow_folder(inbox, "01_Incoming_Invoices")
        pending_files = state.setdefault("content_handoffs", {})
        for document in jobs.portal_documents():
            job = document["job_id"]
            if document["state"] != "queued":
                continue
            source = document["document_id"]
            reference = jobs.drive_reference(job)
            if reference:
                jobs.bind_demo_file(job, reference, f"Portal invoice {job}.pdf", mode=document["mode"])
                jobs.trace(source, "drive_link", job=job, source="portal", once=True)
                continue
            pdf = jobs.portal_pdf(source)
            if not pdf:
                continue
            key = str(job)
            if key not in pending_files:
                pending_files[key] = drive._reserve_id()
                journal.save()
            file_id = pending_files[key]
            jobs.trace(source, "drive_intent", job=job, source="portal", once=True)
            started = stamp()
            result = drive.upload_smoke_pdf(inbox, f"Portal invoice {job}.pdf", pdf, file_id)
            if (result.get("id") != file_id
                    or not isinstance(result.get("modifiedTime"), str)):
                raise ValueError("Drive handoff did not return the reserved PDF reference")
            recorded = jobs.discover(file_id, result["modifiedTime"], pdf, transfer=True)
            if recorded != job:
                raise RuntimeError("Drive provenance did not match the portal job")
            jobs.bind_demo_file(job, file_id, f"Portal invoice {job}.pdf", mode=document["mode"])
            jobs.trace(source, "drive_link", job=job, source="portal", started=started, once=True)
            journal.save()
            uploaded += 1
    return uploaded
