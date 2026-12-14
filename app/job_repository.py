"""SQLite processing claims and recovery for a single-instance worker."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app.execution_events import LABELS, SCAN_RECHECK_SQL, SCHEMA as EVENT_SCHEMA, TRIGGER, insert as insert_event, source_execution, stamp
from app.invoice_policy import add_business_duplicate, invoice_identity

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
CREATE TABLE IF NOT EXISTS administrator_drive_originals (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    document BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS document_sightings (
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    PRIMARY KEY (source, external_id, revision)
);
CREATE TABLE IF NOT EXISTS portal_documents (
    document_id TEXT PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    filename TEXT NOT NULL,
    document BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS portal_processing_modes (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    mode TEXT NOT NULL CHECK(mode IN ('direct','batch'))
);
CREATE TABLE IF NOT EXISTS reviewer_originals (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id)
);
INSERT OR IGNORE INTO document_sightings (source, external_id, revision, job_id)
SELECT 'drive', file_id, revision, job_id FROM drive_sightings;
CREATE TABLE IF NOT EXISTS invoice_identity (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    supplier TEXT NOT NULL,
    invoice_number TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS invoice_identity_match ON invoice_identity (supplier, invoice_number);
CREATE TABLE IF NOT EXISTS processing_outcomes (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    outcome_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_transitions (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    previous_state TEXT,
    next_state TEXT NOT NULL,
    fence INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TRIGGER IF NOT EXISTS audit_job_creation AFTER INSERT ON invoice_jobs
BEGIN
    INSERT INTO job_transitions (job_id, next_state, fence) VALUES (NEW.id, NEW.state, NEW.fence);
END;
CREATE TRIGGER IF NOT EXISTS audit_job_transition AFTER UPDATE OF state, fence ON invoice_jobs
WHEN OLD.state != NEW.state OR OLD.fence != NEW.fence
BEGIN
    INSERT INTO job_transitions (job_id, previous_state, next_state, fence)
    VALUES (NEW.id, OLD.state, NEW.state, NEW.fence);
END;
CREATE TABLE IF NOT EXISTS imported_receipts (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    request_id TEXT NOT NULL UNIQUE,
    evidence_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_work (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    file_id TEXT NOT NULL,
    name TEXT NOT NULL,
    outcome_json TEXT
);
CREATE TABLE IF NOT EXISTS demo_events (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    file_id TEXT NOT NULL,
    event TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(job_id, file_id, event)
);
CREATE TABLE IF NOT EXISTS job_deferrals (
    job_id INTEGER PRIMARY KEY REFERENCES invoice_jobs(id),
    code TEXT NOT NULL,
    scope TEXT NOT NULL,
    reason TEXT NOT NULL,
    deferred_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS extraction_supplements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    workspace TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    kind TEXT NOT NULL,
    source TEXT NOT NULL,
    page INTEGER,
    supporting_text TEXT NOT NULL,
    verification_method TEXT NOT NULL,
    correction_version INTEGER NOT NULL DEFAULT 1,
    payload_json TEXT NOT NULL,
    recorded_at INTEGER NOT NULL,
    UNIQUE(job_id, kind, sha256, correction_version)
);
CREATE INDEX IF NOT EXISTS extraction_supplements_job ON extraction_supplements(job_id, id);
CREATE TABLE IF NOT EXISTS revalidation_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES invoice_jobs(id),
    workspace TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    validation_version INTEGER NOT NULL,
    revalidated_at INTEGER NOT NULL,
    previous_decision_json TEXT NOT NULL,
    new_decision_json TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    supplement_id INTEGER REFERENCES extraction_supplements(id),
    idempotency_key TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS revalidation_history_job ON revalidation_history(job_id, id);
"""


class InvoiceJobRepository:
    """Store job transitions without holding transactions across remote calls."""

    def __init__(self, path: Path):
        self.path = path
        with closing(self._connect()) as connection:
            if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("SQLite job repository requires WAL mode")
            connection.executescript(SCHEMA + EVENT_SCHEMA)
            with connection:
                for job_id, extraction in connection.execute(
                    """SELECT j.id,j.extraction_json FROM invoice_jobs j
                       JOIN imported_receipts r ON r.job_id=j.id
                       LEFT JOIN invoice_identity i ON i.job_id=j.id WHERE i.job_id IS NULL"""
                ):
                    identity = invoice_identity(json.loads(extraction))
                    if identity:
                        connection.execute("INSERT OR IGNORE INTO invoice_identity VALUES (?,?,?)",
                                           (job_id, *identity))

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.execute("PRAGMA busy_timeout=30000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def record_deferral(self, job_id: int, *, code: str, scope: str, reason: str, now: int,
                        mode: str = "direct", trace_code: str | None = None) -> bool:
        """Persist the latest deferral reason without emitting repeated identical events."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT state FROM invoice_jobs WHERE id=?", (job_id,)).fetchone()
            if state is None or state[0] != "queued":
                return False
            existing = db.execute(
                "SELECT code,scope,reason FROM job_deferrals WHERE job_id=?", (job_id,),
            ).fetchone()
            if existing == (code, scope, reason):
                return False
            db.execute(
                """INSERT INTO job_deferrals (job_id,code,scope,reason,deferred_at,updated_at)
                   VALUES (?,?,?,?,?,?)
                   ON CONFLICT(job_id) DO UPDATE SET code=excluded.code, scope=excluded.scope,
                       reason=excluded.reason, updated_at=excluded.updated_at""",
                (job_id, code, scope, reason, int(now), int(now)),
            )
            insert_event(
                db, f"deferred:{job_id}:{code}", "deferred", job=job_id, status="queued",
                code=trace_code or code, metadata={"mode": mode}, once=False,
            )
            return True

    def clear_deferral(self, job_id: int) -> None:
        self._update("DELETE FROM job_deferrals WHERE job_id=?", (job_id,))

    def deferral(self, job_id: int) -> dict | None:
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                """SELECT d.job_id,d.code,d.scope,d.reason,d.deferred_at,d.updated_at
                   FROM job_deferrals d JOIN invoice_jobs j ON j.id=d.job_id
                   WHERE d.job_id=? AND j.state='queued'""",
                (job_id,),
            ).fetchone()
            return dict(row) if row else None

    def deferred_jobs(self) -> list[dict]:
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                """SELECT d.job_id,d.code,d.scope,d.reason,d.deferred_at,d.updated_at
                   FROM job_deferrals d JOIN invoice_jobs j ON j.id=d.job_id
                   WHERE j.state='queued' ORDER BY d.deferred_at ASC, d.job_id ASC"""
            )]

    def trace(self, execution, stage, **event):
        with closing(self._connect()) as db, db:
            insert_event(db, execution, stage, **event)

    def trace_bind(self, execution, job):
        self._update("UPDATE execution_events SET job=? WHERE execution=? AND job IS NULL", (job, execution))

    def trace_list(self):
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT execution, job, document FROM (
                                 SELECT execution,MAX(job) AS job,MAX(document) AS document,MAX(id) AS seen
                                 FROM execution_events WHERE job IS NULL OR source IN ('drive','gmail')
                                 GROUP BY execution
                                 UNION ALL
                                 SELECT 'job:' || job_id,job_id,NULL,0 FROM imported_receipts
                                 ) ORDER BY seen DESC LIMIT 30""")
            return [{"execution": row[0], "job": row[1], "document": row[2]} for row in rows]

    def events(self, *, job=None, execution=None, after=0):
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("""WITH anchors AS (
                                    SELECT job,MIN(id) AS first_id FROM execution_events
                                    WHERE job IS NOT NULL AND (execution=? OR json_extract(metadata,'$.trigger_id')=?)
                                    GROUP BY job
                                ), terminals AS (
                                    SELECT e.job,MIN(e.id) AS terminal_id FROM execution_events e
                                    JOIN anchors a ON a.job=e.job AND e.id>=a.first_id
                                    WHERE e.stage IN ('completed','failure','batch_partial','batch_failed')
                                    GROUP BY e.job
                                )
                                SELECT e.id,e.execution,e.job,e.document,e.source,e.stage,e.status,e.started_ms,
                                       e.completed_ms,e.duration_ms,e.code,e.metadata FROM execution_events e
                                WHERE e.id>? AND (
                                    (? IS NOT NULL AND e.job=?) OR e.execution=?
                                    OR json_extract(e.metadata,'$.trigger_id')=?
                                    OR (?=1 AND EXISTS (
                                        SELECT 1 FROM anchors a LEFT JOIN terminals t ON t.job=a.job
                                        WHERE e.job=a.job AND e.id>=a.first_id
                                          AND (t.terminal_id IS NULL OR e.id<=t.terminal_id)
                                    ))
                                ) ORDER BY e.id LIMIT 200""",
                              (execution, execution, after, job, job, execution, execution,
                               int(bool(execution and execution.startswith("op:")))))
            return [{**dict(row), "metadata": json.loads(row["metadata"]), "summary": LABELS[row["stage"]]}
                    for row in rows]

    def operation_job_ids(self, execution):
        """Return workspace-local jobs sighted during the named operation."""
        with closing(self._connect()) as db:
            return [row[0] for row in db.execute(
                """SELECT DISTINCT job FROM execution_events
                   WHERE job IS NOT NULL AND (execution=? OR json_extract(metadata,'$.trigger_id')=?)
                   ORDER BY job""", (execution, execution),
            )]

    def trace_summary(self, job):
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("""SELECT j.state,j.extraction_json,COALESCE(p.outcome_json,r.evidence_json)
                               AS outcome,COALESCE(m.mode,'direct') AS mode
                               FROM invoice_jobs j LEFT JOIN processing_outcomes p ON p.job_id=j.id
                               LEFT JOIN imported_receipts r ON r.job_id=j.id
                               LEFT JOIN portal_processing_modes m ON m.job_id=j.id WHERE j.id=?""",(job,)).fetchone()
            if row is None:
                return None
            sources = [row[0] for row in db.execute(
                "SELECT DISTINCT source FROM document_sightings WHERE job_id=? ORDER BY source", (job,))]
            duplicates, rechecks = db.execute(
                f"""SELECT COUNT(*) - COUNT(CASE WHEN {SCAN_RECHECK_SQL} THEN 1 END),
                           COUNT(CASE WHEN {SCAN_RECHECK_SQL} THEN 1 END)
                    FROM execution_events e WHERE job=? AND stage='duplicate'""", (job,),
            ).fetchone()
            return {**dict(row), "sources": sources, "duplicate_events": duplicates, "scan_rechecks": rechecks}

    def job_for_digest(self, digest):
        with closing(self._connect()) as db:
            row = db.execute("SELECT id FROM invoice_jobs WHERE sha256=?", (digest,)).fetchone()
            return row[0] if row else None

    def drive_reference(self, job):
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT file_id FROM drive_sightings WHERE job_id=? ORDER BY rowid LIMIT 1", (job,),
            ).fetchone()
            return row[0] if row else None

    def terminal_drive_sightings(self) -> dict[tuple[str, str], dict]:
        """Return unchanged Drive (file_id, revision) sightings already linked to a terminal routed job.

        Excludes any file_id currently bound to a non-routed job so unresolved routing failures,
        queued items, or retryable operations in 01_Incoming are never short-circuited.
        """
        with closing(self._connect()) as db:
            rows = db.execute(
                """SELECT s.file_id, s.revision, j.id, j.sha256, j.state, w.file_id AS bound_file_id
                   FROM drive_sightings s
                   JOIN invoice_jobs j ON j.id = s.job_id
                   LEFT JOIN demo_work w ON w.job_id = j.id
                   WHERE j.state = 'routed'"""
            ).fetchall()
        result: dict[tuple[str, str], dict] = {}
        for file_id, revision, job_id, sha256, state, bound_file_id in rows:
            result[(file_id, revision)] = {
                "job_id": job_id,
                "sha256": sha256,
                "state": state,
                "bound_file_id": bound_file_id,
            }
        return result

    def record_drive_checksum(self, file_id: str, revision: str, md5_checksum: str | None) -> None:
        """Persist optional Drive md5Checksum metadata for a sighting to guard against content drift."""
        if not md5_checksum or not isinstance(md5_checksum, str):
            return
        with closing(self._connect()) as db, db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS drive_sighting_checksums (
                       file_id TEXT NOT NULL,
                       revision TEXT NOT NULL,
                       md5_checksum TEXT NOT NULL,
                       PRIMARY KEY (file_id, revision)
                   )"""
            )
            db.execute(
                "INSERT OR REPLACE INTO drive_sighting_checksums VALUES (?,?,?)",
                (file_id, revision, md5_checksum),
            )

    def drive_sighting_checksums(self) -> dict[tuple[str, str], str]:
        with closing(self._connect()) as db:
            has_table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='drive_sighting_checksums'"
            ).fetchone()
            if not has_table:
                return {}
            return {
                (r[0], r[1]): r[2]
                for r in db.execute("SELECT file_id, revision, md5_checksum FROM drive_sighting_checksums")
            }

    def first_source(self, job):
        with closing(self._connect()) as db:
            row = db.execute("SELECT source FROM document_sightings WHERE job_id=? ORDER BY rowid LIMIT 1",
                             (job,)).fetchone()
            return row[0] if row else None

    def discover(self, file_id: str, revision: str, document: bytes, *, transfer=False) -> int:
        return self.register_document("drive", file_id, revision, document, transfer=transfer)[0]

    def register_document(self, source: str, external_id: str, revision: str, document: bytes,
                          *, filename: str | None = None, mode: str = "direct", transfer=False) -> tuple[int, bool]:
        if source not in {"drive", "gmail", "portal"} or not external_id.strip() or not revision.strip():
            raise ValueError("Document source, identifier and revision are required")
        started = stamp()
        digest = hashlib.sha256(document).hexdigest()
        hash_duration = stamp() - started
        trace_id = source_execution(source, external_id)
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                """SELECT job.id, job.sha256 FROM document_sightings AS sighting
                   JOIN invoice_jobs AS job ON job.id = sighting.job_id
                   WHERE sighting.source = ? AND sighting.external_id = ? AND sighting.revision = ?""",
                (source, external_id, revision),
            ).fetchone()
            if existing is not None:
                job_id, previous_digest = existing
                if previous_digest != digest:
                    raise ValueError("Source revision already refers to different content")
                context = TRIGGER.get() or {}
                observed = context.get("trigger_id") and connection.execute(
                    """SELECT 1 FROM execution_events WHERE document=? AND stage='fingerprint'
                       AND json_extract(metadata,'$.trigger_id')=? LIMIT 1""",
                    (trace_id, context["trigger_id"]),
                ).fetchone()
                if not transfer and source != "portal" and context.get("trigger_id") and not observed:
                    sighting = source_execution(source, f"{external_id}:{context['trigger_id']}")
                    insert_event(connection, sighting, "fingerprint", job=job_id, document=trace_id,
                                 source=source, started=started, duration=hash_duration, once=True)
                    insert_event(connection, sighting, "duplicate", job=job_id, document=trace_id,
                                 source=source, status="skipped", code="DUPLICATE_CONTENT", once=True)
                return job_id, False
            created = connection.execute(
                "INSERT INTO invoice_jobs (sha256) VALUES (?) ON CONFLICT(sha256) DO NOTHING",
                (digest,),
            ).rowcount == 1
            if transfer and created:
                raise ValueError("A Drive transfer requires an existing canonical invoice")
            job_id, = connection.execute(
                "SELECT id FROM invoice_jobs WHERE sha256 = ?", (digest,),
            ).fetchone()
            known_source = connection.execute(
                """SELECT 1 FROM document_sightings
                   WHERE source = ? AND external_id = ? AND job_id = ?""", (source, external_id, job_id),
            ).fetchone()
            connection.execute(
                "INSERT INTO document_sightings VALUES (?, ?, ?, ?)",
                (source, external_id, revision, job_id),
            )
            if source == "drive":
                connection.execute("INSERT INTO drive_sightings VALUES (?, ?, ?)",
                                   (external_id, revision, job_id))
            if source == "portal" and filename is not None:
                original = connection.execute("SELECT 1 FROM reviewer_originals WHERE job_id=?",
                                              (job_id,)).fetchone()
                connection.execute(
                    "INSERT INTO portal_documents (document_id,job_id,filename,document) VALUES (?,?,?,?)",
                    (external_id, job_id, filename, b"" if original else document),
                )
                connection.execute("INSERT OR IGNORE INTO portal_processing_modes VALUES (?,?)", (job_id, mode))
            connection.execute("UPDATE execution_events SET job=? WHERE execution=? AND job IS NULL",
                               (job_id, trace_id))
            insert_event(connection, trace_id, "fingerprint", job=job_id, document=trace_id,
                         source=source, started=started, duration=hash_duration, once=True)
            if source == "portal" and filename is not None:
                insert_event(connection, trace_id, "stored", job=job_id, document=trace_id,
                             source=source, once=True)
            if created:
                insert_event(connection, trace_id, "queue", job=job_id, document=trace_id,
                             source=source, status="queued", once=True)
            if transfer and not known_source:
                insert_event(connection, trace_id, "drive_link", job=job_id, document=trace_id,
                             source=source, metadata={"internal_transfer": True}, once=True)
            elif not created and not known_source:
                insert_event(connection, trace_id, "duplicate", job=job_id, document=trace_id,
                             source=source, status="skipped", code="DUPLICATE_CONTENT", once=True)
                connection.execute(
                    """INSERT OR IGNORE INTO demo_events (job_id,file_id,event)
                       VALUES (?,?,'DUPLICATE_CONTENT')""", (job_id, f"{source}:{external_id}"),
                )
            return job_id, created

    def portal_documents(self) -> list[dict]:
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                """SELECT d.document_id,d.filename,d.created_at,j.id AS job_id,j.state,
                          j.sha256,j.request_id,j.cost_ngn,p.outcome_json,COALESCE(m.mode,'direct') AS mode,
                          (SELECT MIN(created_at) FROM portal_documents WHERE job_id=j.id) AS first_received
                   FROM portal_documents d JOIN invoice_jobs j ON j.id=d.job_id
                   LEFT JOIN processing_outcomes p ON p.job_id=j.id
                   LEFT JOIN portal_processing_modes m ON m.job_id=j.id ORDER BY d.rowid DESC"""
            )]

    def administrator_drive_documents(self) -> list[dict]:
        """Read-only canonical dashboard rows backed by a Drive sighting."""
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                """SELECT 'drive-job:' || j.id AS document_id,
                          COALESCE(w.name,'Drive invoice #' || j.id) AS filename,j.id AS job_id,
                          j.state,j.request_id,j.cost_ngn,COALESCE(m.mode,'direct') AS mode,
                          (SELECT datetime(MIN(started_ms) / 1000, 'unixepoch')
                           FROM execution_events WHERE job=j.id) AS created_at,
                          EXISTS (SELECT 1 FROM administrator_drive_originals a WHERE a.job_id=j.id)
                              AS original_available,
                          COALESCE(p.outcome_json,r.evidence_json) AS outcome_json,
                          (SELECT source FROM document_sightings s WHERE s.job_id=j.id ORDER BY rowid LIMIT 1)
                              AS source
                   FROM invoice_jobs j
                   LEFT JOIN demo_work w ON w.job_id=j.id
                   LEFT JOIN portal_processing_modes m ON m.job_id=j.id
                   LEFT JOIN processing_outcomes p ON p.job_id=j.id
                   LEFT JOIN imported_receipts r ON r.job_id=j.id
                   WHERE EXISTS (SELECT 1 FROM drive_sightings s WHERE s.job_id=j.id)
                   ORDER BY j.id DESC"""
            )
            return [dict(row) for row in rows]

    def save_administrator_drive_original(self, job: int, document: bytes) -> None:
        digest = hashlib.sha256(document).hexdigest()
        with closing(self._connect()) as db, db:
            row = db.execute(
                """SELECT 1 FROM invoice_jobs j WHERE id=? AND sha256=?
                   AND EXISTS (SELECT 1 FROM drive_sightings s WHERE s.job_id=j.id)""",
                (job, digest),
            ).fetchone()
            if not row:
                raise ValueError("Administrator Drive original does not match its canonical job")
            db.execute("INSERT OR IGNORE INTO administrator_drive_originals VALUES (?,?)", (job, document))

    def administrator_drive_original(self, document_id: str) -> bytes | None:
        with closing(self._connect()) as db:
            row = db.execute(
                """SELECT a.document,j.sha256 FROM administrator_drive_originals a
                   JOIN invoice_jobs j ON j.id=a.job_id
                   WHERE 'drive-job:' || j.id=? OR EXISTS (
                       SELECT 1 FROM portal_documents d WHERE d.job_id=j.id AND d.document_id=?)""",
                (document_id, document_id),
            ).fetchone()
        if row and hashlib.sha256(row[0]).hexdigest() == row[1]:
            return row[0]
        return None

    def portal_pdf(self, document_id: str) -> bytes | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT document FROM portal_documents WHERE document_id=?",
                             (document_id,)).fetchone()
        return row[0] if row and row[0] else None

    def original_pdf_bytes(self, job_id: int) -> bytes | None:
        """Return SHA-256-verified original PDF bytes for one job when stored locally."""
        with closing(self._connect()) as db:
            row = db.execute("SELECT sha256 FROM invoice_jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                return None
            expected = row[0]
            admin = db.execute(
                "SELECT document FROM administrator_drive_originals WHERE job_id=?", (job_id,),
            ).fetchone()
            if admin and admin[0] and hashlib.sha256(admin[0]).hexdigest() == expected:
                return admin[0]
            portal = db.execute(
                "SELECT document FROM portal_documents WHERE job_id=? AND length(document)>0 ORDER BY rowid ASC LIMIT 1",
                (job_id,),
            ).fetchone()
            if portal and portal[0] and hashlib.sha256(portal[0]).hexdigest() == expected:
                return portal[0]
        return None

    def save_supplement(
        self,
        *,
        job_id: int,
        workspace: str,
        sha256: str,
        kind: str,
        source: str,
        page: int | None,
        supporting_text: str,
        verification_method: str,
        payload: dict,
        recorded_at: int,
        correction_version: int = 1,
    ) -> tuple[int, bool]:
        """Idempotently record a hash-bound, evidence-backed supplement without altering extraction_json."""
        if not workspace.strip() or not kind.strip() or not source.strip() or not supporting_text.strip():
            raise ValueError("Supplement workspace, kind, source, and supporting text are required")
        encoded = json.dumps(payload, sort_keys=True, allow_nan=False)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            job_row = db.execute("SELECT sha256 FROM invoice_jobs WHERE id=?", (job_id,)).fetchone()
            if job_row is None:
                raise ValueError(f"Canonical job #{job_id} does not exist")
            if job_row[0] != sha256:
                raise ValueError("Supplement document hash does not match the canonical invoice job")
            existing = db.execute(
                """SELECT id, workspace, source, payload_json FROM extraction_supplements
                   WHERE job_id=? AND kind=? AND sha256=? AND correction_version=?""",
                (job_id, kind, sha256, correction_version),
            ).fetchone()
            if existing is not None:
                if existing[1] != workspace or existing[2] != source or existing[3] != encoded:
                    raise ValueError("Conflicting supplement already recorded for this job and version")
                return existing[0], False
            cursor = db.execute(
                """INSERT INTO extraction_supplements
                   (job_id, workspace, sha256, kind, source, page, supporting_text,
                    verification_method, correction_version, payload_json, recorded_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (job_id, workspace, sha256, kind, source, page, supporting_text,
                 verification_method, correction_version, encoded, int(recorded_at)),
            )
            return int(cursor.lastrowid), True

    def latest_discount_supplement(self, job_id: int) -> dict | None:
        return self._latest_supplement_by_kind(job_id, "discount")

    def latest_v3_supplement(self, job_id: int) -> dict | None:
        return self._latest_supplement_by_kind(job_id, "v3_evidence")

    def merged_evidence_supplement(self, job_id: int) -> dict | None:
        """Merge latest hash-verified discount and v3_evidence supplements for read/validation paths."""
        disc = self.latest_discount_supplement(job_id)
        v3 = self.latest_v3_supplement(job_id)
        if disc is None and v3 is None:
            return None
        if disc is not None and v3 is None:
            return disc
        if v3 is not None and disc is None:
            return v3
        merged = dict(disc)
        for key in (
            "tax_components", "tax_status", "purchase_order_number", "payment_reference",
            "document_classification_evidence", "date_disambiguation",
        ):
            if key in v3 and v3[key] is not None:
                merged[key] = v3[key]
        for key in ("sha256", "source", "page", "verification_method", "correction_version", "recorded_at"):
            if key in v3 and v3[key] is not None:
                merged[key] = v3[key]
        merged["supporting_text"] = f"{disc['supporting_text']} | {v3['supporting_text']}"[:480]
        merged["sources"] = ["discount", "v3_evidence"]
        merged["integrity_error"] = bool(disc.get("integrity_error") or v3.get("integrity_error"))
        return merged

    def latest_payment_restriction_evidence(self, job_id: int) -> dict | None:
        return self._latest_supplement_by_kind(job_id, "payment_restriction")

    def _latest_supplement_by_kind(self, job_id: int, kind: str) -> dict | None:
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='extraction_supplements'"
            ).fetchone()
            if not exists:
                return None
            row = db.execute(
                """SELECT s.id, s.job_id, s.workspace, s.sha256, s.kind, s.source, s.page,
                          s.supporting_text, s.verification_method, s.correction_version,
                          s.payload_json, s.recorded_at
                   FROM extraction_supplements s
                   JOIN invoice_jobs j ON j.id = s.job_id AND j.sha256 = s.sha256
                   WHERE s.job_id=? AND s.kind=?
                   ORDER BY s.correction_version DESC, s.id DESC LIMIT 1""",
                (job_id, kind),
            ).fetchone()
            if row is None:
                return None
            try:
                payload = json.loads(row["payload_json"])
            except (TypeError, ValueError):
                payload = {}
                payload_invalid = True
            else:
                payload_invalid = False
            return {
                "id": row["id"],
                "job_id": row["job_id"],
                "workspace": row["workspace"],
                "sha256": row["sha256"],
                "kind": row["kind"],
                "source": row["source"],
                "page": row["page"],
                "supporting_text": row["supporting_text"],
                "verification_method": row["verification_method"],
                "correction_version": row["correction_version"],
                "recorded_at": row["recorded_at"],
                "integrity_error": payload_invalid,
                **payload,
            }

    def revalidation_history(self, job_id: int) -> list[dict]:
        with closing(self._connect()) as db:
            db.row_factory = sqlite3.Row
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='revalidation_history'"
            ).fetchone()
            if not exists:
                return []
            rows = db.execute(
                """SELECT id, job_id, workspace, sha256, validation_version, revalidated_at,
                          previous_decision_json, new_decision_json, evidence_json,
                          supplement_id, idempotency_key
                   FROM revalidation_history WHERE job_id=? ORDER BY id ASC""",
                (job_id,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "job_id": r["job_id"],
                    "workspace": r["workspace"],
                    "sha256": r["sha256"],
                    "validation_version": r["validation_version"],
                    "revalidated_at": r["revalidated_at"],
                    "previous_decision": json.loads(r["previous_decision_json"]),
                    "new_decision": json.loads(r["new_decision_json"]),
                    "evidence": json.loads(r["evidence_json"]),
                    "supplement_id": r["supplement_id"],
                    "idempotency_key": r["idempotency_key"],
                }
                for r in rows
            ]

    def apply_revalidation(
        self,
        *,
        job_id: int,
        workspace: str,
        expected_sha256: str,
        expected_extraction_sha256: str,
        expected_outcome_digest: str,
        validation_version: int,
        revalidated_at: int,
        new_decision: dict,
        evidence: dict,
        idempotency_key: str,
        supplement_id: int | None = None,
    ) -> tuple[int, bool]:
        """Atomically record a versioned historical revalidation while preserving original evidence.

        Never modifies invoice_jobs.extraction_json, original provider receipt, original
        processing timestamps, job_transitions, duplicate history, or original_decision.
        Protects document, exact extraction payload, and outcome with transaction-bound CAS.
        """
        new_dec_json = json.dumps(new_decision, sort_keys=True, allow_nan=False)
        evidence_json = json.dumps(evidence, sort_keys=True, allow_nan=False)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            job_row = db.execute(
                "SELECT sha256, state, extraction_json FROM invoice_jobs WHERE id=?", (job_id,),
            ).fetchone()
            if job_row is None:
                raise ValueError(f"Canonical job #{job_id} not found")
            if job_row[0] != expected_sha256:
                raise ValueError(f"Job #{job_id} content hash changed concurrently")
            if job_row[2] is None:
                raise ValueError(f"Job #{job_id} has no retained extraction payload")
            actual_extraction_sha256 = hashlib.sha256(job_row[2].encode("utf-8")).hexdigest()
            if actual_extraction_sha256 != expected_extraction_sha256:
                raise ValueError(f"Job #{job_id} extraction payload changed concurrently; re-run dry-run")
            if int(validation_version) >= 3:
                prior_v = db.execute(
                    "SELECT evidence_json FROM revalidation_history WHERE job_id=? AND validation_version=?",
                    (job_id, int(validation_version)),
                ).fetchall()
                for history_row in prior_v:
                    try:
                        prior_extraction_sha256 = json.loads(history_row[0]).get("extraction_sha256")
                    except (TypeError, ValueError):
                        prior_extraction_sha256 = None
                    if prior_extraction_sha256 != expected_extraction_sha256:
                        raise ValueError(f"Job #{job_id} original extraction differs from its prior V{validation_version} record")

            existing_rev = db.execute(
                "SELECT id FROM revalidation_history WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing_rev is not None:
                return int(existing_rev[0]), False

            out_row = db.execute(
                "SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (job_id,),
            ).fetchone()
            if out_row is None:
                raise ValueError(f"Job #{job_id} has no processing outcome to revalidate")
            current_raw = out_row[0]
            if hashlib.sha256(current_raw.encode("utf-8")).hexdigest() != expected_outcome_digest:
                raise ValueError(f"Job #{job_id} outcome was modified concurrently; re-run dry-run")
            outcome = json.loads(current_raw)
            if outcome.get("retention_expired"):
                raise ValueError(f"Job #{job_id} is retention-expired and cannot be revalidated")

            previous_decision = outcome.get("decision") or {}
            prev_dec_json = json.dumps(previous_decision, sort_keys=True, allow_nan=False)
            cursor = db.execute(
                """INSERT INTO revalidation_history
                   (job_id, workspace, sha256, validation_version, revalidated_at,
                    previous_decision_json, new_decision_json, evidence_json,
                    supplement_id, idempotency_key)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (job_id, workspace, expected_sha256, int(validation_version), int(revalidated_at),
                 prev_dec_json, new_dec_json, evidence_json, supplement_id, idempotency_key),
            )
            history_id = int(cursor.lastrowid)

            # Preserve immutable original_decision on first revalidation; never alter receipt or completed_at.
            updated_outcome = dict(outcome)
            if "original_decision" not in updated_outcome:
                updated_outcome["original_decision"] = previous_decision
            updated_outcome["decision"] = new_decision
            updated_outcome["revalidation"] = {
                "history_id": history_id,
                "validation_version": int(validation_version),
                "revalidated_at": int(revalidated_at),
                "supplement_id": supplement_id,
                "idempotency_key": idempotency_key,
            }
            db.execute(
                "UPDATE processing_outcomes SET outcome_json=? WHERE job_id=?",
                (json.dumps(updated_outcome, allow_nan=False), job_id),
            )
            insert_event(
                db, f"revalidation:{job_id}:{idempotency_key[:16]}", "revalidated",
                job=job_id, source="shared", status="completed",
                started=int(revalidated_at) * 1000, duration=0,
                metadata={"destination": new_decision.get("folder")}, once=True,
            )
            return history_id, True

    def apply_workspace_revalidation_plan(
        self,
        items: list[dict],
        *,
        revalidated_at: int,
    ) -> dict:
        """Apply all approved revalidation items for one workspace SQLite database in ONE BEGIN IMMEDIATE transaction.

        Guarantees full intra-database atomicity: if any item fails SHA-256, retention, supplement,
        or outcome-digest compare-and-swap validation, the entire workspace transaction rolls back
        with zero partial writes. Already-applied items (matched by idempotency_key) are skipped
        cleanly to support safe idempotent replay and cross-workspace interruption recovery.
        """
        applied = 0
        already_current = 0
        supplements_recorded = 0
        applied_jobs: list[int] = []
        skipped_current_jobs: list[int] = []

        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for item in items:
                job_id = int(item["job_id"])
                workspace = str(item["workspace"])
                expected_sha256 = str(item["expected_sha256"])
                expected_extraction_sha256 = str(item["expected_extraction_sha256"])
                expected_outcome_digest = str(item["expected_outcome_digest"])
                validation_version = int(item["validation_version"])
                new_decision = item["new_decision"]
                evidence = item["evidence"]
                idempotency_key = str(item["idempotency_key"])
                supplement = item.get("supplement")

                job_row = db.execute(
                    "SELECT sha256, state, extraction_json FROM invoice_jobs WHERE id=?",
                    (job_id,),
                ).fetchone()
                if job_row is None:
                    raise ValueError(f"Canonical job #{job_id} not found")
                if job_row[0] != expected_sha256:
                    raise ValueError(f"Job #{job_id} content hash changed concurrently")
                if job_row[2] is None:
                    raise ValueError(f"Job #{job_id} has no retained extraction payload")
                actual_extraction_sha256 = hashlib.sha256(job_row[2].encode("utf-8")).hexdigest()
                if actual_extraction_sha256 != expected_extraction_sha256:
                    raise ValueError(f"Job #{job_id} extraction payload changed concurrently; re-run dry-run")
                if validation_version >= 3:
                    prior_v = db.execute(
                        "SELECT evidence_json FROM revalidation_history WHERE job_id=? AND validation_version=?",
                        (job_id, validation_version),
                    ).fetchall()
                    for history_row in prior_v:
                        try:
                            prior_extraction_sha256 = json.loads(history_row[0]).get("extraction_sha256")
                        except (TypeError, ValueError):
                            prior_extraction_sha256 = None
                        if prior_extraction_sha256 != expected_extraction_sha256:
                            raise ValueError(
                                f"Job #{job_id} original extraction differs from its prior V{validation_version} record"
                            )

                existing_rev = db.execute(
                    "SELECT id FROM revalidation_history WHERE idempotency_key=?",
                    (idempotency_key,),
                ).fetchone()
                if existing_rev is not None:
                    already_current += 1
                    skipped_current_jobs.append(job_id)
                    continue

                out_row = db.execute(
                    "SELECT outcome_json FROM processing_outcomes WHERE job_id=?",
                    (job_id,),
                ).fetchone()
                if out_row is None:
                    raise ValueError(f"Job #{job_id} has no processing outcome to revalidate")
                current_raw = out_row[0]
                if hashlib.sha256(current_raw.encode("utf-8")).hexdigest() != expected_outcome_digest:
                    raise ValueError(f"Job #{job_id} outcome was modified concurrently; re-run dry-run")
                outcome = json.loads(current_raw)
                if outcome.get("retention_expired"):
                    raise ValueError(f"Job #{job_id} is retention-expired and cannot be revalidated")

                supplement_id = None
                supplements_to_persist = list(item.get("supplements") or [])
                if not supplements_to_persist and supplement is not None:
                    supplements_to_persist = [supplement]
                for supp_item in supplements_to_persist:
                    supp_kind = str(supp_item.get("kind") or "discount")
                    if supp_kind == "discount":
                        supp_payload = {
                            "discounts": supp_item["discounts"],
                            "discount_total": supp_item["discount_total"],
                        }
                    else:
                        supp_payload = {
                            k: supp_item[k] for k in (
                                "tax_components", "tax_status", "purchase_order_number",
                                "payment_reference", "document_classification_evidence",
                                "date_disambiguation",
                            ) if k in supp_item and supp_item[k] is not None
                        }
                    encoded_supp = json.dumps(supp_payload, sort_keys=True, allow_nan=False)
                    corr_ver = int(supp_item.get("correction_version") or 1)
                    existing_supp = db.execute(
                        """SELECT id, workspace, source, payload_json FROM extraction_supplements
                           WHERE job_id=? AND kind=? AND sha256=? AND correction_version=?""",
                        (job_id, supp_kind, expected_sha256, corr_ver),
                    ).fetchone()
                    if existing_supp is not None:
                        if (
                            existing_supp[1] != workspace
                            or existing_supp[2] != supp_item["source"]
                            or existing_supp[3] != encoded_supp
                        ):
                            raise ValueError(f"Conflicting {supp_kind} supplement already exists for job #{job_id}")
                        supplement_id = int(existing_supp[0])
                    else:
                        s_cur = db.execute(
                            """INSERT INTO extraction_supplements
                               (job_id, workspace, sha256, kind, source, page, supporting_text,
                                verification_method, correction_version, payload_json, recorded_at)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                            (
                                job_id,
                                workspace,
                                expected_sha256,
                                supp_kind,
                                supp_item["source"],
                                supp_item.get("page"),
                                supp_item["supporting_text"],
                                supp_item["verification_method"],
                                corr_ver,
                                encoded_supp,
                                int(revalidated_at),
                            ),
                        )
                        supplement_id = int(s_cur.lastrowid)
                        supplements_recorded += 1

                previous_decision = outcome.get("decision") or {}
                prev_dec_json = json.dumps(previous_decision, sort_keys=True, allow_nan=False)
                new_dec_json = json.dumps(new_decision, sort_keys=True, allow_nan=False)
                evidence_json = json.dumps(evidence, sort_keys=True, allow_nan=False)
                cursor = db.execute(
                    """INSERT INTO revalidation_history
                       (job_id, workspace, sha256, validation_version, revalidated_at,
                        previous_decision_json, new_decision_json, evidence_json,
                        supplement_id, idempotency_key)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        job_id,
                        workspace,
                        expected_sha256,
                        validation_version,
                        int(revalidated_at),
                        prev_dec_json,
                        new_dec_json,
                        evidence_json,
                        supplement_id,
                        idempotency_key,
                    ),
                )
                history_id = int(cursor.lastrowid)

                updated_outcome = dict(outcome)
                if "original_decision" not in updated_outcome:
                    updated_outcome["original_decision"] = previous_decision
                updated_outcome["decision"] = new_decision
                updated_outcome["revalidation"] = {
                    "history_id": history_id,
                    "validation_version": validation_version,
                    "revalidated_at": int(revalidated_at),
                    "supplement_id": supplement_id,
                    "idempotency_key": idempotency_key,
                }
                db.execute(
                    "UPDATE processing_outcomes SET outcome_json=? WHERE job_id=?",
                    (json.dumps(updated_outcome, allow_nan=False), job_id),
                )
                insert_event(
                    db,
                    f"revalidation:{job_id}:{idempotency_key[:16]}",
                    "revalidated",
                    job=job_id,
                    source="shared",
                    status="completed",
                    started=int(revalidated_at) * 1000,
                    duration=0,
                    metadata={"destination": new_decision.get("folder")},
                    once=True,
                )
                applied += 1
                applied_jobs.append(job_id)

        return {
            "applied": applied,
            "already_current": already_current,
            "supplements_recorded": supplements_recorded,
            "applied_jobs": applied_jobs,
            "already_current_jobs": skipped_current_jobs,
        }

    def clear_staged_pdf(self, job: int) -> None:
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("INSERT OR IGNORE INTO reviewer_originals VALUES (?)", (job,))
            db.execute("UPDATE portal_documents SET document=X'' WHERE job_id=?", (job,))

    def redact_reviewer_job(self, job: int, *, settled=False) -> None:
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("INSERT OR IGNORE INTO reviewer_originals VALUES (?)", (job,))
            db.execute("UPDATE portal_documents SET document=X'',filename='Expired document' WHERE job_id=?", (job,))
            db.execute("UPDATE invoice_jobs SET extraction_json=NULL WHERE id=?", (job,))
            db.execute("""DELETE FROM processing_outcomes WHERE job_id=?
                          AND json_extract(outcome_json,'$.retention_expired') IS NOT 1""", (job,))
            if settled:
                db.execute("""INSERT INTO processing_outcomes VALUES (?,?)
                              ON CONFLICT(job_id) DO UPDATE SET outcome_json=excluded.outcome_json""",
                           (job, json.dumps({"retention_expired": True})))
            db.execute("DELETE FROM imported_receipts WHERE job_id=?", (job,))
            db.execute("DELETE FROM invoice_identity WHERE job_id=?", (job,))
            db.execute("DELETE FROM execution_events WHERE job=?", (job,))
            db.execute("DELETE FROM job_deferrals WHERE job_id=?", (job,))
            db.execute("DELETE FROM revalidation_history WHERE job_id=?", (job,))
            db.execute("DELETE FROM extraction_supplements WHERE job_id=?", (job,))

    def expire_portal_pdfs(self, cutoff: str) -> int:
        """Non-Drive reviewer retention cleanup enforcing full privacy parity with redact_reviewer_job()."""
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            expired_jobs = [
                row[0] for row in db.execute(
                    """SELECT DISTINCT p.job_id
                       FROM portal_documents p
                       JOIN invoice_jobs j ON j.id = p.job_id
                       WHERE p.created_at<=?
                         AND j.state NOT IN ('claimed','submitting')
                         AND (
                             length(p.document)>0
                             OR j.extraction_json IS NOT NULL
                             OR EXISTS (SELECT 1 FROM extraction_supplements s WHERE s.job_id=p.job_id)
                             OR EXISTS (SELECT 1 FROM revalidation_history r WHERE r.job_id=p.job_id)
                             OR EXISTS (
                                 SELECT 1 FROM processing_outcomes o
                                 WHERE o.job_id=p.job_id
                                   AND json_extract(o.outcome_json,'$.retention_expired') IS NOT 1
                             )
                         )""",
                    (cutoff,),
                ).fetchall()
            ]
            count = db.execute(
                """UPDATE portal_documents SET document=X'', filename='Expired document'
                   WHERE created_at<=? AND length(document)>0
                   AND job_id IN (SELECT id FROM invoice_jobs WHERE state NOT IN ('claimed','submitting'))""",
                (cutoff,),
            ).rowcount

            for job_id in expired_jobs:
                had_outcome = db.execute(
                    """SELECT 1 FROM processing_outcomes WHERE job_id=?
                       AND json_extract(outcome_json,'$.retention_expired') IS NOT 1""",
                    (job_id,),
                ).fetchone() is not None
                db.execute(
                    "UPDATE portal_documents SET document=X'', filename='Expired document' WHERE job_id=?",
                    (job_id,),
                )
                db.execute("UPDATE invoice_jobs SET extraction_json=NULL WHERE id=?", (job_id,))
                db.execute(
                    """DELETE FROM processing_outcomes WHERE job_id=?
                       AND json_extract(outcome_json,'$.retention_expired') IS NOT 1""",
                    (job_id,),
                )
                if had_outcome:
                    db.execute(
                        """INSERT INTO processing_outcomes VALUES (?,?)
                           ON CONFLICT(job_id) DO UPDATE SET outcome_json=excluded.outcome_json""",
                        (job_id, json.dumps({"retention_expired": True})),
                    )
                db.execute("DELETE FROM imported_receipts WHERE job_id=?", (job_id,))
                db.execute("DELETE FROM invoice_identity WHERE job_id=?", (job_id,))
                db.execute("DELETE FROM execution_events WHERE job=?", (job_id,))
                db.execute("DELETE FROM job_deferrals WHERE job_id=?", (job_id,))
                db.execute("DELETE FROM revalidation_history WHERE job_id=?", (job_id,))
                db.execute("DELETE FROM extraction_supplements WHERE job_id=?", (job_id,))

            db.execute("""DELETE FROM execution_events WHERE started_ms<=CAST(strftime('%s',?) AS INTEGER)*1000
                          AND (job IS NULL OR job IN (
                            SELECT p.job_id FROM portal_documents p GROUP BY p.job_id
                            HAVING MAX(length(p.document))=0
                          ))""", (cutoff,))
            return count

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
            if result is not None:
                insert_event(connection, f"job:{job_id}:{result[0]}", "claim", job=job_id, once=True)
                return result[0]
            return None

    def start_submission(self, job_id: int, owner: str, fence: int, now: int,
                         *, digest: str | None = None) -> bool:
        with closing(self._connect()) as db, db:
            updated = db.execute(
                """UPDATE invoice_jobs SET state = 'submitting'
                   WHERE id = ? AND owner = ? AND fence = ? AND state = 'claimed' AND lease_until > ?
                   AND sha256 = COALESCE(?, sha256)""",
                (job_id, owner, fence, now, digest),
            ).rowcount
            if updated:
                db.execute("DELETE FROM job_deferrals WHERE job_id=?", (job_id,))
                db.execute(
                    """INSERT INTO demo_events (job_id,file_id,event)
                       SELECT job_id,file_id,'submission_intent' FROM demo_work WHERE job_id = ?""",
                    (job_id,),
                )
            return updated == 1

    def release_claim(self, job_id: int, owner: str, fence: int) -> bool:
        return self._update(
            """UPDATE invoice_jobs SET state='queued', owner=NULL, lease_until=NULL
               WHERE id=? AND owner=? AND fence=? AND state='claimed'""",
            (job_id, owner, fence),
        )

    def cancel_unsent_batch_item(self, job_id: int, owner: str, fence: int) -> bool:
        """Release a batch item when the assembling worker knows no POST was made."""
        return self._update(
            """UPDATE invoice_jobs SET state='queued', owner=NULL, lease_until=NULL, fence=fence+1
               WHERE id=? AND owner=? AND fence=? AND state IN ('claimed','submitting')""",
            (job_id, owner, fence),
        )

    def bind_demo_file(self, job_id: int, file_id: str, name: str, *, mode=None) -> bool:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """INSERT OR IGNORE INTO demo_work (job_id, file_id, name)
                   SELECT id, ?, ? FROM invoice_jobs WHERE id = ? AND state = 'queued'""",
                (file_id, name, job_id),
            )
            bound = db.execute(
                "SELECT file_id FROM demo_work WHERE job_id = ?", (job_id,),
            ).fetchone() == (file_id,)
            if bound and mode:
                db.execute("INSERT OR IGNORE INTO portal_processing_modes VALUES (?,?)", (job_id, mode))
            return bound

    def demo_event(self, job_id: int, file_id: str, event: str) -> None:
        self._update("INSERT OR IGNORE INTO demo_events (job_id,file_id,event) VALUES (?,?,?)",
                     (job_id, file_id, event))

    def demo_snapshot(self) -> dict:
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            db.row_factory = sqlite3.Row
            jobs = [dict(row) for row in db.execute(
                """SELECT j.id, j.sha256, j.state, j.cost_ngn, j.request_id,
                          w.file_id, w.name, COALESCE(p.outcome_json,w.outcome_json) AS outcome_json,
                          r.evidence_json, COALESCE(m.mode, 'direct') AS mode
                   FROM invoice_jobs j LEFT JOIN demo_work w ON w.job_id=j.id
                   LEFT JOIN imported_receipts r ON r.job_id=j.id
                   LEFT JOIN portal_processing_modes m ON m.job_id=j.id
                   LEFT JOIN processing_outcomes p ON p.job_id=j.id ORDER BY j.id""")]
            events = [dict(row) for row in db.execute("SELECT * FROM demo_events ORDER BY id DESC")]
        return {"jobs": jobs, "events": events}

    def record_extraction(
        self, job_id: int, owner: str, fence: int, now: int, extraction: dict,
        *, request_id: str | None = None, cost_ngn: str | None = None, outcome: dict | None = None,
        identity: tuple[str, str] | None = None,
    ) -> bool:
        payload = json.dumps(extraction, ensure_ascii=False, allow_nan=False)
        with closing(self._connect()) as db, db:
            updated = db.execute(
                """UPDATE invoice_jobs
                   SET state = 'extracted', extraction_json = ?, request_id = ?, cost_ngn = ?,
                       owner = NULL, lease_until = NULL
                   WHERE id = ? AND owner = ? AND fence = ? AND state = 'submitting' AND lease_until > ?""",
                (payload, request_id, cost_ngn, job_id, owner, fence, now),
            ).rowcount
            if updated:
                db.execute("DELETE FROM job_deferrals WHERE job_id=?", (job_id,))
            if updated and outcome is not None:
                if identity:
                    matches = db.execute(
                        "SELECT job_id FROM invoice_identity WHERE supplier=? AND invoice_number=? ORDER BY job_id",
                        identity,
                    ).fetchall()
                    db.execute("INSERT INTO invoice_identity VALUES (?,?,?)", (job_id, *identity))
                    if matches:
                        outcome = {**outcome, "decision": add_business_duplicate(
                            outcome["decision"], [row[0] for row in matches],
                        )}
                db.execute("INSERT INTO processing_outcomes VALUES (?,?)",
                           (job_id, json.dumps(outcome, allow_nan=False)))
                execution = f"job:{job_id}:{fence}"
                decision = outcome["decision"]
                insert_event(db, execution, "business_duplicate", job=job_id,
                             code="DUPLICATE_INVOICE_NUMBER" if decision.get("matching_jobs") else None,
                             status="completed" if identity else "skipped", once=True)
                insert_event(db, execution, "decision", job=job_id,
                             metadata={"destination": decision["folder"],
                                       "synthetic_demo_authorization": decision.get(
                                           "synthetic_demo_authorization")}, once=True)
                insert_event(db, execution, "persisted", job=job_id, once=True)
            return updated == 1

    def processing_outcome(self, job_id: int) -> dict:
        with closing(self._connect()) as db:
            row = db.execute("SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("No persisted processing outcome")
        return json.loads(row[0])

    def quarantine_submission(self, job_id: int, owner: str, fence: int, *, outcome=None) -> bool:
        with closing(self._connect()) as db, db:
            updated = db.execute(
                """UPDATE invoice_jobs
                   SET state = 'uncertain', owner = NULL, lease_until = NULL, fence = fence + 1
                   WHERE id = ? AND owner = ? AND fence = ? AND state = 'submitting'""",
                (job_id, owner, fence),
            ).rowcount
            if updated:
                db.execute("DELETE FROM job_deferrals WHERE job_id=?", (job_id,))
            if updated and outcome is not None:
                db.execute("INSERT INTO processing_outcomes VALUES (?,?)", (job_id, json.dumps(outcome)))
            return updated == 1

    def recover_expired(self, now: int) -> int:
        with closing(self._connect()) as connection, connection:
            expired = connection.execute(
                "SELECT id,fence FROM invoice_jobs WHERE state IN ('claimed','submitting') AND lease_until<=?", (now,)
            ).fetchall()
            for job_id, fence in expired:
                insert_event(connection, f"job:{job_id}:{fence}", "recovery", job=job_id, once=True)
            connection.execute(
                """INSERT OR IGNORE INTO processing_outcomes (job_id, outcome_json)
                   SELECT id, ? FROM invoice_jobs WHERE state='submitting' AND lease_until<=?""",
                (json.dumps({"quarantined": True, "reason_codes": ["UNCERTAIN_API_SUBMISSION"],
                             "provider_error": "submission_lease_expired"}), now),
            )
            return connection.execute(
                """UPDATE invoice_jobs
                   SET state = CASE state WHEN 'claimed' THEN 'queued' ELSE 'uncertain' END,
                       owner = NULL, lease_until = NULL, fence = fence + 1
                   WHERE state IN ('claimed', 'submitting') AND lease_until <= ?""",
                (now,),
            ).rowcount

    def mark_routed(self, job_id: int) -> bool:
        with closing(self._connect()) as db, db:
            row = db.execute(
                "UPDATE invoice_jobs SET state='routed' WHERE id=? AND state='extracted' RETURNING fence",
                (job_id,),
            ).fetchone()
            if row is None:
                return False
            db.execute("DELETE FROM job_deferrals WHERE job_id=?", (job_id,))
            insert_event(db, f"job:{job_id}:{row[0]}", "completed", job=job_id, once=True)
            return True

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
