"""Shared intake and direct Bridge execution for one authorized workspace database."""

import hashlib
from dataclasses import asdict, dataclass

from app.bridge_client import BridgeError
from app.invoice_policy import decide, invalid_response, invoice_identity


@dataclass(frozen=True)
class ReviewerAdmission:
    ledger: object
    attempt: str
    workspace: str
    account: str
    source: str


class ProcessingEngine:
    def __init__(self, jobs, clock):
        self.jobs = jobs
        self.clock = clock

    def receive(self, source, external_id, revision, document, *, filename=None, mode="direct"):
        # Envelope validation for trusted intake adapters. Web uploads need a bounded parser.
        if not document.startswith(b"%PDF-") or not document.rstrip().endswith(b"%%EOF"):
            raise ValueError("Expected a PDF document")
        return self.jobs.register_document(source, external_id, revision, document, filename=filename, mode=mode)

    def submit(self, job_id, owner, fence, document, bridge, *, admission=None):
        digest = hashlib.sha256(document).hexdigest()
        if admission:
            admission.ledger.reserve(attempt=admission.attempt, workspace=admission.workspace,
                                     account=admission.account, job=job_id, model=bridge.model,
                                     source=admission.source, mode="direct")
        if not self.jobs.start_submission(job_id, owner, fence, self.clock(), digest=digest):
            if admission:
                admission.ledger.change_pending(admission.attempt, uncertain=False)
            raise ValueError("Job is no longer eligible for Bridge submission")
        try:
            reply = bridge.complete(document, "application/pdf")
        except BridgeError as error:
            if error.kind != "invalid_response":
                outcome = {"quarantined": True, "reason_codes": ["UNCERTAIN_API_SUBMISSION"],
                           "provider_error": error.kind, "latency_ms": error.latency_ms}
                if admission:
                    outcome["billing_attempt"] = admission.attempt
                if not self.jobs.quarantine_submission(job_id, owner, fence, outcome=outcome):
                    raise RuntimeError("Submission outcome was fenced") from None
                if admission:
                    admission.ledger.change_pending(admission.attempt, uncertain=True)
                return outcome
            receipt = {"extraction": {}, "request_id": None, "cost_ngn": None, "usage": {},
                       "latency_ms": error.latency_ms, "model": None}
            decision = invalid_response()
        else:
            receipt = asdict(reply)
            decision = decide(reply.extraction)
        return self.persist_result(job_id, owner, fence, receipt, decision, admission=admission)

    def persist_result(self, job_id, owner, fence, receipt, decision, *, admission=None, batch_id=None):
        extraction = receipt["extraction"]
        identity = (invoice_identity(extraction)
                    if "INVALID_AI_RESPONSE" not in decision["reason_codes"] else None)
        outcome = {"receipt": receipt, "decision": decision, "completed_at": self.clock()}
        if admission:
            outcome["billing_attempt"] = admission.attempt
        if batch_id:
            outcome["batch_id"] = batch_id
        if not self.jobs.record_extraction(
            job_id, owner, fence, self.clock(), extraction, request_id=receipt["request_id"],
            cost_ngn=receipt["cost_ngn"], outcome=outcome,
            identity=identity,
        ):
            raise RuntimeError("Extraction persistence was fenced")
        if admission:
            admission.ledger.record_response(admission.attempt, receipt, batch_id=batch_id)
        return self.jobs.processing_outcome(job_id)
