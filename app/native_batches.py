"""Native Bridge batch intent, provider polling and restart-safe result settlement."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from itertools import islice
from uuid import uuid4

import httpx

from app.bridge_client import BridgeError, completion_metadata, parse_completion
from app.execution_events import stamp
from app.invoice_policy import decide, invalid_response
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.usage_ledger import AdmissionDenied, minor_units

SCHEMA = """
CREATE TABLE IF NOT EXISTS native_batches(
 local_id TEXT PRIMARY KEY,
 remote_id TEXT UNIQUE,
 workspace TEXT NOT NULL,
 account TEXT NOT NULL,
 role TEXT NOT NULL,
 state TEXT NOT NULL,
 jobs_json TEXT NOT NULL
);
"""
TERMINAL = {"completed", "failed", "expired", "cancelled", "canceled"}
REMOTE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def single_item_charge(status, remote_id):
    counts = status.get("request_counts")
    cost = status.get("cost")
    if (status.get("id") != remote_id or status.get("status") != "completed"
            or not isinstance(counts, dict)
            or any(type(counts.get(key)) is not int or counts[key] != value
                   for key, value in (("total", 1), ("completed", 1), ("failed", 0)))
            or not isinstance(cost, dict) or cost.get("currency") != "NGN"):
        return None
    try:
        amount = Decimal(str(cost.get("amount")))
        minor_units(amount)
    except (InvalidOperation, ValueError):
        return None
    return amount


class NativeBatches:
    def __init__(self, path, bridge, usage, clock):
        self.path, self.bridge, self.usage, self.clock = path, bridge, usage, clock
        self.url = bridge.url.removesuffix("/chat/completions") + "/batches"
        self.headers = {"Authorization": "Bearer " + bridge.api_key}
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def submit(self, account, jobs, candidates):
        """Reserve per item and save the entire submission intent before the POST."""
        if not candidates:
            return None
        local = uuid4().hex
        requested = []
        items = {}
        digests = {}
        size = 0
        for job, document in islice(candidates, 2000):
            key = str(job)
            if key in items:
                continue
            digest = hashlib.sha256(document).hexdigest()
            if jobs.job_for_digest(digest) != job:
                continue
            started = stamp()
            body = self.bridge.request_body(document, "application/pdf")
            body.pop("model")
            request = {"custom_id": key, "body": body}
            size += len(json.dumps(request, ensure_ascii=True).encode()) + 2
            if size > 19_000_000:
                break
            now = int(self.clock())
            fence = jobs.claim(job, local, now, 50 * 3600)
            if fence is None:
                continue
            execution = f"job:{job}:{fence}"
            queued_at = next((event["started_ms"] for event in jobs.events(job=job)
                              if event["stage"] == "queue"), None)
            jobs.trace(execution, "batch_eligible", job=job, once=True,
                       metadata={"mode": "batch", "queue_wait_ms":
                                 max(0, stamp() - queued_at) if queued_at is not None else None})
            jobs.trace(execution, "batch_prepare", job=job, started=started, once=True)
            attempt = f"{local}:{job}" if account["role"] == "reviewer" else None
            if account["role"] == "admin":
                attempt = f"admin:{account['workspace']}:{job}:{local}"
            if attempt:
                try:
                    self.usage.reserve(attempt=attempt, workspace=account["workspace"], account=account["email"],
                                       job=job, model=self.bridge.model,
                                       source=jobs.first_source(job) or "portal", mode="batch")
                except AdmissionDenied as error:
                    jobs.trace(execution, "quota", job=job, code=error.code, status="skipped", once=True)
                    jobs.release_claim(job, local, fence)
                    break
                jobs.trace(execution, "quota", job=job, once=True)
            items[key] = {"fence": fence, "attempt": attempt}
            digests[key] = digest
            requested.append(request)
        if not requested:
            return None
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO native_batches VALUES (?,NULL,?,?,?,'intent',?)",
                       (local, account["workspace"], account["email"], account["role"], json.dumps(items)))
        for key, binding in items.items():
            if not jobs.start_submission(int(key), local, binding["fence"], int(self.clock()), digest=digests[key]):
                for job, pending in items.items():
                    if jobs.cancel_unsent_batch_item(int(job), local, pending["fence"]) and pending["attempt"]:
                        self.usage.change_pending(pending["attempt"], uncertain=False)
                self._mark(local, "cancelled")
                return None
        for key, binding in items.items():
            jobs.trace(f"job:{key}:{binding['fence']}", "batch_submit", job=int(key),
                       status="running", once=True)
        try:
            response = self.bridge.client.post(self.url, headers=self.headers, timeout=60, follow_redirects=False,
                                               json={"model": self.bridge.model, "requests": requested})
            response.raise_for_status()
            remote = response.json()["id"]
            if not isinstance(remote, str) or not REMOTE_ID.fullmatch(remote):
                raise ValueError("Unrecognized batch identifier")
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            code = ("INSUFFICIENT_CREDITS" if isinstance(error, httpx.HTTPStatusError)
                    and error.response.status_code == 402 else "UNCERTAIN_API_SUBMISSION")
            self._quarantine(jobs, local, items, code=code)
            self._mark(local, "uncertain")
            return None
        with closing(self.connect()) as db, db:
            db.execute("UPDATE native_batches SET remote_id=?,state='active' WHERE local_id=?", (remote, local))
        for key, binding in items.items():
            jobs.trace(f"job:{key}:{binding['fence']}", "batch_active", job=int(key),
                       status="awaiting", metadata={"batch_id": remote}, once=True)
        return remote

    def _mark(self, local, state):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE native_batches SET state=? WHERE local_id=?", (state, local))

    def _status(self, remote_id):
        if not REMOTE_ID.fullmatch(remote_id):
            raise ValueError("Invalid batch identifier")
        response = self.bridge.client.get(f"{self.url}/{remote_id}", headers=self.headers,
                                          timeout=45, follow_redirects=False)
        response.raise_for_status()
        status = response.json(parse_float=Decimal)
        if not isinstance(status, dict) or status.get("id", remote_id) != remote_id:
            raise ValueError("Batch status identity did not match the persisted intent")
        return status

    def reconcile_historical(self, jobs, *, workspace, job, batch_id, request_id, expected_minor, apply=False):
        with closing(self.connect()) as db:
            batch = db.execute("""SELECT * FROM native_batches
                WHERE remote_id=? AND workspace=? AND role='admin' AND state='done'""",
                (batch_id, workspace)).fetchone()
        if batch is None:
            raise ValueError("Completed administrator batch was not found")
        saved = json.loads(batch["jobs_json"])
        outcome = jobs.processing_outcome(job)
        attempt = saved.get(str(job), {}).get("attempt")
        if (set(saved) != {str(job)} or outcome.get("batch_id") != batch_id
                or (attempt and outcome.get("billing_attempt") != attempt)
                or outcome.get("receipt", {}).get("request_id") != request_id
                or outcome["receipt"].get("cost_ngn") is not None):
            raise ValueError("Saved batch and original receipt do not match the requested item")
        amount = single_item_charge(self._status(batch_id), batch_id)
        if type(expected_minor) is not int or amount is None or minor_units(amount) != expected_minor:
            raise ValueError("Provider status does not match the approved single-item charge")
        return self.usage.settle_batch_charge(workspace=workspace, account=batch["account"], role=batch["role"],
            job=job, batch_id=batch_id, request_id=request_id, amount=amount, attempt=attempt,
            historical=True, apply=apply)

    def poll(self, workspace_jobs, *, route=None):
        with closing(self.connect()) as db:
            batches = db.execute("SELECT * FROM native_batches WHERE state='active'").fetchall()
            interrupted = db.execute("SELECT * FROM native_batches WHERE state='intent'").fetchall()
        for batch in interrupted:
            jobs = workspace_jobs.get(batch["workspace"])
            if jobs is not None:
                self._quarantine(jobs, batch["local_id"], json.loads(batch["jobs_json"]))
                self._mark(batch["local_id"], "uncertain")
        completed = 0
        for batch in batches:
            jobs = workspace_jobs.get(batch["workspace"])
            if jobs is None:
                continue
            url = f"{self.url}/{batch['remote_id']}"
            started = stamp()
            status = self._status(batch["remote_id"])
            terminal = status.get("status") in TERMINAL
            for key, binding in json.loads(batch["jobs_json"]).items():
                jobs.trace(f"job:{key}:{binding['fence']}", "batch_poll", job=int(key), started=started,
                           status="completed" if terminal else "awaiting", duration=stamp() - started)
            if not terminal:
                continue
            results = self.bridge.client.get(url + "/results", headers=self.headers, timeout=60, follow_redirects=False)
            results.raise_for_status()
            saved = json.loads(batch["jobs_json"])
            items = {}
            for line in results.text.splitlines():
                if not line.strip():
                    continue
                item = json.loads(line, parse_float=Decimal)
                if not isinstance(item, dict):
                    raise ValueError("Invalid native batch result")
                key = item["custom_id"]
                if key not in saved or (key in items and item != items[key]):
                    raise ValueError("Native batch result identity did not match the persisted intent")
                items[key] = item
            amount = single_item_charge(status, batch["remote_id"]) if len(saved) == 1 else None
            for key, binding in saved.items():
                self._settle(batch, jobs, int(key), binding, items.get(key), route=route, batch_charge=amount)
            self._mark(batch["local_id"], "done" if len(items) == len(saved) else "partial")
            completed += 1
        return completed

    def _quarantine(self, jobs, local, items, *, code="UNCERTAIN_API_SUBMISSION"):
        for job, binding in items.items():
            outcome = {"quarantined": True, "reason_codes": ["UNCERTAIN_API_SUBMISSION"],
                       "provider_error": "batch_acceptance_unknown"}
            attempt = binding["attempt"]
            if attempt:
                outcome["billing_attempt"] = attempt
            jobs.trace(f"job:{job}:{binding['fence']}", "batch_failed", job=int(job), status="failed",
                       code=code, once=True)
            jobs.quarantine_submission(int(job), local, binding["fence"], outcome=outcome)
            if attempt:
                self.usage.change_pending(attempt, uncertain=True)

    def _settle(self, batch, jobs, job, binding, item, *, route=None, batch_charge=None):
        engine = ProcessingEngine(jobs, lambda: int(self.clock()))
        attempt = binding["attempt"]
        admission = (ReviewerAdmission(self.usage, attempt, batch["workspace"], batch["account"], "portal")
                     if attempt else None)
        response = item.get("response") if item else None
        response = response if isinstance(response, dict) else {}
        try:
            outcome = jobs.processing_outcome(job)
        except ValueError:
            outcome = None
        execution = f"job:{job}:{binding['fence']}"
        if outcome is None and item is None:
            jobs.trace(execution, "batch_partial", job=job, status="failed", once=True)
            quarantine = {"quarantined": True, "reason_codes": ["UNCERTAIN_API_SUBMISSION"],
                          "provider_error": "batch_result_missing", "batch_id": batch["remote_id"]}
            if attempt:
                quarantine["billing_attempt"] = attempt
            if jobs.quarantine_submission(job, batch["local_id"], binding["fence"], outcome=quarantine) and attempt:
                self.usage.change_pending(attempt, uncertain=True)
            return
        if outcome is None:
            jobs.trace(execution, "batch_reconcile", job=job, once=True)
            headers = {"x-request-id": response.get("request_id")}
            try:
                if item.get("error") or response.get("status_code") != 200:
                    raise BridgeError("invalid_response")
                reply = parse_completion(response.get("body"), headers, None)
                receipt = asdict(reply)
                decision = decide(reply.extraction, lambda stage, **event:
                                  jobs.trace(execution, stage, job=job, once=True, **event))
            except BridgeError as error:
                metadata = error.receipt or completion_metadata(response.get("body"), headers, None)
                receipt = {"extraction": {}, **metadata}
                decision = invalid_response()
            outcome = engine.persist_result(job, batch["local_id"], binding["fence"], receipt, decision,
                                            admission=admission, batch_id=batch["remote_id"])
        if "receipt" not in outcome:
            return
        if outcome.get("batch_id") != batch["remote_id"] or (
            attempt and outcome.get("billing_attempt") != attempt
        ):
            raise ValueError("Saved receipt does not belong to this batch item")
        if attempt:
            self.usage.record_response(attempt, outcome["receipt"], batch_id=batch["remote_id"])
        else:
            self.usage.record_admin_response(workspace=batch["workspace"], account=batch["account"], job=job,
                                             source=jobs.first_source(job) or "portal", mode="batch", receipt=outcome["receipt"],
                                             timestamp=outcome["completed_at"], batch_id=batch["remote_id"])
        receipt = outcome["receipt"]
        if (batch_charge is not None and receipt.get("cost_ngn") is None and receipt.get("request_id")
                and response.get("status_code") == 200 and not item.get("error")
                and response.get("request_id") == receipt["request_id"]):
            self.usage.settle_batch_charge(workspace=batch["workspace"], account=batch["account"], role=batch["role"],
                job=job, batch_id=batch["remote_id"], request_id=receipt["request_id"], amount=batch_charge,
                attempt=attempt)
        jobs.trace(execution, "expenditure", job=job, once=True)
        if route:
            route(batch, jobs, job, outcome)
        else:
            jobs.mark_routed(job)
