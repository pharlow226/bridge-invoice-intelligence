"""Single-use, operator-only Stage 9C direct V3 compatibility run."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

import httpx
from pydantic import ValidationError

from app.bridge_client import BridgeClient
from app.execution_events import stamp
from app.invoice_contract import CATEGORIES, PROMPT_V3, validate_extraction
from app.job_repository import InvoiceJobRepository
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.usage_ledger import AdmissionDenied, UsageLedger

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT / "evaluation/practice/documents/invoice-016.pdf"
FIXTURE_ID = "invoice-016"
FIXTURE_SHA256 = "a3b57f926fb7373713587ac2d91d04fcf8f5daeed5ee6a248a85837f4aff9183"
MODEL = "gemini-3.5-flash-lite"
DIRECT_STAGE = "stage9c.2b.direct"
MAX_SPEND_NGN = 10
MAX_SPEND_MINOR = MAX_SPEND_NGN * 100
MAX_REQUESTS = 1
MAX_TOKENS = 1500
GUEST_EXPIRY_SECONDS = 3600
GUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


class CompatibilityRunError(RuntimeError):
    """Sanitized operator-facing runner failure with no provider payload or credential text."""


def _parse_expiry(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def verify_guest_key_configuration(payload, *, now, run_id):
    """Fail closed unless Bridge echoes every restriction required for this one request."""
    if not isinstance(payload, dict) or payload.get("object") != "guest_key":
        raise CompatibilityRunError("Bridge did not return a verifiable guest key")
    amount = payload.get("max_spend")
    try:
        amount_matches = Decimal(str(amount)) == Decimal(MAX_SPEND_NGN)
    except (InvalidOperation, TypeError, ValueError):
        amount_matches = False
    expiry = _parse_expiry(payload.get("expires_at"))
    earliest = datetime.fromtimestamp(now, timezone.utc)
    latest = earliest.timestamp() + GUEST_EXPIRY_SECONDS + 60
    if (not payload.get("id") or not isinstance(payload.get("key"), str) or not payload["key"].strip()
            or not amount_matches or payload.get("currency") != "NGN"
            or payload.get("uses") != ["chat"] or payload.get("models") != [MODEL]
            or type(payload.get("max_requests")) is not int or payload["max_requests"] != MAX_REQUESTS
            or expiry is None or expiry.timestamp() <= now or expiry.timestamp() > latest
            or payload.get("label") not in (None, f"stage9c-direct-{run_id}")):
        raise CompatibilityRunError("Bridge guest key restrictions could not be verified")
    if not GUEST_ID.fullmatch(str(payload["id"])):
        raise CompatibilityRunError("Bridge guest key identity is not safe to audit")
    return payload["id"], payload["key"]


class DirectCompatibilityRunner:
    """Run one V3 direct call through the existing job engine and usage ledger.

    This class is invoked only by the private worker CLI. It has no portal endpoint,
    has no batch dispatch method, and creates a provider guest key with a one-request
    ₦10 cap before the inference call. The key restrictions are verified from the
    provider response before any document is sent.
    """

    def __init__(self, *, root, usage: UsageLedger, master_bridge: BridgeClient | None,
                 admin_email, clock, http_client_factory=httpx.Client, fixture_path=FIXTURE_PATH):
        self.root = Path(root)
        self.usage = usage
        self.master_bridge = master_bridge
        self.admin_email = admin_email.strip().casefold()
        self.clock = clock
        self.http_client_factory = http_client_factory
        self.fixture_path = Path(fixture_path)

    @staticmethod
    def _prompt():
        return PROMPT_V3 + json.dumps(CATEGORIES)

    def _fixture(self):
        try:
            document = self.fixture_path.read_bytes()
        except OSError:
            raise CompatibilityRunError("Approved synthetic compatibility fixture is unavailable") from None
        digest = hashlib.sha256(document).hexdigest()
        if digest != FIXTURE_SHA256 or not document.startswith(b"%PDF-") or not document.rstrip().endswith(b"%%EOF"):
            raise CompatibilityRunError("Input does not match the approved synthetic fixture")
        return document, digest

    def _run_path(self, run_id):
        return self.root / "compatibility-runs" / run_id

    def _create_guest_key(self, client, run_id):
        if self.master_bridge is None or self.master_bridge.model != MODEL:
            raise CompatibilityRunError("Configured Bridge model is not approved for this run")
        endpoint = self.master_bridge.url.removesuffix("/chat/completions") + "/guest-keys"
        response = client.post(endpoint, headers={"Authorization": f"Bearer {self.master_bridge.api_key}"},
            json={"expires_in": GUEST_EXPIRY_SECONDS, "max_spend": MAX_SPEND_NGN, "uses": ["chat"],
                  "models": [MODEL], "max_requests": MAX_REQUESTS, "label": f"stage9c-direct-{run_id}"},
            timeout=httpx.Timeout(connect=10, read=20, write=10, pool=5), follow_redirects=False)
        if not response.is_success:
            raise CompatibilityRunError("Bridge refused the restricted guest key request")
        try:
            payload = response.json()
        except ValueError:
            raise CompatibilityRunError("Bridge guest key response was not valid JSON") from None
        key_id = payload.get("id") if isinstance(payload, dict) else None
        try:
            if isinstance(key_id, str) and GUEST_ID.fullmatch(key_id):
                self.usage.bind_compatibility_guest_key(run_id, key_id)
            verified_id, guest_secret = verify_guest_key_configuration(
                payload, now=int(self.clock()), run_id=run_id,
            )
        except (CompatibilityRunError, ValueError, sqlite3.Error) as error:
            if isinstance(key_id, str) and GUEST_ID.fullmatch(key_id):
                if self._revoke(client, endpoint, self.master_bridge.api_key, key_id):
                    self.usage.note_compatibility_guest_key_revoked(run_id)
            if isinstance(error, CompatibilityRunError):
                raise
            raise CompatibilityRunError("Bridge guest key restrictions could not be verified") from None
        return endpoint, verified_id, guest_secret

    @staticmethod
    def _revoke(client, endpoint, master_key, key_id):
        if not key_id:
            return False
        try:
            response = client.post(f"{endpoint}/{key_id}/revoke",
                headers={"Authorization": f"Bearer {master_key}"},
                timeout=httpx.Timeout(connect=5, read=10, write=5, pool=5), follow_redirects=False)
            return response.is_success
        except httpx.RequestError:
            return False

    def run(self):
        if self.master_bridge is None:
            raise CompatibilityRunError("A worker-scoped Bridge credential is required")
        document, digest = self._fixture()
        run_id = uuid4().hex
        workspace = f"stage9c-compat-{run_id}"
        attempt = f"compat:{run_id}:direct"
        run_path = self._run_path(run_id)
        try:
            self.usage.begin_compatibility_run(
                run_id=run_id, stage=DIRECT_STAGE, workspace=workspace, account=self.admin_email,
                fixture_id=FIXTURE_ID, fixture_sha256=digest, prompt_version="v3", model=MODEL,
                reservation_minor=MAX_SPEND_MINOR,
            )
        except (AdmissionDenied, ValueError, sqlite3.Error) as error:
            raise CompatibilityRunError(str(error) if isinstance(error, AdmissionDenied)
                                        else "Compatibility stage is already active or completed") from None

        jobs = None
        job_id = None
        guest_key_id = None
        guest_endpoint = None
        run_bound = False
        client = None
        key_revoked = None
        result = None
        try:
            run_path.mkdir(parents=True, exist_ok=False)
            jobs = InvoiceJobRepository(run_path / "jobs.sqlite")
            job_id, created = jobs.register_document(
                "portal", f"stage9c-direct:{run_id}", digest, document,
                filename="synthetic-invoice-016.pdf", mode="direct",
            )
            if not created:
                raise CompatibilityRunError("Compatibility fixture was already registered in this run")
            self.usage.bind_compatibility_job(run_id, job_id=job_id, attempt=attempt)
            run_bound = True
            denial = self.usage.check_admission(
                workspace=workspace, role="admin", mode="direct", job=job_id, gate_id=run_id,
                reservation_kobo=MAX_SPEND_MINOR,
            )
            if denial:
                raise CompatibilityRunError(str(denial))
            client = self.http_client_factory(transport=httpx.HTTPTransport(retries=0), trust_env=False)
            try:
                guest_endpoint, guest_key_id, guest_secret = self._create_guest_key(client, run_id)
                guest_bridge = BridgeClient(
                    client=client, api_key=guest_secret, base_url=self.master_bridge.url.removesuffix("/chat/completions"),
                    model=MODEL, prompt=self._prompt(),
                )
                owner = f"compat-{run_id}"
                fence = jobs.claim(job_id, owner, int(self.clock()), 300)
                if fence is None:
                    raise CompatibilityRunError("Compatibility invoice could not be claimed")
                admission = ReviewerAdmission(
                    ledger=self.usage, attempt=attempt, workspace=workspace, account=self.admin_email,
                    source="portal", role="admin", gate_id=run_id, compatibility_run_id=run_id,
                    reservation_kobo=MAX_SPEND_MINOR,
                )
                outcome = ProcessingEngine(jobs, lambda: int(self.clock())).submit(
                    job_id, owner, fence, document, guest_bridge, admission=admission,
                )
                if outcome.get("quarantined"):
                    self.usage.mark_compatibility_uncertain(run_id)
                    raise CompatibilityRunError("Provider submission is uncertain; the global inference gate remains held")
                persisted = jobs.processing_outcome(job_id)
                receipt = persisted.get("receipt", {})
                decision = persisted.get("decision", {})
                version = None
                try:
                    _, version = validate_extraction(receipt.get("extraction"))
                except ValidationError:
                    pass
                attempt_row = self.usage.compatibility_attempt_state(run_id) or {}
                if attempt_row.get("state") not in {"reported", "reconciled"}:
                    self.usage.mark_compatibility_uncertain(run_id)
                    raise CompatibilityRunError("Provider charge is not settled; the global inference gate remains held")
                jobs.mark_routed(job_id)
                result = {
                    "compatible": version == 3 and "INVALID_AI_RESPONSE" not in decision.get("reason_codes", []),
                    "contract_version": version,
                    "route": decision.get("folder"),
                    "reason_codes": decision.get("reason_codes", []),
                    "financial_checks": decision.get("arithmetic", {}),
                    "request_id": receipt.get("request_id"),
                    "cost_ngn": receipt.get("cost_ngn"),
                    "actual_cost_minor": attempt_row.get("reported"),
                    "tokens": {key: attempt_row.get(column) for key, column in (
                        ("input", "input_tokens"), ("output", "output_tokens"), ("total", "total_tokens"),
                    )},
                    "guest_key_cap_respected": (attempt_row.get("reported") is not None
                        and attempt_row["reported"] <= MAX_SPEND_MINOR),
                }
                self.usage.finish_compatibility_run(run_id, state="completed", result=result,
                                                     request_id=receipt.get("request_id"))
            finally:
                key_revoked = self._revoke(
                    client, guest_endpoint, self.master_bridge.api_key, guest_key_id,
                ) if guest_endpoint and guest_key_id else False
                if key_revoked:
                    self.usage.note_compatibility_guest_key_revoked(run_id)
                client.close()
            return {"run_id": run_id, "state": "completed", "fixture_sha256": digest,
                    "key_revoked": key_revoked, **(result or {})}
        except Exception as error:
            if run_bound:
                self._recover_after_error(run_id, jobs, job_id, attempt)
            else:
                self.usage.finish_compatibility_run(run_id, state="failed")
            if isinstance(error, CompatibilityRunError):
                raise
            if isinstance(error, AdmissionDenied):
                raise CompatibilityRunError("Existing admission safeguards denied the request") from None
            if isinstance(error, httpx.RequestError):
                raise CompatibilityRunError("Provider transport failed; inspect the durable run before retrying") from None
            if isinstance(error, (sqlite3.Error, OSError, ValueError)):
                raise CompatibilityRunError("Compatibility run stopped safely; inspect its durable state") from None
            raise

    def _recover_after_error(self, run_id, jobs, job_id, attempt):
        attempt_state = self.usage.compatibility_attempt_state(run_id)
        if not attempt_state:
            self.usage.finish_compatibility_run(run_id, state="failed")
            return
        state = attempt_state["state"]
        summary = jobs.trace_summary(job_id) if jobs is not None and job_id is not None else None
        job_state = (summary or {}).get("state")
        if state == "reserved" and job_state in {None, "queued", "claimed"}:
            if job_state == "claimed" and jobs is not None:
                jobs.recover_expired(int(self.clock()) + 301)
            self.usage.change_pending(attempt, uncertain=False)
            self.usage.finish_compatibility_run(run_id, state="failed")
            return
        if state == "reserved" and job_state in {"extracted", "routed"}:
            try:
                saved = jobs.processing_outcome(job_id)
                if "receipt" in saved:
                    self.usage.record_response(attempt, saved["receipt"])
                    refreshed = self.usage.compatibility_attempt_state(run_id) or {}
                    if refreshed.get("state") in {"reported", "reconciled"}:
                        self.usage.finish_compatibility_run(run_id, state="completed",
                            result={"recovered": True}, request_id=saved["receipt"].get("request_id"))
                        return
            except (ValueError, sqlite3.Error):
                pass
        if state in {"uncertain", "unpriced"} or job_state in {"submitting", "uncertain"}:
            if job_state == "submitting" and jobs is not None:
                jobs.recover_expired(int(self.clock()) + 301)
            if state == "reserved":
                self.usage.change_pending(attempt, uncertain=True)
            self.usage.mark_compatibility_uncertain(run_id)
            return
        if state in {"reported", "reconciled", "released"}:
            self.usage.finish_compatibility_run(run_id,
                state="completed" if state in {"reported", "reconciled"} else "failed",
                result={"recovered": True}, request_id=attempt_state.get("request_id"))

    def recover(self, run_id):
        """Recover a run after worker restart without ever resubmitting its provider request."""
        if run_id == "latest":
            row = self.usage.compatibility_run_for_stage(DIRECT_STAGE)
            if row is None:
                raise CompatibilityRunError("Compatibility run was not found")
            run_id = row["run_id"]
        row = self.usage.compatibility_run(run_id)
        if row is None or row["stage"] != DIRECT_STAGE:
            raise CompatibilityRunError("Compatibility run was not found")
        if not row["gate_active"]:
            return {"run_id": run_id, "state": row["state"], "gate_active": False}
        jobs_path = self._run_path(run_id) / "jobs.sqlite"
        jobs = InvoiceJobRepository(jobs_path) if jobs_path.is_file() else None
        self._recover_after_error(run_id, jobs, row["job_id"], row["attempt"])
        refreshed = self.usage.compatibility_run(run_id)
        return {"run_id": run_id, "state": refreshed["state"], "gate_active": bool(refreshed["gate_active"])}
