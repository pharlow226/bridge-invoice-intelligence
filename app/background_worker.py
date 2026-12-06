"""Private scheduler for isolated portal work, Drive intake and Gmail discovery."""

import argparse
import json
import os
import signal
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from filelock import FileLock

from app.bridge_client import BridgeClient
from app.bridge_smoke import PROMPT, ROOT
from app.demo_worker import DemoRun, STATE
from app.drive_client import DriveClient
from app.drive_state import DriveState
from app.execution_events import stamp
from app.gmail_intake import GmailIntake
from app.invoice_contract import CATEGORIES
from app.job_repository import InvoiceJobRepository
from app.native_batches import NativeBatches
from app.portal_accounts import PortalAccounts
from app.processing_engine import ProcessingEngine, ReviewerAdmission
from app.runtime_settings import RuntimeSettings, flag, integer
from app.usage_ledger import AdmissionDenied, UsageLedger


def read_status(root, now):
    try:
        snapshot = json.loads((root / "worker-status.json").read_bytes())
    except (OSError, ValueError):
        return {"ready": False, "tasks": {}}
    age = now - snapshot["heartbeat"]
    direct = snapshot["tasks"].get("portal", {})
    ready = 0 <= age <= snapshot["fresh_seconds"] and direct.get("status") == "ok"
    return {"ready": ready, "heartbeat": snapshot["heartbeat"], "tasks": snapshot["tasks"]}


class Scheduler:
    def __init__(self, root, tasks, clock=time.time, *, freshness=300):
        self.root, self.tasks, self.clock = root, tasks, clock
        self.freshness = freshness

    def tick(self):
        path = self.root / "worker-status.json"
        with FileLock(str(self.root / "worker.lock"), timeout=0):
            previous = read_status(self.root, self.clock())["tasks"]
            for name, (interval, run) in self.tasks.items():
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
                    count = run()
                    result = {"status": "ok", "count": count, "succeeded_at": int(self.clock())}
                except Exception:
                    result = {"status": "unavailable", "succeeded_at": prior.get("succeeded_at")}
                previous[name] = {"attempted_at": int(now), **result}
            content = {"heartbeat": int(self.clock()), "fresh_seconds": self.freshness, "tasks": previous}
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(content, allow_nan=False), encoding="utf-8")
            temporary.replace(path)
            return content


class PortalQueue:
    def __init__(self, root, settings, clock=time.time):
        self.root, self.settings, self.clock = root, settings, clock
        self.accounts = PortalAccounts(root / "accounts.sqlite", clock)
        self.usage = UsageLedger(root / "usage.sqlite", settings, clock)

    def jobs(self):
        for account in self.accounts.workspaces():
            path = (Path(os.environ["DRIVE_STATE_FILE"]).with_suffix(".sqlite")
                    if account["role"] == "admin" and flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE")
                    else self.root / account["workspace"] / "jobs.sqlite")
            if path.is_file():
                yield account, InvoiceJobRepository(path)

    def recover(self):
        count = 0
        for account, jobs in self.jobs():
            count += jobs.recover_expired(int(self.clock()))
            for job in jobs.demo_snapshot()["jobs"]:
                if job["file_id"] or job["state"] not in {"extracted", "uncertain"} or not job["outcome_json"]:
                    continue
                outcome = json.loads(job["outcome_json"])
                if account["role"] == "reviewer":
                    attempt = outcome.get("billing_attempt")
                    if attempt and "receipt" in outcome:
                        self.usage.record_response(attempt, outcome["receipt"], batch_id=outcome.get("batch_id"))
                    elif attempt:
                        self.usage.change_pending(attempt, uncertain=True)
                elif "receipt" in outcome:
                    self.usage.record_admin_response(
                        workspace=account["workspace"], account=account["email"], job=job["id"],
                        source="portal", mode="batch" if outcome.get("batch_id") else "direct",
                        receipt=outcome["receipt"], timestamp=outcome["completed_at"],
                        batch_id=outcome.get("batch_id"),
                    )
                if job["state"] == "extracted":
                    jobs.mark_routed(job["id"])
        return count

    def retain(self):
        cutoff = datetime.fromtimestamp(self.clock(), timezone.utc) - timedelta(hours=self.settings.retention_hours)
        return sum(jobs.expire_portal_pdfs(cutoff.strftime("%Y-%m-%d %H:%M:%S"))
                   for account, jobs in self.jobs() if account["role"] == "reviewer")

    def process(self, bridge):
        self.recover()
        for account, jobs in self.jobs():
            for item in reversed(jobs.portal_documents()):
                if item["state"] != "queued" or item["mode"] != "direct":
                    continue
                document = jobs.portal_pdf(item["document_id"])
                if document is None:
                    continue
                owner = uuid4().hex
                job = item["job_id"]
                fence = jobs.claim(job, owner, int(self.clock()), 300)
                if fence is None:
                    continue
                admission = (ReviewerAdmission(self.usage, uuid4().hex, account["workspace"],
                                               account["email"], "portal")
                             if account["role"] == "reviewer" else None)
                try:
                    outcome = ProcessingEngine(jobs, lambda: int(self.clock())).submit(
                        job, owner, fence, document, bridge, admission=admission,
                    )
                except AdmissionDenied:
                    jobs.release_claim(job, owner, fence)
                    break
                if "receipt" in outcome:
                    self.recover()
                elif outcome.get("provider_error"):
                    raise RuntimeError("Bridge temporarily unavailable")
                return 1
        return 0


def tasks_for(root, settings, bridge):
    queue = PortalQueue(root, settings)
    tasks = {"recovery": (settings.retry_minutes * 60, queue.recover), "retention": (300, queue.retain)}
    zone = ZoneInfo(settings.timezone)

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
        tasks["portal"] = (integer(os.environ, "PORTAL_POLL_SECONDS", 5, 1, 300),
                           lambda: queue.process(bridge))
    if bridge is not None and settings.batch_enabled and flag(os.environ, "WORKER_BATCH_PDF_VERIFIED"):
        native = NativeBatches(root / "native-batches.sqlite", bridge, queue.usage, time.time)

        def submit_batches():
            submitted = 0
            for account, jobs in queue.jobs():
                candidates = []
                for row in jobs.portal_documents():
                    if row["state"] == "queued" and row["mode"] == "batch":
                        document = jobs.portal_pdf(row["document_id"])
                        if document is not None:
                            candidates.append((row["job_id"], document))
                if native.submit(account, jobs, candidates):
                    submitted += 1
            return submitted

        tasks["batch_submit"] = (settings.batch_submit_minutes * 60, submit_batches)
        tasks["batch_poll"] = (settings.batch_poll_minutes * 60,
                               lambda: native.poll({account["workspace"]: jobs for account, jobs in queue.jobs()}))
    if flag(os.environ, "GMAIL_DISCOVERY_ENABLED"):
        def discover_gmail():
            drive = DriveClient.from_environment()
            state = Path(os.getenv("DRIVE_STATE_FILE") or STATE)
            engine = ProcessingEngine(InvoiceJobRepository(state.with_suffix(".sqlite")), lambda: int(time.time()))
            return GmailIntake.from_environment(settings).ingest(engine, drive, DriveState(state, drive.root_id),
                                                                scheduled_at=stamp())

        tasks["gmail"] = (settings.gmail_scan_minutes * 60, discover_gmail)
    if flag(os.environ, "DRIVE_DISCOVERY_ENABLED"):
        def discover_drive():
            drive = DriveClient.from_environment()
            state = Path(os.getenv("DRIVE_STATE_FILE") or STATE)
            runner = DemoRun(drive, state_path=state, usage=queue.usage, admin_account=settings.admin_email)
            plan = runner.preview(scheduled_at=stamp())
            if bridge is not None and flag(os.environ, "WORKER_DRIVE_INFERENCE_ENABLED"):
                runner.run(plan, bridge)
            return len(plan)

        tasks["drive"] = (settings.drive_scan_minutes * 60, discover_drive)
    return tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(os.getenv("PORTAL_DATA_DIR") or ROOT / "data/portal"))
    args = parser.parse_args()
    load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig", interpolate=False)
    if not flag(os.environ, "WORKER_ENABLED"):
        parser.exit(2, "Worker is disabled.\n")
    args.root.mkdir(parents=True, exist_ok=True)
    settings = RuntimeSettings.from_env()
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    with httpx.Client(transport=httpx.HTTPTransport(retries=0), trust_env=False) as http:
        bridge = (BridgeClient.from_environment(http, PROMPT + json.dumps(CATEGORIES))
                  if (flag(os.environ, "WORKER_DIRECT_ENABLED") or flag(os.environ, "WORKER_DRIVE_INFERENCE_ENABLED")
                      or settings.batch_enabled and flag(os.environ, "WORKER_BATCH_PDF_VERIFIED")) else None)
        scheduler = Scheduler(args.root, tasks_for(args.root, settings, bridge))
        while not stop.is_set():
            scheduler.tick()
            stop.wait(2)


if __name__ == "__main__":
    main()
