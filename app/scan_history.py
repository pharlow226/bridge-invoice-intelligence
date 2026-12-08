"""Bounded scan observations in the existing operator SQLite database."""

import json
import logging
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from time import monotonic_ns

from app.execution_events import CODES, stamp

SCHEMA = """
CREATE TABLE IF NOT EXISTS intake_scans (
    id TEXT PRIMARY KEY,
    workspace TEXT NOT NULL,
    channel TEXT NOT NULL CHECK(channel IN ('drive','gmail')),
    trigger TEXT NOT NULL CHECK(trigger IN ('manual','scheduled')),
    started_ms INTEGER NOT NULL,
    finished_ms INTEGER,
    duration_ms INTEGER,
    status TEXT NOT NULL CHECK(status IN ('running','completed','failed','interrupted')),
    reason TEXT,
    counts TEXT
);
CREATE INDEX IF NOT EXISTS intake_scan_scope
ON intake_scans(workspace, channel, started_ms DESC, id DESC);
CREATE TABLE IF NOT EXISTS intake_attachment_observations (
    scan TEXT NOT NULL REFERENCES intake_scans(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL,
    observed_ms INTEGER NOT NULL,
    reason TEXT NOT NULL,
    eligibility TEXT NOT NULL CHECK(eligibility IN ('skipped','review','previously_seen','duplicate')),
    PRIMARY KEY(scan, ordinal)
);
"""
RETENTION_MS = 30 * 24 * 60 * 60 * 1000
MAX_SCANS = 20_000
SCAN_CHANNELS = {"gmail", "drive"}
COUNT_KEYS = ("discovered", "eligible", "registered", "duplicates", "skipped", "transferred",
              "previous", "review", "messages", "inspected", "queued_candidates", "observations_unavailable")
CURRENT = ContextVar("intake_scan_observation", default=None)
LOGGER = logging.getLogger(__name__)


class ScanHistory:
    def __init__(self, requests):
        self.requests = requests

    @contextmanager
    def db(self):
        with closing(self.requests.connect()) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def _write(self, sql, args=()):
        try:
            with self.db() as db:
                return db.execute(sql, args).rowcount
        except sqlite3.Error:
            LOGGER.warning("Scan observability storage is unavailable.")
            return 0

    def recover(self, now):
        self._write("""UPDATE intake_scans SET status='interrupted',reason='WORKER_INTERRUPTED'
                     WHERE status='running'""")
        self.prune(now)

    def prune(self, now, workspace=None, channel=None):
        self._write("DELETE FROM intake_scans WHERE started_ms<? AND status!='running'", (now - RETENTION_MS,))
        if workspace is not None:
            self._write("""DELETE FROM intake_scans WHERE id IN (
                SELECT id FROM intake_scans WHERE workspace=? AND channel=? AND status!='running'
                ORDER BY started_ms DESC,id DESC LIMIT -1 OFFSET ?
            )""", (workspace, channel, MAX_SCANS))

    @contextmanager
    def observe(self, scan, workspace, channel, trigger):
        if channel not in SCAN_CHANNELS:
            yield None
            return
        started = stamp()
        timer = monotonic_ns()
        recorded = self._write("""INSERT OR IGNORE INTO intake_scans
            (id,workspace,channel,trigger,started_ms,status) VALUES (?,?,?,?,?,'running')""",
                               (scan, workspace or "", channel, trigger, started))
        observer = ScanObservation(self, scan, channel) if recorded else None
        token = CURRENT.set(observer)
        try:
            yield observer
        except Exception:
            if observer:
                observer.finish(started, timer, "failed", "SERVICE_UNAVAILABLE")
            raise
        else:
            if observer:
                observer.finish(started, timer, "completed")
        finally:
            CURRENT.reset(token)
            if observer:
                self.prune(stamp(), workspace or "", channel)

    def scans(self, workspace, channel, now, limit, offset, status="", trigger=""):
        with self.db() as db:
            rows = db.execute("""SELECT id,trigger,started_ms,finished_ms,duration_ms,status,reason,counts
                FROM intake_scans WHERE workspace=? AND channel=? AND started_ms>=?
                AND (?='' OR status=?) AND (?='' OR trigger=?)
                ORDER BY started_ms DESC,id DESC LIMIT ? OFFSET ?""",
                              (workspace, channel, now - RETENTION_MS, status, status, trigger, trigger,
                               limit + 1, offset)).fetchall()
            earliest = db.execute("""SELECT MIN(started_ms) FROM intake_scans
                WHERE workspace=? AND channel=? AND started_ms>=?""",
                                  (workspace, channel, now - RETENTION_MS)).fetchone()[0]
        records = [dict(row) for row in rows[:limit]]
        for record in records:
            record["counts"] = json.loads(record["counts"]) if record["counts"] is not None else None
        return {"records": records, "recording_since_ms": earliest, "retention_days": 30,
                "next_offset": offset + limit if len(rows) > limit else None}

    def attachments(self, workspace, now, limit, offset, scan="", reason=""):
        with self.db() as db:
            rows = db.execute("""SELECT a.scan,a.ordinal,a.observed_ms,a.reason,a.eligibility,s.trigger
                FROM intake_attachment_observations a JOIN intake_scans s ON s.id=a.scan
                WHERE s.workspace=? AND s.channel='gmail' AND s.started_ms>=?
                  AND (?='' OR s.id=?) AND (?='' OR a.reason=?)
                ORDER BY s.started_ms DESC,s.id DESC,a.ordinal DESC LIMIT ? OFFSET ?""",
                              (workspace, now - RETENTION_MS, scan, scan, reason, reason, limit + 1, offset)).fetchall()
        return {"records": [dict(row) for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None}


class ScanObservation:
    def __init__(self, history, scan, channel):
        self.history, self.scan, self.channel = history, scan, channel
        self.counts = {}
        self.ordinal = 0

    def finish(self, started, timer, status, reason=None):
        self.history._write("""UPDATE intake_scans SET finished_ms=?,duration_ms=?,status=?,reason=?,counts=?
                              WHERE id=? AND status='running'""",
                            (max(started, stamp()), (monotonic_ns() - timer) // 1_000_000, status, reason,
                             json.dumps(self.counts), self.scan))


def scan_counts(channel, **counts):
    observation = CURRENT.get()
    if observation and observation.channel == channel:
        observation.counts.update({key: value for key, value in counts.items()
                                   if key in COUNT_KEYS and type(value) is int and value >= 0})


def scan_increment(channel, key, amount=1):
    observation = CURRENT.get()
    if observation and observation.channel == channel:
        scan_counts(channel, **{key: observation.counts.get(key, 0) + amount})


def attachment_decision(reason, eligibility):
    observation = CURRENT.get()
    if not observation or observation.channel != "gmail" or reason not in CODES:
        return
    observation.ordinal += 1
    saved = observation.history._write("""INSERT OR IGNORE INTO intake_attachment_observations
        (scan,ordinal,observed_ms,reason,eligibility) VALUES (?,?,?,?,?)""",
                               (observation.scan, observation.ordinal, stamp(), reason, eligibility))
    if not saved:
        scan_increment("gmail", "observations_unavailable")
