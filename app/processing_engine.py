"""Shared intake and direct Bridge execution for one authorized workspace database."""

import hashlib
from dataclasses import asdict, dataclass

from app.bridge_client import BridgeClient, BridgeError
from app.execution_events import stamp
from app.usage_ledger import AdmissionDenied
from app.invoice_policy import decide, invalid_response, invoice_identity
from app.source_evidence import persist_verified_discount


@dataclass(frozen=True)
class ReviewerAdmission:
    ledger: object
    attempt: str
    workspace: str
    account: str
    source: str
    role: str | None = None
    trusted_demo_context: bool = False
    gate_id: str | None = None
    compatibility_run_id: str | None = None
    reservation_kobo: int | None = None
    synthetic_policy_override: str | None = None
    synthetic_demo_authorization: str | None = None

    @property
    def effective_role(self):
        if self.role in {"admin", "reviewer"}:
            return self.role
        return "admin" if self.attempt.startswith("admin:") else "reviewer"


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
        execution = f"job:{job_id}:{fence}"
        if admission:
            started = stamp()
            role = admission.effective_role
            try:
                admission.ledger.reserve(attempt=admission.attempt, workspace=admission.workspace,
                                         account=admission.account, job=job_id, model=bridge.model,
                                         source=admission.source, mode="direct", role=role,
                                         gate_id=admission.gate_id,
                                         compatibility_run_id=admission.compatibility_run_id,
                                         reservation_kobo=admission.reservation_kobo)
            except AdmissionDenied as error:
                trace_code = error.trace_code_for(role)
                self.jobs.trace(
                    execution, "quota", job=job_id, started=started, code=trace_code,
                    status="queued" if error.code in {"CONCURRENCY_LIMIT", "BUDGET_LIMIT"} else "skipped",
                    once=True,
                )
                raise
            self.jobs.trace(execution, "quota", job=job_id, started=started, once=True)
        if not self.jobs.start_submission(job_id, owner, fence, self.clock(), digest=digest):
            if admission:
                admission.ledger.change_pending(admission.attempt, uncertain=False)
            raise ValueError("Job is no longer eligible for Bridge submission")
        bridge_started = stamp()

        def prepared(duration):
            nonlocal bridge_started
            self.jobs.trace(execution, "bridge_prepared", job=job_id, duration=duration, once=True)
            bridge_started = stamp()
            self.jobs.trace(execution, "bridge_start", job=job_id, status="running", started=bridge_started, once=True)

        try:
            if isinstance(bridge, BridgeClient):
                reply = bridge.complete(document, "application/pdf", on_prepared=prepared)
            else:
                self.jobs.trace(execution, "bridge_start", job=job_id, status="running", started=bridge_started,
                                once=True)
                reply = bridge.complete(document, "application/pdf")
        except BridgeError as error:
            if error.kind != "invalid_response":
                code = ("INSUFFICIENT_CREDITS" if error.kind == "insufficient_balance" else
                        "UNCERTAIN_API_SUBMISSION" if error.kind in {"timeout", "transport_error"} else
                        "SERVICE_UNAVAILABLE")
                self.jobs.trace(execution, "failure", job=job_id, status="failed", code=code,
                                duration=error.latency_ms, once=True)
                receipt_meta = error.receipt or {}
                # Only errors raised locally before HTTP dispatch (zero network request sent)
                # prove that no billable inference occurred. Any HTTP 4xx/429/5xx response
                # returned after POST dispatch lacks verified provider proof of zero billing
                # unless explicit settled cost_ngn is returned, so fail closed to 'uncertain'.
                pre_dispatch_rejected = error.kind == "unsupported_or_empty_document"
                outcome = {"quarantined": True, "reason_codes": ["UNCERTAIN_API_SUBMISSION"],
                           "provider_error": error.kind, "latency_ms": error.latency_ms}
                if pre_dispatch_rejected:
                    outcome["rejected_before_billing"] = True
                if error.receipt and (error.receipt["request_id"] or error.receipt["cost_ngn"] is not None
                                      or error.receipt["usage"]):
                    outcome["provider_receipt"] = error.receipt
                if admission:
                    outcome["billing_attempt"] = admission.attempt
                if not self.jobs.quarantine_submission(job_id, owner, fence, outcome=outcome):
                    raise RuntimeError("Submission outcome was fenced") from None
                if admission:
                    if pre_dispatch_rejected:
                        admission.ledger.change_pending(admission.attempt, uncertain=False)
                    elif receipt_meta.get("cost_ngn") is not None:
                        admission.ledger.record_response(admission.attempt, receipt_meta)
                    else:
                        admission.ledger.change_pending(admission.attempt, uncertain=True)
                return outcome
            receipt = {"extraction": {}, "request_id": None, "cost_ngn": None, "usage": {},
                       "latency_ms": error.latency_ms, "model": None, **(error.receipt or {})}
            decision = invalid_response()
        else:
            receipt = asdict(reply)
            self.jobs.trace(execution, "bridge_reply", job=job_id, started=bridge_started,
                            duration=reply.latency_ms, once=True)
            supplement = (
                self.jobs.merged_evidence_supplement(job_id)
                if hasattr(self.jobs, "merged_evidence_supplement") else None
            )
            if admission and hasattr(self.jobs, "save_supplement"):
                supplement = persist_verified_discount(
                    self.jobs, job_id=job_id, workspace=admission.workspace, sha256=digest,
                    document=document, extraction=receipt["extraction"], recorded_at=self.clock(),
                )
            demo_authorized = bool(admission and admission.synthetic_demo_authorization)
            decision = decide(reply.extraction, lambda stage, **event:
                              self.jobs.trace(execution, stage, job=job_id, once=True, **event),
                              supplement=supplement, document_bytes=document,
                              trusted_demo_context=bool(admission and (
                                  admission.trusted_demo_context or demo_authorized)),
                              synthetic_policy_override=(
                                  "allow_demo" if demo_authorized else
                                  admission.synthetic_policy_override if admission else None
                              ),
                              synthetic_demo_authorization=(
                                  admission.synthetic_demo_authorization if demo_authorized else None
                              ),
                              canonical_document_sha256=digest)
        return self.persist_result(job_id, owner, fence, receipt, decision, admission=admission)

    def persist_result(self, job_id, owner, fence, receipt, decision, *, admission=None, batch_id=None):
        extraction = receipt["extraction"]
        identity = (invoice_identity(extraction)
                    if "INVALID_AI_RESPONSE" not in decision["reason_codes"] else None)
        execution = f"job:{job_id}:{fence}"
        invalid = "INVALID_AI_RESPONSE" in decision["reason_codes"]
        self.jobs.trace(execution, "schema", job=job_id, status="failed" if invalid else "completed",
                        code="INVALID_AI_RESPONSE" if invalid else None, once=True)
        if not invalid:
            checks = decision.get("arithmetic", {})
            self.jobs.trace(execution, "finance", job=job_id, metadata={"passed": bool(checks) and all(checks.values())},
                            once=True)
            self.jobs.trace(execution, "exceptions", job=job_id,
                            metadata={"count": len(decision["reason_codes"])}, once=True)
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
            self.jobs.trace(execution, "expenditure", job=job_id, once=True)
        return self.jobs.processing_outcome(job_id)
