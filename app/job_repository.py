"""SQLite processing claims and recovery for a single-instance worker."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoice_jobs (
    id INTEGER PRIMARY KEY,
    sha256 TEXT NOT NULL UNIQUE,
    state TEXT NOT NULL DEFAULT 'queued'
        CHECK (state IN ('queued', 'claimed', 'submitting', 'uncertain', 'extracted', 'routed')),
    fence INTEGER NOT NULL DEFAULT 0,
    owner TEXT,
    lease_until INTEGER,
    extraction_json TEXT,
    request_id TEXT,
    cost_ngn TEXT
);
CREATE TABLE IF NOT EXISTS drive_sightings (
    file_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    PRIMARY KEY (file_id, revision)
);
CREATE TABLE IF NOT EXISTS imported_receipts (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    request_id TEXT NOT NULL UNIQUE,
    evidence_json TEXT NOT NULL
);
"""


class InvoiceJobRepository:
    """Store job transitions without holding transactions across remote calls."""

    def __init__(self, path: Path):
        self.path = path
        with closing(self._connect()) as connection:
            if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("SQLite job repository requires WAL mode")
            connection.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def discover(self, file_id: str, revision: str, document: bytes) -> int:
        digest = hashlib.sha256(document).hexdigest()
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                """SELECT job.id, job.sha256 FROM drive_sightings AS sighting
                   JOIN invoice_jobs AS job ON job.id = sighting.job_id
                   WHERE sighting.file_id = ? AND sighting.revision = ?""",
                (file_id, revision),
            ).fetchone()
            if existing is not None:
                job_id, previous_digest = existing
                if previous_digest != digest:
                    raise ValueError("Drive file revision already refers to different content")
                return job_id
            connection.execute(
                "INSERT INTO invoice_jobs (sha256) VALUES (?) ON CONFLICT(sha256) DO NOTHING",
                (digest,),
            )
            job_id, = connection.execute(
                "SELECT id FROM invoice_jobs WHERE sha256 = ?", (digest,),
            ).fetchone()
            connection.execute(
                "INSERT INTO drive_sightings (file_id, revision, job_id) VALUES (?, ?, ?)",
                (file_id, revision, job_id),
            )
            return job_id

    def claim(self, job_id: int, owner: str, now: int, lease_seconds: int) -> int | None:
        if not owner.strip() or lease_seconds <= 0:
            raise ValueError("A claim requires a worker and a positive lease")
        with closing(self._connect()) as connection, connection:
            result = connection.execute(
                """UPDATE invoice_jobs
                   SET state = 'claimed', owner = ?, lease_until = ?, fence = fence + 1
                   WHERE id = ? AND (state = 'queued' OR (state = 'claimed' AND lease_until <= ?))
                   RETURNING fence""",
                (owner, now + lease_seconds, job_id, now),
            ).fetchone()
            return result[0] if result is not None else None

    def start_submission(self, job_id: int, owner: str, fence: int, now: int) -> bool:
        return self._update(
            """UPDATE invoice_jobs SET state = 'submitting'
               WHERE id = ? AND owner = ? AND fence = ? AND state = 'claimed' AND lease_until > ?""",
            (job_id, owner, fence, now),
        )

    def record_extraction(
        self, job_id: int, owner: str, fence: int, now: int, extraction: dict,
        *, request_id: str | None = None, cost_ngn: str | None = None,
    ) -> bool:
        payload = json.dumps(extraction, ensure_ascii=False, allow_nan=False)
        return self._update(
            """UPDATE invoice_jobs
               SET state = 'extracted', extraction_json = ?, request_id = ?, cost_ngn = ?,
                   owner = NULL, lease_until = NULL
               WHERE id = ? AND owner = ? AND fence = ? AND state = 'submitting' AND lease_until > ?""",
            (payload, request_id, cost_ngn, job_id, owner, fence, now),
        )

    def quarantine_submission(self, job_id: int, owner: str, fence: int) -> bool:
        return self._update(
            """UPDATE invoice_jobs
               SET state = 'uncertain', owner = NULL, lease_until = NULL, fence = fence + 1
               WHERE id = ? AND owner = ? AND fence = ? AND state = 'submitting'""",
            (job_id, owner, fence),
        )

    def recover_expired(self, now: int) -> int:
        with closing(self._connect()) as connection, connection:
            return connection.execute(
                """UPDATE invoice_jobs
                   SET state = CASE state WHEN 'claimed' THEN 'queued' ELSE 'uncertain' END,
                       owner = NULL, lease_until = NULL, fence = fence + 1
                   WHERE state IN ('claimed', 'submitting') AND lease_until <= ?""",
                (now,),
            ).rowcount

    def mark_routed(self, job_id: int) -> bool:
        return self._update(
            "UPDATE invoice_jobs SET state = 'routed' WHERE id = ? AND state = 'extracted'",
            (job_id,),
        )

    def import_receipt(self, job_id: int, digest: str, receipt: dict, decision: dict) -> str:
        """Attach verified historical evidence without entering the submission state."""
        request_id = receipt["request_id"]
        evidence = json.dumps({"receipt": receipt, "decision": decision}, sort_keys=True, allow_nan=False)
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT job.state, previous.evidence_json FROM invoice_jobs AS job
                   LEFT JOIN imported_receipts AS previous ON previous.job_id = job.id
                   WHERE job.id = ? AND job.sha256 = ?""",
                (job_id, digest),
            ).fetchone()
            if row is None:
                raise ValueError("Receipt does not match the job")
            state, previous = row
            if previous == evidence:
                return state
            if previous is not None or state != "queued":
                raise ValueError("Job already has processing state or conflicting evidence")
            connection.execute(
                "INSERT INTO imported_receipts VALUES (?, ?, ?)", (job_id, request_id, evidence),
            )
            connection.execute(
                """UPDATE invoice_jobs SET state = 'extracted', extraction_json = ?,
                   request_id = ?, cost_ngn = ? WHERE id = ?""",
                (json.dumps(receipt["extraction"], allow_nan=False), request_id, receipt["cost_ngn"], job_id),
            )
            return "extracted"

    def _update(self, sql: str, parameters: tuple) -> bool:
        with closing(self._connect()) as connection, connection:
            return connection.execute(sql, parameters).rowcount == 1
