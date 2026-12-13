"""Private scheduler for isolated portal work, Drive intake and Gmail discovery."""

import argparse
import json
import os
import signal
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from filelock import FileLock, Timeout

from app.bridge_client import BridgeClient
from app.bridge_smoke import ROOT
from app.demo_worker import DemoRun, STATE
from app.drive_client import DriveClient
from app.drive_state import DriveState
from app.execution_events import TRIGGER, stamp, triggered
from app.gmail_intake import GmailIntake
from app.invoice_contract import CATEGORIES, PROMPT_V2
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches
from app.synthetic_demo import admin_synthetic_demo_authorization
from app.provider_account import ProviderAccount
from app.operator_requests import ACTIONS, REVIEWER_PROCESS, OperatorRequests
from app.portal_accounts import PortalAccounts
from app.portal_drive_intake import handoff_portal
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.reviewer_drive_storage import ReviewerDriveStorage
from app.runtime_settings import RuntimeSettings, flag, integer
from app.scan_history import SCAN_CHANNELS, ScanHistory, scan_counts
from app.usage_ledger import AdmissionDenied, UsageLedger
from app.v3_compatibility import CompatibilityRunError, DirectCompatibilityRunner


def read_status(root, now):
    try:
        snapshot = json.loads((root / "worker-status.json").read_bytes())
    except (OSError, ValueError):
        return {"ready": False, "online": False, "tasks": {}, "operations": {}}
    age = now - snapshot["heartbeat"]
    direct = snapshot["tasks"].get("portal", {})
    ready = 0 <= age <= snapshot["fresh_seconds"] and direct.get("status") == "ok"
    return {"ready": ready, "online": 0 <= age <= snapshot["fresh_seconds"],
            "heartbeat": snapshot["heartbeat"], "tasks": snapshot["tasks"],
            "scheduler_enabled": snapshot.get("scheduler_enabled", True),
            "manual_enabled": snapshot.get("manual_enabled", False),
            "operations": snapshot.get("operations", {}), "active_batches": snapshot.get("active_batches")}


def workspace_database(root, workspace, role):
    if role == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
        return Path(os.environ["DRIVE_STATE_FILE"]).with_suffix(".sqlite")
    return root / workspace / "jobs.sqlite"


class Scheduler:
    def __init__(self, root, tasks, clock=time.time, *, freshness=300, scheduled=True, manual=False, scan_admin_email=None):
        self.root, self.tasks, self.clock = root, tasks, clock
        self.freshness, self.scheduled, self.manual = freshness, scheduled, manual
        self.requests = OperatorRequests(root / "operator.sqlite")
        self.scan_history = ScanHistory(self.requests)
        self.scan_admin_email = scan_admin_email
        self.initialized = False

    def _scan_workspace(self):
        path = self.root / "accounts.sqlite"
        if self.scan_admin_email and path.is_file():
            try:
                with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                    row = db.execute("SELECT workspace FROM accounts WHERE role='admin' AND email=?",
                                     (self.scan_admin_email.strip().casefold(),)).fetchone()
                    return row[0] if row else None
            except sqlite3.Error:
                return None
        return None

    def _operation(self, item, stage, *, status="completed", code=None, count=None, duration=None):
        role = "reviewer" if item["action"] == REVIEWER_PROCESS else "admin"
        path = workspace_database(self.root, item["workspace"], role)
        path.parent.mkdir(parents=True, exist_ok=True)
        repo = InvoiceJobRepository(path)
        repo.trace(item["id"], stage, status=status, code=code, duration=duration, once=True,
                   metadata={"trigger": "manual", "initiator_role": role, "trigger_id": item["id"],
                             "requested_at": item["requested"] * 1000, "count": count,
                             "execution_started_at": item["started"] * 1000 if item["started"] else None,
                             "queue_wait_ms": ((item["started"] - item["requested"]) * 1000
                                               if item["started"] is not None else None)})

    def _manual(self, previous):
        if not self.manual:
            return
        item = self.requests.claim(self.clock())
        if item is None:
            return
        action = item["action"]
        run = self.tasks.get("portal" if action == REVIEWER_PROCESS else action)
        role = "reviewer" if action == REVIEWER_PROCESS else "admin"
        self._operation(item, "manual_trigger", status="queued")
        self._operation(item, "operation_running", status="running")
        start = stamp()
        count = None
        try:
            with triggered("manual", item["id"], role=role, requested_at=item["requested"] * 1000,
                           started_at=item["started"] * 1000):
                if action == "health":
                    # Refresh local runtime evidence without probing private inboxes or sending Bridge requests.
                    count = sum(row.get("status") == "ok" for row in previous.values())
                elif run is not None and action in {"portal", REVIEWER_PROCESS}:
                    if role == "admin" and "drive_queue" in self.tasks and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                        count = self.tasks["drive_queue"][1]()
                    else:
                        count = run[1](workspace=item["workspace"], role=role)
                elif run is not None:
                    with self.scan_history.observe(item["id"], item["workspace"], action, "manual"):
                        count = run[1]()
                else:
                    raise ValueError("Operation unavailable")
        except Exception:
            self.requests.finish(item["id"], self.clock(), state="failed")
            self._operation(item, "operation_finished", status="failed", code="SERVICE_UNAVAILABLE",
                            duration=max(0, stamp() - start))
        else:
            finished_at = int(self.clock())
            if isinstance(count, dict):
                entry = previous.setdefault(action, {})
                entry["manual_counts"] = count
                entry["manual_succeeded_at"] = finished_at
                entry["manual_result_count"] = count.get("uploaded")
                count = count.get("uploaded")
            elif action in {"gmail", "drive"}:
                entry = previous.setdefault(action, {})
                entry["manual_succeeded_at"] = finished_at
                entry["manual_result_count"] = count
            self.requests.finish(item["id"], finished_at, state="completed", count=count)
            self._operation(item, "operation_finished", count=count, duration=max(0, stamp() - start))

    def tick(self):
        path = self.root / "worker-status.json"
        with FileLock(str(self.root / "worker.lock"), timeout=0):
            previous = read_status(self.root, self.clock())["tasks"]
            if not self.initialized:
                self.scan_history.recover(stamp())
                for item in self.requests.interrupt_running(self.clock()):
                    self._operation(item, "operation_interrupted", status="failed", code="UNCERTAIN_API_SUBMISSION")
                self.initialized = True
            self._manual(previous)
            for name, (interval, run) in self.tasks.items():
                if not self.scheduled and name not in {"portal", "drive_queue", "recovery", "retention", "batch_poll",
                                                       "wekoya_account"}:
                    continue
                now = self.clock()
                prior = previous.get(name, {})
                if interval is None:
                    due = run(now, prior)
                    if not due:
                        continue
                    run = due
                elif now - prior.get("attempted_at", float("-inf")) < interval:
                    continue
                try:
                    trigger_id = "scheduled:" + uuid4().hex
                    workspace = self._scan_workspace() if name in SCAN_CHANNELS else None
                    with triggered("scheduled", trigger_id, requested_at=int(now * 1000),
                                   started_at=stamp()):
                        with self.scan_history.observe(trigger_id, workspace, name, "scheduled"):
                            count = run()
                    result = {"status": "ok", "count": count, "succeeded_at": int(self.clock())}
                    if isinstance(count, dict):
                        result.update(count=count.get("uploaded"), counts=count)
                    for manual_key in ("manual_counts", "manual_succeeded_at", "manual_result_count"):
                        if manual_key in prior:
                            result[manual_key] = prior[manual_key]
                except Exception:
                    result = {"status": "unavailable", "succeeded_at": prior.get("succeeded_at")}
                    for manual_key in ("manual_counts", "manual_succeeded_at", "manual_result_count"):
                        if manual_key in prior:
                            result[manual_key] = prior[manual_key]
                previous[name] = {"attempted_at": int(now), **result}
            operations = {name: {"enabled": name == "health" or name in self.tasks,
                                 "interval_seconds": self.tasks[name][0] if name in self.tasks else None,
                                 "next_at": (previous[name]["attempted_at"] + self.tasks[name][0]
                                             if (name in previous and name in self.tasks and self.tasks[name][0]
                                                 and (self.scheduled or name in {"portal", "batch_poll"})) else None)}
                          for name in ACTIONS}
            content = {"heartbeat": int(self.clock()), "fresh_seconds": self.freshness, "tasks": previous,
                       "scheduler_enabled": self.scheduled, "manual_enabled": self.manual,
                       "operations": operations}
            batch_db = self.root / "native-batches.sqlite"
            if batch_db.is_file():
                with closing(sqlite3.connect(batch_db, timeout=5)) as db:
                    content["active_batches"] = db.execute(
                        "SELECT COUNT(*) FROM native_batches WHERE state='active'"
                    ).fetchone()[0]
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(content, allow_nan=False), encoding="utf-8")
            temporary.replace(path)
            return content


class PortalQueue:
    def __init__(self, root, settings, clock=time.time, *, reviewer_storage=None):
        self.root, self.settings, self.clock = root, settings, clock
        self.accounts = PortalAccounts(root / "accounts.sqlite", clock)
        self.usage = UsageLedger(root / "usage.sqlite", settings, clock)
        self.reviewer_storage = reviewer_storage or (
            ReviewerDriveStorage.configured if flag(os.environ, "REVIEWER_DRIVE_ENABLED") else None
        )

    def storage(self, account):
        return self.reviewer_storage(self.root, account["workspace"]) if (
            self.reviewer_storage and account["role"] == "reviewer"
        ) else None

    def jobs(self):
        for account in self.accounts.workspaces():
            path = workspace_database(self.root, account["workspace"], account["role"])
            if path.is_file():
                yield account, InvoiceJobRepository(path)

    def _record_deferral(self, jobs, job_id, denial, role, *, mode="direct"):
        jobs.record_deferral(
            job_id, code=denial.reason_code, scope=denial.scope, reason=str(denial),
            now=int(self.clock()), mode=mode, trace_code=denial.trace_code_for(role),
        )

    def recover(self):
        count = 0
        for account, jobs in self.jobs():
            count += jobs.recover_expired(int(self.clock()))
            self.usage.recover_workspace(account["workspace"], jobs, role=account["role"])
            for job in jobs.demo_snapshot()["jobs"]:
                if job["file_id"] or job["state"] not in {"extracted", "uncertain"} or not job["outcome_json"]:
                    continue
                outcome = json.loads(job["outcome_json"])
                if outcome.get("retention_expired"):
                    continue
                attempt = outcome.get("billing_attempt")
                if attempt:
                    if "receipt" in outcome:
                        self.usage.record_response(attempt, outcome["receipt"], batch_id=outcome.get("batch_id"))
                    else:
                        self.usage.change_pending(
                            attempt, uncertain=not bool(outcome.get("rejected_before_billing")),
                        )
                elif account["role"] == "admin" and "receipt" in outcome:
                    self.usage.record_admin_response(
                        workspace=account["workspace"], account=account["email"], job=job["id"],
                        source="portal", mode="batch" if outcome.get("batch_id") else "direct",
                        receipt=outcome["receipt"], timestamp=outcome["completed_at"],
                        batch_id=outcome.get("batch_id"),
                    )
                if job["state"] == "extracted":
                    storage = self.storage(account)
                    if storage:
                        item = next(row for row in jobs.portal_documents() if row["job_id"] == job["id"])
                        storage.route(jobs, item, outcome["decision"]["folder"])
                    else:
                        jobs.mark_routed(job["id"])
        return count

    def retain(self):
        cutoff = datetime.fromtimestamp(self.clock(), timezone.utc) - timedelta(hours=self.settings.retention_hours)
        count = 0
        for account, jobs in self.jobs():
            if account["role"] != "reviewer":
                continue
            storage = self.storage(account)
            if not storage:
                count += jobs.expire_portal_pdfs(cutoff.strftime("%Y-%m-%d %H:%M:%S"))
                continue
            considered = set()
            for item in jobs.portal_documents():
                job = item["job_id"]
                if job in considered or item["state"] == "claimed":
                    continue
                considered.add(job)
                if storage.expired(item, self.clock(), self.settings.retention_hours):
                    settled = False
                    if item["state"] == "extracted" and item["outcome_json"]:
                        outcome = json.loads(item["outcome_json"])
                        attempt = outcome.get("billing_attempt")
                        if attempt and "receipt" in outcome:
                            self.usage.record_response(attempt, outcome["receipt"], batch_id=outcome.get("batch_id"))
                            settled = True
                    count += storage.expire(jobs, item, settled=settled)
        return count

    def process(self, bridge, *, workspace=None, role=None):
        self.recover()
        for account, jobs in self.jobs():
            if workspace is not None and (account["workspace"] != workspace or account["role"] != role):
                continue
            if account["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                continue  # Centralized uploads go through the Drive handoff and shared queue.
            seen_jobs = set()
            for item in reversed(jobs.portal_documents()):
                job_id = item["job_id"]
                if job_id in seen_jobs or item["state"] != "queued" or item["mode"] != "direct":
                    continue
                seen_jobs.add(job_id)
                storage = self.storage(account)
                if storage and storage.expired(item, self.clock(), self.settings.retention_hours):
                    continue
                document = None if storage else jobs.portal_pdf(item["document_id"])
                if document is None and not storage:
                    continue
                denial = self.usage.check_admission(
                    workspace=account["workspace"], role=account["role"], mode="direct", job=job_id,
                )
                if denial is not None:
                    if denial.code != "DUPLICATE_ATTEMPT":
                        self._record_deferral(jobs, job_id, denial, account["role"], mode="direct")
                    continue
                existing = TRIGGER.get() or {}
                if existing.get("trigger") == "manual":
                    processed = self._process_portal_job(account, jobs, item, document, bridge, storage)
                else:
                    requested = datetime.fromisoformat(item["created_at"]).replace(tzinfo=timezone.utc)
                    execution = "upload:" + item["document_id"]
                    requested_ms = next(
                        (event["metadata"]["requested_at"] for event in jobs.events(execution=item["document_id"])
                         if event["stage"] == "upload_trigger" and "requested_at" in event["metadata"]),
                        int(requested.timestamp() * 1000),
                    )
                    with triggered("upload", execution, role=account["role"],
                                   requested_at=requested_ms, started_at=stamp()):
                        processed = self._process_portal_job(account, jobs, item, document, bridge, storage)
                if processed is False:
                    break
                if processed:
                    return 1
        return 0

    def _process_portal_job(self, account, jobs, item, document, bridge, storage=None):
        owner = uuid4().hex
        job = item["job_id"]
        fence = jobs.claim(job, owner, int(self.clock()), 300)
        if fence is None:
            return None
        if storage:
            try:
                document = storage.prepare(jobs, item)
            except Exception:
                jobs.release_claim(job, owner, fence)
                raise
            if document is None:
                jobs.release_claim(job, owner, fence)
                return None
        designated_demo = (account["role"] == "reviewer" and
                           account["email"].casefold() == self.settings.demo_email.casefold())
        demo_authorization = admin_synthetic_demo_authorization(self.settings, account["role"], document)
        admission = (ReviewerAdmission(self.usage, uuid4().hex, account["workspace"],
                                       account["email"], "portal", role="reviewer",
                                       trusted_demo_context=designated_demo)
                     if account["role"] == "reviewer" else ReviewerAdmission(
                         self.usage, f"admin:{account['workspace']}:{job}:{owner}", account["workspace"],
                         account["email"], "portal", role="admin",
                         synthetic_policy_override="allow_demo" if demo_authorization else None,
                         synthetic_demo_authorization=demo_authorization))
        try:
            outcome = ProcessingEngine(jobs, lambda: int(self.clock())).submit(
                job, owner, fence, document, bridge, admission=admission,
            )
        except AdmissionDenied as error:
            jobs.release_claim(job, owner, fence)
            if error.code != "DUPLICATE_ATTEMPT":
                self._record_deferral(jobs, job, error, account["role"], mode="direct")
            return False
        if "receipt" in outcome:
            self.recover()
        elif outcome.get("provider_error"):
            raise RuntimeError("Bridge temporarily unavailable")
        return 1


def tasks_for(root, settings, bridge):
    queue = PortalQueue(root, settings)
    tasks = {"recovery": (settings.retry_minutes * 60, queue.recover),
             "retention": (integer(os.environ, "RETENTION_CLEANUP_INTERVAL_SECONDS", 3600, 1, 86400), queue.retain)}
    zone = ZoneInfo(settings.timezone)

    def drive_runner():
        workspace = next((account["workspace"] for account in queue.accounts.workspaces()
                          if account["role"] == "admin" and account["email"] == settings.admin_email.casefold()),
                         "local-drive-pilot")
        return DemoRun(DriveClient.from_environment(), state_path=Path(os.getenv("DRIVE_STATE_FILE") or STATE),
                       usage=queue.usage, admin_account=settings.admin_email, admin_workspace=workspace)

    drive_mode = os.getenv("ADMIN_DRIVE_PROCESSING_MODE") or "direct"
    if drive_mode not in {"direct", "batch"}:
        raise ValueError("ADMIN_DRIVE_PROCESSING_MODE must be direct or batch")

    def daily_report(now, previous):
        fields = settings.daily_report_cron.split()
        if len(fields) != 5 or fields[2:] != ["*", "*", "*"]:
            raise ValueError("DAILY_REPORT_CRON must specify a daily minute and hour")
        minute, hour = map(int, fields[:2])
        current = datetime.fromtimestamp(now, zone)
        due = current.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()
        if now < due or previous.get("attempted_at", 0) >= due:
            return None

        def report():
            data = queue.usage.expenditure(period="today")["totals"]
            (root / "daily-report.json").write_text(json.dumps(data), encoding="utf-8")
            return data["known_requests"]

        return report

    tasks["daily_report"] = (None, daily_report)
    if bridge is not None and flag(os.environ, "WORKER_DIRECT_ENABLED"):
        def process_queue(*, workspace=None, role=None):
            # Keep a manual queue pass bounded on the single private worker.
            limit = 3 if (TRIGGER.get() or {}).get("trigger") == "manual" else 1
            processed = 0
            for _ in range(limit):
                count = queue.process(bridge, workspace=workspace, role=role)
                if not count:
                    break
                processed += count
            return processed

        tasks["portal"] = (integer(os.environ, "PORTAL_POLL_SECONDS", 5, 1, 300),
                           process_queue)
    if bridge is not None and settings.batch_enabled and flag(os.environ, "WORKER_BATCH_PDF_VERIFIED"):
        native = NativeBatches(root / "native-batches.sqlite", bridge, queue.usage, time.time)

        def submit_batches():
            submitted = 0
            for account, jobs in queue.jobs():
                if account["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                    runner = drive_runner()
                    handoff_portal(jobs, runner.drive, runner.journal)
                    with closing(runner.batch_candidates()) as candidates:
                        if native.submit({**account, "trusted_demo_context": False,
                                          "admin_demo_synthetic_sha256_allowlist": sorted(
                                              settings.admin_demo_synthetic_sha256_allowlist)}, jobs, candidates):
                            submitted += 1
                    continue
                queued_rows = []
                seen = set()
                for row in jobs.portal_documents():
                    if row["job_id"] in seen or row["state"] != "queued" or row["mode"] != "batch":
                        continue
                    seen.add(row["job_id"])
                    storage = queue.storage(account)
                    if storage and storage.expired(row, time.time(), settings.retention_hours):
                        continue
                    queued_rows.append(row)
                if not queued_rows:
                    continue
                denial = queue.usage.check_admission(
                    workspace=account["workspace"], role=account["role"], mode="batch",
                )
                if denial is not None:
                    if denial.code != "DUPLICATE_ATTEMPT":
                        for row in queued_rows:
                            queue._record_deferral(jobs, row["job_id"], denial, account["role"], mode="batch")
                    continue
                candidates = []
                for row in queued_rows:
                    storage = queue.storage(account)
                    document = storage.prepare(jobs, row) if storage else jobs.portal_pdf(row["document_id"])
                    if document is not None:
                        candidates.append((row["job_id"], document))
                account = {**account, "trusted_demo_context": (
                    account["role"] == "reviewer" and
                    account["email"].casefold() == settings.demo_email.casefold()
                ), "admin_demo_synthetic_sha256_allowlist": (
                    sorted(settings.admin_demo_synthetic_sha256_allowlist)
                    if account["role"] == "admin" else []
                )}
                if native.submit(account, jobs, candidates):
                    submitted += 1
            return submitted

        tasks["batch_submit"] = (settings.batch_submit_minutes * 60, submit_batches)
        def poll_batches():
            workspaces = {account["workspace"]: (account, jobs) for account, jobs in queue.jobs()}

            def route(batch, jobs, job, outcome):
                account = workspaces[batch["workspace"]][0]
                if account["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                    drive_runner().route_batch(job, outcome)
                    return
                storage = queue.storage(account)
                if storage:
                    item = next(row for row in jobs.portal_documents() if row["job_id"] == job)
                    storage.route(jobs, item, outcome["decision"]["folder"])
                else:
                    jobs.mark_routed(job)

            return native.poll({key: pair[1] for key, pair in workspaces.items()}, route=route)

        tasks["batch_poll"] = (settings.batch_poll_minutes * 60, poll_batches)
    if flag(os.environ, "GMAIL_ENABLED", flag(os.environ, "GMAIL_DISCOVERY_ENABLED")):
        if settings.admin_admission == "authorized" and (
            not flag(os.environ, "GMAIL_RELEVANCE_SCREENING_ENABLED", True)
            or (os.getenv("GMAIL_UNCERTAIN_POLICY") or "review") != "review"
        ):
            raise ValueError("Authorized Gmail admission requires relevance screening and review")

        def discover_gmail():
            drive = DriveClient.from_environment()
            state = Path(os.getenv("DRIVE_STATE_FILE") or STATE)
            if not state.is_file():
                drive.bind_existing_subfolders(state)
            engine = ProcessingEngine(InvoiceJobRepository(state.with_suffix(".sqlite")), lambda: int(time.time()))
            journal = DriveState(state, drive.root_id)
            scheduled_at = stamp() if (TRIGGER.get() or {}).get("trigger") == "scheduled" else None
            intake = GmailIntake.from_environment(settings)
            count = intake.ingest(engine, drive, journal, scheduled_at=scheduled_at)
            with journal.locked() as saved:
                eligible = {row["file_id"] for row in saved.get("gmail_attachments", {}).values()
                            if row.get("complete") and row.get("file_id")}
            runner = DemoRun(drive, state_path=state, usage=queue.usage, admin_account=settings.admin_email)
            runner.enqueue(drive_mode, scheduled_at=scheduled_at, eligible_file_ids=eligible)
            return {**intake.stats, "uploaded": count}

        gmail_seconds = integer(os.environ, "GMAIL_SCAN_INTERVAL_SECONDS", settings.gmail_scan_minutes * 60,
                                1, 86400)
        tasks["gmail"] = (gmail_seconds, discover_gmail)
    if flag(os.environ, "DRIVE_DISCOVERY_ENABLED"):
        def discover_drive():
            drive = DriveClient.from_environment()
            state = Path(os.getenv("DRIVE_STATE_FILE") or STATE)
            if not state.is_file():
                drive.bind_existing_subfolders(state)
            runner = DemoRun(drive, state_path=state, usage=queue.usage, admin_account=settings.admin_email)
            if flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                transferred = handoff_portal(runner.jobs, drive, DriveState(state, drive.root_id))
                scan_counts("drive", transferred=transferred)
            scheduled_at = stamp() if (TRIGGER.get() or {}).get("trigger") == "scheduled" else None
            return runner.enqueue(drive_mode, scheduled_at=scheduled_at)

        tasks["drive"] = (settings.drive_scan_minutes * 60, discover_drive)
    if bridge is not None and flag(os.environ, "WORKER_DRIVE_INFERENCE_ENABLED"):
        def drain_drive():
            runner = drive_runner()
            if flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE"):
                handoff_portal(runner.jobs, runner.drive, runner.journal)
            return runner.drain(bridge)

        tasks["drive_queue"] = (integer(os.environ, "PORTAL_POLL_SECONDS", 5, 1, 300), drain_drive)
    if bridge is not None and flag(os.environ, "WORKER_WEKOYA_ACCOUNT_ENABLED") and os.getenv("WEKOYA_API_KEY_FILE"):
        account_monitor = ProviderAccount(root, bridge, time.time)
        tasks["wekoya_account"] = (60, account_monitor.refresh)
    return tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(os.getenv("PORTAL_DATA_DIR") or ROOT / "data/portal"))
    parser.add_argument("--reconcile-batch", type=Path, help="Read approved batch attribution from a private JSON file")
    parser.add_argument("--apply-batch-charge", action="store_true", help="Apply the verified reconciliation")
    parser.add_argument("--run-v3-direct-compatibility", action="store_true",
                        help="Run the single hash-allowlisted operator-only V3 direct compatibility request")
    parser.add_argument("--recover-v3-direct-compatibility", metavar="RUN_ID",
                        help="Recover a prior direct compatibility run without resubmitting it")
    args = parser.parse_args()
    if args.run_v3_direct_compatibility and args.recover_v3_direct_compatibility:
        parser.error("Choose either --run-v3-direct-compatibility or --recover-v3-direct-compatibility")
    if args.apply_batch_charge and not args.reconcile_batch:
        parser.error("--apply-batch-charge requires --reconcile-batch")
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig", interpolate=False)
    if not flag(os.environ, "WORKER_ENABLED"):
        parser.exit(2, "Worker is disabled.\n")
    args.root.mkdir(parents=True, exist_ok=True)
    settings = RuntimeSettings.from_env()
    if settings.live_inference and not flag(os.environ, "REVIEWER_DRIVE_ENABLED"):
        parser.exit(2, "Live reviewer inference requires isolated reviewer Drive storage.\n")
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    with httpx.Client(transport=httpx.HTTPTransport(retries=1), trust_env=False) as http:
        mounted_key = bool(os.getenv("WEKOYA_API_KEY_FILE"))
        if args.reconcile_batch and not mounted_key:
            parser.exit(2, "Wekoya batch reconciliation requires a mounted worker credential.\n")
        inference = (flag(os.environ, "WORKER_DIRECT_ENABLED") or flag(os.environ, "WORKER_DRIVE_INFERENCE_ENABLED")
                     or settings.batch_enabled and flag(os.environ, "WORKER_BATCH_PDF_VERIFIED"))
        account_monitoring = mounted_key and flag(os.environ, "WORKER_WEKOYA_ACCOUNT_ENABLED")
        bridge = None
        if inference or args.reconcile_batch or account_monitoring:
            try:
                bridge = BridgeClient.from_environment(http, PROMPT_V2 + json.dumps(CATEGORIES))
            except ValueError:
                if inference or args.reconcile_batch:
                    parser.exit(2, "Wekoya worker configuration is unavailable.\n")
        if args.run_v3_direct_compatibility:
            if not mounted_key:
                parser.exit(2, "The compatibility runner requires the worker-scoped Bridge credential mount.\n")
            if not flag(os.environ, "WORKER_DIRECT_ENABLED") or bridge is None:
                parser.exit(2, "The existing worker direct-inference gate is disabled.\n")
            queue = PortalQueue(args.root, settings)
            try:
                with FileLock(str(args.root / "worker.lock"), timeout=0):
                    runner = DirectCompatibilityRunner(
                        root=args.root, usage=queue.usage, master_bridge=bridge,
                        admin_email=settings.admin_email, clock=time.time,
                    )
                    result = runner.run()
            except Timeout:
                parser.exit(2, "The private worker is busy; no compatibility request was started.\n")
            except CompatibilityRunError as error:
                parser.exit(2, f"Compatibility run stopped: {error}\n")
            except Exception:
                parser.exit(2, "Compatibility run failed safely; inspect the private worker ledger.\n")
            print(json.dumps(result, sort_keys=True, allow_nan=False))
            return
        if args.recover_v3_direct_compatibility:
            queue = PortalQueue(args.root, settings)
            try:
                with FileLock(str(args.root / "worker.lock"), timeout=0):
                    runner = DirectCompatibilityRunner(
                        root=args.root, usage=queue.usage, master_bridge=None,
                        admin_email=settings.admin_email, clock=time.time,
                    )
                    result = runner.recover(args.recover_v3_direct_compatibility)
            except Timeout:
                parser.exit(2, "The private worker is busy; compatibility recovery did not run.\n")
            except CompatibilityRunError as error:
                parser.exit(2, f"Compatibility recovery stopped: {error}\n")
            except Exception:
                parser.exit(2, "Compatibility recovery failed safely; the durable gate remains authoritative.\n")
            print(json.dumps(result, sort_keys=True, allow_nan=False))
            return
        if args.reconcile_batch:
            try:
                evidence = json.loads(args.reconcile_batch.read_bytes())
                with FileLock(str(args.root / "worker.lock"), timeout=5):
                    if not (args.root / "native-batches.sqlite").is_file() or not (args.root / "usage.sqlite").is_file():
                        raise ValueError("Existing settlement databases are required")
                    queue = PortalQueue(args.root, settings)
                    jobs = next(jobs for owner, jobs in queue.jobs()
                                if owner["role"] == "admin" and owner["workspace"] == evidence["workspace"])
                    batches = NativeBatches(args.root / "native-batches.sqlite", bridge, queue.usage, time.time)
                    pending = batches.reconcile_historical(jobs, **evidence, apply=args.apply_batch_charge)
            except (KeyError, TypeError, ValueError, OSError, StopIteration, Timeout, httpx.HTTPError, sqlite3.Error):
                parser.exit(2, "Batch charge reconciliation could not verify the evidence.\n")
            print(("Batch charge reconciled." if args.apply_batch_charge else "Batch charge verified for reconciliation.")
                  if pending else "Batch charge already reconciled.")
            return
        scheduler = Scheduler(args.root, tasks_for(args.root, settings, bridge),
                              scheduled=flag(os.environ, "SCHEDULER_ENABLED", True),
                              manual=flag(os.environ, "MANUAL_TRIGGER_ENABLED"), scan_admin_email=settings.admin_email)
        while not stop.is_set():
            try:
                scheduler.tick()
            except Timeout:
                pass  # Another process owns the single-worker lock for this volume.
            stop.wait(2)


if __name__ == "__main__":
    main()
