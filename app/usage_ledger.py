"""Atomic global and workspace expenditure safeguards and inference ledger."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from zoneinfo import ZoneInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS demo_control (
    id INTEGER PRIMARY KEY CHECK(id=1),
    paused INTEGER NOT NULL CHECK(paused IN (0,1))
);
INSERT OR IGNORE INTO demo_control VALUES (1,0);
CREATE TABLE IF NOT EXISTS usage_attempts (
    attempt TEXT PRIMARY KEY,
    workspace TEXT NOT NULL,
    account TEXT NOT NULL,
    job INTEGER NOT NULL,
    model TEXT NOT NULL,
    source TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('direct','batch')),
    day TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('reserved','uncertain','reported','reconciled','released','unpriced')),
    estimate INTEGER NOT NULL,
    reported INTEGER,
    reconciled INTEGER,
    request_id TEXT UNIQUE,
    batch_id TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    latency_ms INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS live_invoice_attempt
ON usage_attempts(workspace,job) WHERE state!='released';
CREATE TABLE IF NOT EXISTS batch_charge_audit (
    batch_id TEXT PRIMARY KEY,
    attempt TEXT NOT NULL UNIQUE REFERENCES usage_attempts(attempt),
    request_id TEXT NOT NULL,
    reported_minor INTEGER NOT NULL,
    recorded_at INTEGER NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('batch_status','historical_batch_status'))
);
CREATE TABLE IF NOT EXISTS compatibility_runs (
    run_id TEXT PRIMARY KEY,
    stage TEXT NOT NULL UNIQUE,
    workspace TEXT NOT NULL,
    account TEXT NOT NULL,
    fixture_id TEXT NOT NULL,
    fixture_sha256 TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    model TEXT NOT NULL,
    job_id INTEGER,
    attempt TEXT UNIQUE,
    reservation_minor INTEGER NOT NULL CHECK(reservation_minor > 0),
    state TEXT NOT NULL CHECK(state IN ('running','uncertain','completed','failed')),
    gate_active INTEGER NOT NULL CHECK(gate_active IN (0,1)),
    started_at INTEGER NOT NULL,
    finished_at INTEGER,
    guest_key_id TEXT,
    guest_key_revoked INTEGER NOT NULL DEFAULT 0 CHECK(guest_key_revoked IN (0,1)),
    request_id TEXT,
    result_json TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_compatibility_run
ON compatibility_runs(gate_active) WHERE gate_active=1;
"""

PLATFORM_CAPACITY_MESSAGE = (
    "Processing is temporarily deferred due to platform processing capacity. "
    "Your invoice remains queued and will resume automatically when capacity is available."
)

# Verified Stage 5A direct catalogue rates in NGN per million tokens.
DIRECT_PRICING = {"gemini-3.5-flash-lite": (Decimal("471.90"), Decimal("3932.50"))}


class AdmissionDenied(ValueError):
    def __init__(self, code, message, *, scope="workspace", reason_code=None):
        super().__init__(message)
        self.code = code
        self.scope = scope
        self.reason_code = reason_code or code

    def public_for(self, role):
        """Return role-safe deferral metadata without exposing global financial figures to reviewers."""
        if role == "reviewer" and self.scope == "global":
            return {"code": "PLATFORM_CAPACITY", "scope": "global", "message": PLATFORM_CAPACITY_MESSAGE}
        return {"code": self.reason_code, "scope": self.scope, "message": str(self)}

    def trace_code_for(self, role):
        if role == "reviewer" and self.scope == "global":
            return "PLATFORM_CAPACITY"
        if self.scope == "global" and self.code == "BUDGET_LIMIT":
            return "GLOBAL_BUDGET_LIMIT"
        if self.scope == "global" and self.code == "CONCURRENCY_LIMIT":
            return "GLOBAL_CONCURRENCY_LIMIT"
        return self.code


def sanitize_deferral(record, role):
    """Sanitize a persisted deferral row before returning it to a reviewer."""
    if not record:
        return None
    if role == "reviewer" and record.get("scope") == "global":
        return {"code": "PLATFORM_CAPACITY", "scope": "global", "message": PLATFORM_CAPACITY_MESSAGE}
    return {
        "code": record["code"],
        "scope": record.get("scope") or "workspace",
        "message": record.get("reason") or record.get("message") or "",
    }


def reported_or_estimated(receipt, mode):
    if receipt.get("cost_ngn") is not None:
        return minor_units(receipt["cost_ngn"]), None
    rates = DIRECT_PRICING.get(receipt.get("model")) if mode == "direct" else None
    usage = receipt.get("usage") or {}
    input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if rates and type(input_tokens) is int and type(output_tokens) is int and min(input_tokens, output_tokens) >= 0:
        kobo = (rates[0] * input_tokens + rates[1] * output_tokens) / 10_000
        return None, int(kobo.to_integral_value(rounding=ROUND_HALF_UP))
    return None, None


def minor_units(amount):
    value = Decimal(str(amount))
    if not value.is_finite() or not 0 <= value <= 1_000_000:
        raise ValueError("Invalid NGN amount")
    return int((value * 100).to_integral_value(rounding=ROUND_CEILING))


def estimate_minor(*, input_tokens, output_tokens, input_per_million, output_per_million):
    if type(input_tokens) is not int or type(output_tokens) is not int or min(input_tokens, output_tokens) < 0:
        raise ValueError("Verified token bounds are required")
    rates = Decimal(str(input_per_million)), Decimal(str(output_per_million))
    if not all(rate.is_finite() and rate >= 0 for rate in rates):
        raise ValueError("Verified NGN prices are required")
    return minor_units((input_tokens * rates[0] + output_tokens * rates[1]) / 1_000_000)


class UsageLedger:
    """Use one SQLite ledger for atomic global and workspace inference admission and accounting."""

    def __init__(self, path, settings, clock):
        self.path = path
        self.settings = settings
        self.clock = clock
        self.zone = ZoneInfo(settings.timezone)
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in db.execute("PRAGMA table_info(usage_attempts)")}
                for name, definition in (
                    ("role", "TEXT NOT NULL DEFAULT 'reviewer'"),
                    ("response_model", "TEXT"),
                    ("estimated_cost", "INTEGER"),
                    ("settled_at", "INTEGER"),
                    ("compatibility_run_id", "TEXT"),
                ):
                    if name not in columns:
                        db.execute(f"ALTER TABLE usage_attempts ADD COLUMN {name} {definition}")
                compatibility_columns = {row["name"] for row in db.execute("PRAGMA table_info(compatibility_runs)")}
                if compatibility_columns and "guest_key_id" not in compatibility_columns:
                    db.execute("ALTER TABLE compatibility_runs ADD COLUMN guest_key_id TEXT")
                if compatibility_columns and "guest_key_revoked" not in compatibility_columns:
                    db.execute("ALTER TABLE compatibility_runs ADD COLUMN guest_key_revoked INTEGER NOT NULL DEFAULT 0")
                db.execute(
                    "CREATE INDEX IF NOT EXISTS usage_attempts_admission "
                    "ON usage_attempts(state,role,workspace,day)"
                )

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        return db

    def day(self, timestamp):
        return datetime.fromtimestamp(timestamp, self.zone).date().isoformat()

    def _reset_timestamps(self, timestamp):
        today = datetime.fromtimestamp(timestamp, self.zone).date()
        tomorrow = today + timedelta(days=1)
        next_month = today.replace(year=today.year + 1, month=1, day=1) if today.month == 12 else today.replace(
            month=today.month + 1, day=1
        )
        return (
            datetime.combine(tomorrow, datetime.min.time(), self.zone).isoformat(),
            datetime.combine(next_month, datetime.min.time(), self.zone).isoformat(),
        )

    def pause(self, paused):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE demo_control SET paused=? WHERE id=1", (int(paused),))

    @staticmethod
    def _assert_compatibility_gate(db, gate_id=None):
        active = db.execute("SELECT run_id FROM compatibility_runs WHERE gate_active=1").fetchone()
        if active and active[0] != gate_id:
            raise AdmissionDenied(
                "COMPATIBILITY_RUN_ACTIVE", "Platform inference is held for an operator compatibility run",
                scope="global", reason_code="COMPATIBILITY_RUN_ACTIVE",
            )
        if gate_id is not None:
            owned = db.execute(
                "SELECT 1 FROM compatibility_runs WHERE run_id=? AND gate_active=1 AND state='running'",
                (gate_id,),
            ).fetchone()
            if not owned:
                raise AdmissionDenied(
                    "COMPATIBILITY_RUN_NOT_ACTIVE", "Operator compatibility admission is not active",
                    scope="global", reason_code="COMPATIBILITY_RUN_NOT_ACTIVE",
                )

    def begin_compatibility_run(self, *, run_id, stage, workspace, account, fixture_id, fixture_sha256,
                                prompt_version, model, reservation_minor):
        """Acquire the durable global inference gate before preparing one operator-only run."""
        if (not all(isinstance(value, str) and value.strip() for value in
                    (run_id, stage, workspace, account, fixture_id, fixture_sha256, prompt_version, model))
                or len(fixture_sha256) != 64 or type(reservation_minor) is not int or reservation_minor <= 0):
            raise ValueError("Compatibility run provenance and a positive reservation are required")
        now = int(self.clock())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT state FROM compatibility_runs WHERE stage=?", (stage,)).fetchone()
            if existing:
                raise ValueError("This compatibility stage already exists; replay is blocked")
            active = db.execute("SELECT run_id FROM compatibility_runs WHERE gate_active=1").fetchone()
            if active:
                raise AdmissionDenied(
                    "COMPATIBILITY_RUN_ACTIVE", "Another operator compatibility run owns the platform gate",
                    scope="global", reason_code="COMPATIBILITY_RUN_ACTIVE",
                )
            unresolved = db.execute(
                "SELECT 1 FROM usage_attempts WHERE state IN ('reserved','uncertain','unpriced') LIMIT 1"
            ).fetchone()
            if unresolved:
                raise AdmissionDenied(
                    "UNRESOLVED_COMMITMENT", "Inference is held until existing billing commitments are reconciled",
                    scope="global", reason_code="UNRESOLVED_COMMITMENT",
                )
            db.execute("""INSERT INTO compatibility_runs
                (run_id,stage,workspace,account,fixture_id,fixture_sha256,prompt_version,model,
                 reservation_minor,state,gate_active,started_at)
                VALUES (?,?,?,?,?,?,?,?,?,'running',1,?)""",
                (run_id, stage, workspace, account, fixture_id, fixture_sha256, prompt_version, model,
                 reservation_minor, now))
        return run_id

    def bind_compatibility_job(self, run_id, *, job_id, attempt):
        if type(job_id) is not int or job_id < 0 or not isinstance(attempt, str) or not attempt:
            raise ValueError("Compatibility job and attempt identity are invalid")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute("""UPDATE compatibility_runs SET job_id=?,attempt=?
                WHERE run_id=? AND gate_active=1 AND state='running' AND job_id IS NULL AND attempt IS NULL""",
                (job_id, attempt, run_id)).rowcount
            if updated != 1:
                raise ValueError("Compatibility run identity is already bound or no longer active")

    def bind_compatibility_guest_key(self, run_id, key_id):
        if not isinstance(key_id, str) or not key_id.strip() or len(key_id) > 128:
            raise ValueError("Compatibility guest key identity is invalid")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute("""UPDATE compatibility_runs SET guest_key_id=?
                WHERE run_id=? AND gate_active=1 AND state='running' AND guest_key_id IS NULL""",
                (key_id, run_id)).rowcount
            if updated != 1:
                raise ValueError("Compatibility guest key identity is already bound or run is inactive")

    def note_compatibility_guest_key_revoked(self, run_id):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return db.execute("""UPDATE compatibility_runs SET guest_key_revoked=1
                WHERE run_id=? AND guest_key_id IS NOT NULL""", (run_id,)).rowcount == 1

    def compatibility_run(self, run_id):
        with closing(self.connect()) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM compatibility_runs WHERE run_id=?", (run_id,)).fetchone()
            return dict(row) if row else None

    def compatibility_run_for_stage(self, stage):
        with closing(self.connect()) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM compatibility_runs WHERE stage=?", (stage,)).fetchone()
            return dict(row) if row else None

    def compatibility_attempt_state(self, run_id):
        with closing(self.connect()) as db:
            row = db.execute("""SELECT a.state,a.reported,a.estimated_cost,a.request_id,a.input_tokens,
                a.output_tokens,a.total_tokens FROM usage_attempts a
                WHERE a.compatibility_run_id=?""", (run_id,)).fetchone()
            return dict(row) if row else None

    def mark_compatibility_uncertain(self, run_id):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return db.execute("""UPDATE compatibility_runs SET state='uncertain'
                WHERE run_id=? AND gate_active=1 AND state IN ('running','uncertain')""", (run_id,)).rowcount == 1

    def finish_compatibility_run(self, run_id, *, state, result=None, request_id=None):
        """Release the global gate only after the run has no unsettled ledger attempt."""
        if state not in {"completed", "failed"}:
            raise ValueError("Compatibility run must finish as completed or failed")
        now = int(self.clock())
        encoded = json.dumps(result, sort_keys=True, allow_nan=False) if result is not None else None
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state,gate_active FROM compatibility_runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise ValueError("Unknown compatibility run")
            unsettled = db.execute("""SELECT 1 FROM usage_attempts
                WHERE compatibility_run_id=? AND state IN ('reserved','uncertain','unpriced') LIMIT 1""",
                (run_id,)).fetchone()
            if unsettled:
                db.execute("UPDATE compatibility_runs SET state='uncertain' WHERE run_id=?", (run_id,))
                return False
            attempt = db.execute("SELECT state FROM usage_attempts WHERE compatibility_run_id=?", (run_id,)).fetchone()
            if state == "completed" and (attempt is None or attempt[0] not in {"reported", "reconciled"}):
                raise ValueError("A compatibility run cannot complete without settled usage")
            db.execute("""UPDATE compatibility_runs SET state=?,gate_active=0,finished_at=?,
                request_id=COALESCE(?,request_id),result_json=COALESCE(?,result_json) WHERE run_id=?""",
                (state, now, request_id, encoded, run_id))
            return True

    def _scope_metrics(self, db, today, month, *, role=None, workspace=None, account=None):
        clauses = ["state!='released'"]
        params = [self.settings.admin_reserve_kobo, self.settings.demo_reserve_kobo]
        if role is not None:
            clauses.append("role=?")
            params.append(role)
        if workspace is not None:
            clauses.append("workspace=?")
            params.append(workspace)
        if account is not None:
            clauses.append("account=?")
            params.append(account)
        where = " AND ".join(clauses)
        row = dict(db.execute(f"""
            WITH scoped AS (
                SELECT day,state,role,
                       CASE WHEN role='admin' THEN ? ELSE ? END AS fallback_reserve,
                       estimate,reported,reconciled,estimated_cost,
                       input_tokens,output_tokens,total_tokens,latency_ms,request_id
                FROM usage_attempts WHERE {where}
            ), classified AS (
                SELECT day,state,
                       CASE WHEN state IN ('reported','reconciled')
                            THEN COALESCE(reconciled,reported,0) ELSE 0 END AS settled_amt,
                       CASE WHEN state='reserved'
                            THEN (CASE WHEN estimate>0 THEN estimate ELSE fallback_reserve END)
                            ELSE 0 END AS reserved_amt,
                       CASE WHEN state='uncertain'
                            THEN MAX(estimate,COALESCE(estimated_cost,0),fallback_reserve)
                            ELSE 0 END AS uncertain_amt,
                       CASE WHEN state='unpriced'
                            THEN MAX(estimate,COALESCE(estimated_cost,0),fallback_reserve)
                            ELSE 0 END AS unpriced_amt,
                       reported,estimated_cost,input_tokens,output_tokens,total_tokens,latency_ms,request_id
                FROM scoped
            )
            SELECT COUNT(CASE WHEN day=? THEN 1 END) AS documents_today,
                   COUNT(CASE WHEN state IN ('reserved','uncertain') THEN 1 END) AS active,
                   COUNT(CASE WHEN state='reserved' THEN 1 END) AS reserved_slots,
                   COUNT(CASE WHEN state='uncertain' THEN 1 END) AS uncertain_slots,
                   COUNT(CASE WHEN state='unpriced' THEN 1 END) AS unpriced_count,
                   COALESCE(SUM(CASE WHEN day=? THEN settled_amt END),0) AS daily_reported_minor,
                   COALESCE(SUM(CASE WHEN substr(day,1,7)=? THEN settled_amt END),0) AS monthly_reported_minor,
                   COALESCE(SUM(reserved_amt),0) AS outstanding_reservations_minor,
                   COALESCE(SUM(uncertain_amt),0) AS uncertain_commitments_minor,
                   COALESCE(SUM(unpriced_amt),0) AS unpriced_commitments_minor,
                   SUM(reported) AS reported,SUM(estimated_cost) AS estimated,
                   SUM(input_tokens) AS input_tokens,SUM(output_tokens) AS output_tokens,
                   SUM(total_tokens) AS total_tokens,AVG(latency_ms) AS average_latency_ms,
                   COUNT(request_id) AS known_requests
            FROM classified
        """, (*params, today, today, month)).fetchone())
        row["unresolved_commitments_minor"] = (
            row["uncertain_commitments_minor"] + row["unpriced_commitments_minor"]
        )
        held = row["outstanding_reservations_minor"] + row["unresolved_commitments_minor"]
        row["daily_committed_minor"] = row["daily_reported_minor"] + held
        row["monthly_committed_minor"] = row["monthly_reported_minor"] + held
        return row

    @staticmethod
    def totals(db, day, account=None):
        where = "state!='released' AND role='reviewer'"
        values = ()
        if account is not None:
            where += " AND account=?"
            values = (account,)
        return dict(db.execute(f"""
            SELECT COUNT(CASE WHEN day=? THEN 1 END) AS documents_today,
            COUNT(CASE WHEN state IN ('reserved','uncertain') THEN 1 END) AS active,
            SUM(reported) AS reported, SUM(estimated_cost) AS estimated,
            SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
            SUM(total_tokens) AS total_tokens, AVG(latency_ms) AS average_latency_ms,
            COUNT(request_id) AS known_requests
            FROM usage_attempts WHERE {where}
        """, (day, *values)).fetchone())

    def _resolve_role(self, attempt, role):
        inferred = "admin" if attempt.startswith("admin:") else "reviewer"
        if role is None:
            return inferred
        if role not in {"admin", "reviewer"}:
            raise ValueError("Invalid account role")
        if attempt.startswith("admin:") and role != "admin":
            raise ValueError("Administrator attempt requires admin role")
        return role

    def _check_admission_locked(self, db, today, month, *, role, workspace, mode, count=1,
                                reservation_kobo=None):
        settings = self.settings
        if role == "reviewer":
            if (not settings.enabled or not settings.live_inference
                    or (mode == "batch" and not settings.batch_enabled)
                    or db.execute("SELECT paused FROM demo_control WHERE id=1").fetchone()[0]):
                return AdmissionDenied(
                    "INFERENCE_DISABLED", "Reviewer inference is disabled",
                    scope="system", reason_code="INFERENCE_DISABLED",
                )
        global_m = self._scope_metrics(db, today, month)
        if role == "admin":
            ws_m = self._scope_metrics(db, today, month, role="admin")
            role_m = ws_m
            ws_daily_limit = settings.admin_daily_kobo
            ws_monthly_limit = settings.admin_monthly_kobo
            ws_daily_quota = settings.admin_daily_submissions
            role_max_conc = settings.admin_max_concurrent
            reserve_kobo = settings.admin_reserve_kobo
        else:
            ws_m = self._scope_metrics(db, today, month, role="reviewer", workspace=workspace)
            role_m = self._scope_metrics(db, today, month, role="reviewer")
            ws_daily_limit = settings.demo_daily_kobo
            ws_monthly_limit = settings.demo_monthly_kobo
            ws_daily_quota = settings.daily_files
            role_max_conc = settings.max_concurrent
            reserve_kobo = settings.demo_reserve_kobo

        if reservation_kobo is not None:
            if type(reservation_kobo) is not int or reservation_kobo <= 0:
                raise ValueError("Reservation must be a positive integer number of kobo")
            reserve_kobo = reservation_kobo

        if ws_m["documents_today"] + count > ws_daily_quota:
            if role == "admin":
                return AdmissionDenied(
                    "DAILY_LIMIT", "Administrator daily submission limit reached",
                    scope="workspace", reason_code="ADMIN_DAILY_SUBMISSION_LIMIT",
                )
            return AdmissionDenied(
                "DAILY_LIMIT", "Daily document allowance exhausted",
                scope="workspace", reason_code="REVIEWER_DAILY_UPLOAD_LIMIT",
            )

        if role_m["active"] + count > role_max_conc:
            if role == "admin":
                return AdmissionDenied(
                    "CONCURRENCY_LIMIT", "Administrator concurrency limit reached",
                    scope="workspace", reason_code="ADMIN_CONCURRENCY_LIMIT",
                )
            if ws_m["active"] + count > role_max_conc:
                return AdmissionDenied(
                    "CONCURRENCY_LIMIT", "Your workspace already has an active inference job",
                    scope="workspace", reason_code="REVIEWER_CONCURRENCY_LIMIT",
                )
            return AdmissionDenied(
                "CONCURRENCY_LIMIT", "Global concurrent inference limit reached",
                scope="global", reason_code="GLOBAL_CONCURRENCY_LIMIT",
            )

        if global_m["active"] + count > settings.global_max_concurrent:
            return AdmissionDenied(
                "CONCURRENCY_LIMIT", "Global concurrent inference limit reached",
                scope="global", reason_code="GLOBAL_CONCURRENCY_LIMIT",
            )

        needed = reserve_kobo * count
        if ws_m["daily_committed_minor"] + needed > ws_daily_limit:
            return AdmissionDenied(
                "BUDGET_LIMIT",
                "Administrator daily expenditure limit reached" if role == "admin"
                else "Workspace daily expenditure allowance reached",
                scope="workspace",
                reason_code="ADMIN_DAILY_BUDGET_LIMIT" if role == "admin" else "REVIEWER_DAILY_BUDGET_LIMIT",
            )
        if ws_m["monthly_committed_minor"] + needed > ws_monthly_limit:
            return AdmissionDenied(
                "BUDGET_LIMIT",
                "Administrator monthly expenditure limit reached" if role == "admin"
                else "Workspace monthly expenditure allowance reached",
                scope="workspace",
                reason_code="ADMIN_MONTHLY_BUDGET_LIMIT" if role == "admin" else "REVIEWER_MONTHLY_BUDGET_LIMIT",
            )
        if global_m["daily_committed_minor"] + needed > settings.global_daily_kobo:
            return AdmissionDenied(
                "BUDGET_LIMIT", "Global daily expenditure limit reached",
                scope="global", reason_code="GLOBAL_DAILY_BUDGET_LIMIT",
            )
        if global_m["monthly_committed_minor"] + needed > settings.global_monthly_kobo:
            return AdmissionDenied(
                "BUDGET_LIMIT", "Global monthly expenditure limit reached",
                scope="global", reason_code="GLOBAL_MONTHLY_BUDGET_LIMIT",
            )
        return None

    def check_admission(self, *, workspace, role, mode, job=None, count=1, gate_id=None,
                        reservation_kobo=None):
        """Read-only admission preflight to avoid wasted external work when already blocked."""
        if role not in {"admin", "reviewer"} or mode not in {"direct", "batch"}:
            raise ValueError("Invalid admission scope")
        if not workspace or count < 1:
            raise ValueError("Workspace and positive item count are required")
        timestamp = int(self.clock())
        today = self.day(timestamp)
        month = today[:7]
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            self._assert_compatibility_gate(db, gate_id)
            if job is not None and db.execute(
                "SELECT 1 FROM usage_attempts WHERE workspace=? AND job=? AND state!='released'",
                (workspace, job),
            ).fetchone():
                return AdmissionDenied(
                    "DUPLICATE_ATTEMPT", "This invoice already has an inference attempt",
                    scope="workspace", reason_code="DUPLICATE_ATTEMPT",
                )
            return self._check_admission_locked(db, today, month, role=role, workspace=workspace,
                                                mode=mode, count=count,
                                                reservation_kobo=reservation_kobo)

    def _insert_reservation(self, db, *, attempt, workspace, account, job, model, source, mode,
                            day, timestamp, reserve_kobo, role, compatibility_run_id=None):
        updated = db.execute("""
            INSERT INTO usage_attempts
                (attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,role,
                 compatibility_run_id)
            VALUES (?,?,?,?,?,?,?,?,?,'reserved',?,?,?)
            ON CONFLICT(attempt) DO UPDATE SET
                workspace=excluded.workspace, account=excluded.account, job=excluded.job,
                model=excluded.model, source=excluded.source, mode=excluded.mode,
                day=excluded.day, created_at=excluded.created_at, state='reserved',
                estimate=excluded.estimate, role=excluded.role,
                reported=NULL, reconciled=NULL, estimated_cost=NULL,
                request_id=NULL, batch_id=NULL, input_tokens=NULL, output_tokens=NULL,
                total_tokens=NULL, latency_ms=NULL, response_model=NULL, settled_at=NULL,
                compatibility_run_id=excluded.compatibility_run_id
            WHERE usage_attempts.state='released'
        """, (attempt, workspace, account, job, model, source, mode, day, timestamp, reserve_kobo, role,
              compatibility_run_id)).rowcount
        if updated != 1:
            raise AdmissionDenied("DUPLICATE_ATTEMPT", "This invoice already has an inference attempt",
                                  scope="workspace", reason_code="DUPLICATE_ATTEMPT")

    def reserve(self, *, attempt, workspace, account, job, model, source, mode, role=None, gate_id=None,
                compatibility_run_id=None, reservation_kobo=None):
        if mode not in {"direct", "batch"} or source not in {"portal", "drive", "gmail"}:
            raise ValueError("Invalid inference provenance")
        if not attempt or not workspace or not account or type(job) is not int or job < 0:
            raise ValueError("Valid attempt, workspace, account and canonical job are required")
        resolved_role = self._resolve_role(attempt, role)
        reserve_kobo = ((self.settings.admin_reserve_kobo if resolved_role == "admin"
                         else self.settings.demo_reserve_kobo) if reservation_kobo is None else reservation_kobo)
        if type(reserve_kobo) is not int or reserve_kobo <= 0:
            raise ValueError("Reservation must be a positive integer number of kobo")
        if compatibility_run_id is not None and compatibility_run_id != gate_id:
            raise ValueError("Compatibility reservation must own the active inference gate")
        timestamp = int(self.clock())
        today = self.day(timestamp)
        month = today[:7]
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._assert_compatibility_gate(db, gate_id)
            if resolved_role == "reviewer":
                if (not self.settings.enabled or not self.settings.live_inference
                        or (mode == "batch" and not self.settings.batch_enabled)
                        or db.execute("SELECT paused FROM demo_control WHERE id=1").fetchone()[0]):
                    raise AdmissionDenied(
                        "INFERENCE_DISABLED", "Reviewer inference is disabled",
                        scope="system", reason_code="INFERENCE_DISABLED",
                    )
            if db.execute(
                """SELECT 1 FROM usage_attempts
                   WHERE (attempt=? OR (workspace=? AND job=?)) AND state!='released'""",
                (attempt, workspace, job),
            ).fetchone():
                raise AdmissionDenied(
                    "DUPLICATE_ATTEMPT",
                    "An administrator attempt already exists" if resolved_role == "admin"
                    else "This invoice already has an inference attempt",
                    scope="workspace", reason_code="DUPLICATE_ATTEMPT",
                )
            denial = self._check_admission_locked(db, today, month, role=resolved_role,
                                                  workspace=workspace, mode=mode, count=1,
                                                  reservation_kobo=reserve_kobo)
            if denial is not None:
                raise denial
            self._insert_reservation(
                db, attempt=attempt, workspace=workspace, account=account, job=job,
                model=model, source=source, mode=mode, day=today, timestamp=timestamp,
                reserve_kobo=reserve_kobo, role=resolved_role,
                compatibility_run_id=compatibility_run_id,
            )

    def reserve_admin(self, *, attempt, workspace, account, job, model, source, mode):
        return self.reserve(
            attempt=attempt, workspace=workspace, account=account, job=job,
            model=model, source=source, mode=mode, role="admin",
        )

    def reserve_batch(self, items, *, role, workspace, account, model, mode="batch", allow_partial=True):
        """Atomically reserve expenditure and item slots for one native batch in one write transaction."""
        if role not in {"admin", "reviewer"} or mode != "batch":
            raise ValueError("Invalid batch admission parameters")
        if not workspace or not account or not items:
            raise ValueError("Batch items, workspace and account are required")
        seen_jobs = set()
        seen_attempts = set()
        for item in items:
            source = item["source"]
            if source not in {"portal", "drive", "gmail"}:
                raise ValueError("Invalid inference provenance")
            job, attempt = item["job"], item["attempt"]
            if not attempt or type(job) is not int or job < 0:
                raise ValueError("Valid batch attempt and canonical job are required")
            if job in seen_jobs or attempt in seen_attempts:
                raise ValueError("Duplicate canonical job or attempt within batch request")
            seen_jobs.add(job)
            seen_attempts.add(attempt)
        reserve_kobo = (self.settings.admin_reserve_kobo if role == "admin"
                        else self.settings.demo_reserve_kobo)
        timestamp = int(self.clock())
        today = self.day(timestamp)
        month = today[:7]
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._assert_compatibility_gate(db, None)
            if role == "reviewer":
                if (not self.settings.enabled or not self.settings.live_inference
                        or not self.settings.batch_enabled
                        or db.execute("SELECT paused FROM demo_control WHERE id=1").fetchone()[0]):
                    raise AdmissionDenied(
                        "INFERENCE_DISABLED", "Reviewer inference is disabled",
                        scope="system", reason_code="INFERENCE_DISABLED",
                    )
            eligible = []
            duplicates = []
            for item in items:
                exists = db.execute(
                    """SELECT 1 FROM usage_attempts
                       WHERE (attempt=? OR (workspace=? AND job=?)) AND state!='released'""",
                    (item["attempt"], workspace, item["job"]),
                ).fetchone()
                if exists:
                    if not allow_partial:
                        raise AdmissionDenied(
                            "DUPLICATE_ATTEMPT", "This invoice already has an inference attempt",
                            scope="workspace", reason_code="DUPLICATE_ATTEMPT",
                        )
                    duplicates.append(item)
                else:
                    eligible.append(item)
            if not eligible:
                raise AdmissionDenied(
                    "DUPLICATE_ATTEMPT", "This invoice already has an inference attempt",
                    scope="workspace", reason_code="DUPLICATE_ATTEMPT",
                )
            if not allow_partial:
                denial = self._check_admission_locked(db, today, month, role=role, workspace=workspace,
                                                      mode=mode, count=len(eligible))
                if denial is not None:
                    raise denial
                admitted = eligible
                deferred = []
                deferred_denial = None
            else:
                admitted = []
                deferred = []
                deferred_denial = None
                for index, item in enumerate(eligible):
                    denial = self._check_admission_locked(db, today, month, role=role, workspace=workspace,
                                                          mode=mode, count=len(admitted) + 1)
                    if denial is not None:
                        deferred = eligible[index:]
                        deferred_denial = denial
                        break
                    admitted.append(item)
                if not admitted:
                    raise deferred_denial
            for item in admitted:
                self._insert_reservation(
                    db, attempt=item["attempt"], workspace=workspace, account=account, job=item["job"],
                    model=model, source=item["source"], mode=mode, day=today, timestamp=timestamp,
                    reserve_kobo=reserve_kobo, role=role,
                )
            return admitted, deferred, deferred_denial, duplicates

    def recover_workspace(self, workspace, jobs, *, role=None):
        """Release pre-intent crashes and hold ambiguous submissions across restarts for any workspace."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if role is not None:
                pending = db.execute(
                    "SELECT attempt,job FROM usage_attempts WHERE workspace=? AND role=? AND state='reserved'",
                    (workspace, role),
                ).fetchall()
            else:
                pending = db.execute(
                    "SELECT attempt,job FROM usage_attempts WHERE workspace=? AND state='reserved'",
                    (workspace,),
                ).fetchall()
            for row in pending:
                summary = jobs.trace_summary(row["job"])
                if not summary:
                    continue
                target = {"queued": "released", "uncertain": "uncertain"}.get(summary["state"])
                if target:
                    db.execute("UPDATE usage_attempts SET state=? WHERE attempt=?", (target, row["attempt"]))

    def recover_admin(self, workspace, jobs):
        """Release pre-intent crashes and hold ambiguous submissions across restarts."""
        self.recover_workspace(workspace, jobs, role="admin")

    def change_pending(self, attempt, *, uncertain):
        target = "uncertain" if uncertain else "released"
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return db.execute(
                "UPDATE usage_attempts SET state=? WHERE attempt=? AND state='reserved'",
                (target, attempt),
            ).rowcount == 1

    def record_response(self, attempt, receipt, *, batch_id=None):
        settled_at = int(self.clock())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._record_response(db, attempt, receipt, batch_id, settled_at=settled_at)

    def settle_batch_charge(self, *, workspace, account, role, job, batch_id, request_id, amount,
                            attempt=None, historical=False, apply=True):
        """Upgrade one matching unpriced item and insert its audit evidence together."""
        if not batch_id or not request_id:
            raise ValueError("Batch and provider request identifiers are required")
        charge = minor_units(amount)
        source = "historical_batch_status" if historical else "batch_status"
        now = int(self.clock())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT attempt,state,reported FROM usage_attempts
                WHERE workspace=? AND account=? AND role=? AND job=? AND mode='batch'
                  AND batch_id=? AND request_id=? AND (? IS NULL OR attempt=?)
                  AND state IN ('unpriced','reported','reconciled')""",
                (workspace, account, role, job, batch_id, request_id, attempt, attempt)).fetchone()
            if row is None:
                raise ValueError("Batch item does not match an existing ledger attempt")
            if row["reported"] is not None:
                audit = db.execute("SELECT attempt,request_id,reported_minor FROM batch_charge_audit WHERE batch_id=?",
                                   (batch_id,)).fetchone()
                if audit is not None and tuple(audit) == (row["attempt"], request_id, charge) and row["reported"] == charge:
                    return False
                raise ValueError("Batch item already has a different charge or charge source")
            if row["state"] != "unpriced":
                raise ValueError("Batch item is not eligible for charge reconciliation")
            if apply:
                db.execute("""INSERT INTO batch_charge_audit
                    (batch_id,attempt,request_id,reported_minor,recorded_at,source) VALUES (?,?,?,?,?,?)""",
                    (batch_id, row["attempt"], request_id, charge, now, source))
                db.execute("""UPDATE usage_attempts SET state='reported',reported=?,estimated_cost=NULL,settled_at=?
                    WHERE attempt=?""", (charge, now, row["attempt"]))
            return True

    @staticmethod
    def _record_response(db, attempt, receipt, batch_id, *, settled_at=None):
        row = db.execute("""
            SELECT state,reported,request_id,batch_id,input_tokens,output_tokens,total_tokens,latency_ms,
                   response_model,estimated_cost,mode
            FROM usage_attempts WHERE attempt=?""", (attempt,)).fetchone()
        if row is None:
            raise ValueError("Unknown inference attempt")
        amount, estimated = reported_or_estimated(receipt, row["mode"])
        tokens = receipt.get("usage") or {}
        fields = (amount, receipt.get("request_id"), batch_id, tokens.get("prompt_tokens"),
                  tokens.get("completion_tokens"), tokens.get("total_tokens"), receipt.get("latency_ms"),
                  receipt.get("model"), estimated)
        if row["state"] in {"reported", "reconciled", "unpriced"}:
            if (row["state"] in {"reported", "reconciled"} and amount is None
                    and tuple(row)[2:8] == fields[1:7] and row["response_model"] == fields[7]):
                return
            if (row["state"] == "unpriced" and amount is not None and row["request_id"]
                    and tuple(row)[2:8] == fields[1:7]
                    and row["response_model"] == fields[7]):
                db.execute("""UPDATE usage_attempts SET state='reported',reported=?,estimated_cost=NULL,
                              settled_at=COALESCE(?,settled_at) WHERE attempt=?""", (amount, settled_at, attempt))
                return
            if tuple(row)[1:8] != fields[:7] or (
                row["response_model"] is not None and row["response_model"] != fields[7]
            ):
                raise ValueError("Conflicting response for recorded inference")
            db.execute("""UPDATE usage_attempts SET response_model=COALESCE(response_model,?),
                          estimated_cost=COALESCE(estimated_cost,?),
                          settled_at=COALESCE(settled_at,?) WHERE attempt=?""",
                       (*fields[7:], settled_at, attempt))
            return
        if row["state"] not in {"reserved", "uncertain"}:
            raise ValueError("Released reservations cannot accept responses")
        db.execute("""UPDATE usage_attempts SET state=?,reported=?,request_id=?,batch_id=?,
                      input_tokens=?,output_tokens=?,total_tokens=?,latency_ms=?,
                      response_model=?,estimated_cost=?,settled_at=? WHERE attempt=?""",
                   ("reported" if amount is not None else "unpriced", *fields, settled_at, attempt))

    def record_admin_response(self, *, workspace, account, job, source, mode, receipt, timestamp, batch_id=None):
        attempt = f"admin:{workspace}:{job}"
        settled_at = int(timestamp)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """INSERT INTO usage_attempts
                   (attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,role)
                   VALUES (?,?,?,?,?,?,?,?,?,'reserved',0,'admin') ON CONFLICT(attempt) DO NOTHING""",
                (attempt, workspace, account, job, receipt.get("model") or "unknown",
                 source, mode, self.day(timestamp), int(timestamp)),
            )
            self._record_response(db, attempt, receipt, batch_id, settled_at=settled_at)

    def summary(self, account=None, *, workspace=None):
        now = self.clock()
        today = self.day(now)
        month = today[:7]
        day_reset, month_reset = self._reset_timestamps(now)
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            if account is None and workspace is None:
                result = self.totals(db, today)
                result["paused"] = bool(db.execute("SELECT paused FROM demo_control WHERE id=1").fetchone()[0])
                global_m = self._scope_metrics(db, today, month)
                result["global_active"] = global_m["active"]
                return result
            metrics = (
                self._scope_metrics(db, today, month, role="reviewer", workspace=workspace)
                if workspace is not None
                else self._scope_metrics(db, today, month, role="reviewer", account=account)
            )
            daily_limit = self.settings.demo_daily_kobo
            monthly_limit = self.settings.demo_monthly_kobo
            return {
                "documents_today": metrics["documents_today"],
                "active": metrics["active"],
                "reported": metrics["reported"],
                "estimated": metrics["estimated"],
                "input_tokens": metrics["input_tokens"],
                "output_tokens": metrics["output_tokens"],
                "total_tokens": metrics["total_tokens"],
                "average_latency_ms": metrics["average_latency_ms"],
                "known_requests": metrics["known_requests"],
                "resets_at": day_reset,
                "month_resets_at": month_reset,
                "remaining_documents": max(0, self.settings.daily_files - metrics["documents_today"]),
                "daily_budget_minor": daily_limit,
                "monthly_budget_minor": monthly_limit,
                "reservation_minor": self.settings.demo_reserve_kobo,
                "daily_reported_minor": metrics["daily_reported_minor"],
                "monthly_reported_minor": metrics["monthly_reported_minor"],
                "outstanding_reservations_minor": metrics["outstanding_reservations_minor"],
                "unresolved_commitments_minor": metrics["unresolved_commitments_minor"],
                "daily_committed_minor": metrics["daily_committed_minor"],
                "monthly_committed_minor": metrics["monthly_committed_minor"],
                "daily_remaining_minor": max(0, daily_limit - metrics["daily_committed_minor"]),
                "monthly_remaining_minor": max(0, monthly_limit - metrics["monthly_committed_minor"]),
            }

    def protection_snapshot(self, *, deferred=None):
        """Administrator-only view of global and workspace admission safeguards and settlement evidence."""
        now = self.clock()
        today = self.day(now)
        month = today[:7]
        day_reset, month_reset = self._reset_timestamps(now)
        settings = self.settings
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            global_m = self._scope_metrics(db, today, month)
            admin_m = self._scope_metrics(db, today, month, role="admin")
            reviewer_m = self._scope_metrics(db, today, month, role="reviewer")
            counts = dict(db.execute("""
                SELECT
                    COUNT(CASE WHEN state IN ('reported','reconciled','unpriced') THEN 1 END) AS settled_attempts,
                    COUNT(CASE WHEN state IN ('reported','reconciled') THEN 1 END) AS priced_attempts,
                    COUNT(CASE WHEN state='unpriced' THEN 1 END) AS unpriced_attempts,
                    COUNT(CASE WHEN state='uncertain' THEN 1 END) AS uncertain_attempts,
                    COUNT(CASE WHEN state='reserved' THEN 1 END) AS reserved_attempts,
                    COUNT(CASE WHEN state='released' THEN 1 END) AS released_attempts,
                    MAX(settled_at) AS last_settled_at
                FROM usage_attempts
            """).fetchone())
            counts["batch_audit_records"] = db.execute("SELECT COUNT(*) FROM batch_charge_audit").fetchone()[0]
        global_daily_rem = max(0, settings.global_daily_kobo - global_m["daily_committed_minor"])
        global_monthly_rem = max(0, settings.global_monthly_kobo - global_m["monthly_committed_minor"])
        admin_daily_rem = max(0, settings.admin_daily_kobo - admin_m["daily_committed_minor"])
        admin_monthly_rem = max(0, settings.admin_monthly_kobo - admin_m["monthly_committed_minor"])
        reviewer_daily_rem = max(0, settings.demo_daily_kobo - reviewer_m["daily_committed_minor"])
        reviewer_monthly_rem = max(0, settings.demo_monthly_kobo - reviewer_m["monthly_committed_minor"])
        return {
            "currency": "NGN",
            "timezone": settings.timezone,
            "day": today,
            "month": month,
            "day_resets_at": day_reset,
            "month_resets_at": month_reset,
            "concurrency_unit": "invoice_inference_item",
            "policy_note": (
                "Application-level admission limits govern requests submitted by this application. "
                "They are not guaranteed provider-side hard spending caps and do not control external "
                "Wekoya Playground or other API key usage."
            ),
            "global": {
                "daily_limit_minor": settings.global_daily_kobo,
                "monthly_limit_minor": settings.global_monthly_kobo,
                "daily_reported_minor": global_m["daily_reported_minor"],
                "monthly_reported_minor": global_m["monthly_reported_minor"],
                "outstanding_reservations_minor": global_m["outstanding_reservations_minor"],
                "outstanding_reservation_count": global_m["reserved_slots"],
                "unresolved_commitments_minor": global_m["unresolved_commitments_minor"],
                "unresolved_commitment_count": global_m["uncertain_slots"] + global_m["unpriced_count"],
                "uncertain_commitments_minor": global_m["uncertain_commitments_minor"],
                "uncertain_count": global_m["uncertain_slots"],
                "unpriced_commitments_minor": global_m["unpriced_commitments_minor"],
                "unpriced_count": global_m["unpriced_count"],
                "daily_committed_minor": global_m["daily_committed_minor"],
                "monthly_committed_minor": global_m["monthly_committed_minor"],
                "daily_remaining_minor": global_daily_rem,
                "monthly_remaining_minor": global_monthly_rem,
                "max_concurrent": settings.global_max_concurrent,
                "active_slots": global_m["active"],
                "reserved_slots": global_m["reserved_slots"],
                "uncertain_slots": global_m["uncertain_slots"],
            },
            "roles": {
                "admin": {
                    "daily_limit_minor": settings.admin_daily_kobo,
                    "monthly_limit_minor": settings.admin_monthly_kobo,
                    "reservation_minor": settings.admin_reserve_kobo,
                    "daily_submission_limit": settings.admin_daily_submissions,
                    "submissions_today": admin_m["documents_today"],
                    "remaining_submissions_today": max(
                        0, settings.admin_daily_submissions - admin_m["documents_today"]
                    ),
                    "max_concurrent": settings.admin_max_concurrent,
                    "active_slots": admin_m["active"],
                    "daily_reported_minor": admin_m["daily_reported_minor"],
                    "monthly_reported_minor": admin_m["monthly_reported_minor"],
                    "outstanding_reservations_minor": admin_m["outstanding_reservations_minor"],
                    "unresolved_commitments_minor": admin_m["unresolved_commitments_minor"],
                    "daily_committed_minor": admin_m["daily_committed_minor"],
                    "monthly_committed_minor": admin_m["monthly_committed_minor"],
                    "daily_remaining_minor": admin_daily_rem,
                    "monthly_remaining_minor": admin_monthly_rem,
                    "effective_daily_remaining_minor": min(admin_daily_rem, global_daily_rem),
                    "effective_monthly_remaining_minor": min(admin_monthly_rem, global_monthly_rem),
                },
                "reviewer": {
                    "daily_limit_minor": settings.demo_daily_kobo,
                    "monthly_limit_minor": settings.demo_monthly_kobo,
                    "reservation_minor": settings.demo_reserve_kobo,
                    "daily_upload_limit": settings.daily_files,
                    "submissions_today": reviewer_m["documents_today"],
                    "max_concurrent": settings.max_concurrent,
                    "active_slots": reviewer_m["active"],
                    "daily_reported_minor": reviewer_m["daily_reported_minor"],
                    "monthly_reported_minor": reviewer_m["monthly_reported_minor"],
                    "outstanding_reservations_minor": reviewer_m["outstanding_reservations_minor"],
                    "unresolved_commitments_minor": reviewer_m["unresolved_commitments_minor"],
                    "daily_committed_minor": reviewer_m["daily_committed_minor"],
                    "monthly_committed_minor": reviewer_m["monthly_committed_minor"],
                    "daily_remaining_minor": reviewer_daily_rem,
                    "monthly_remaining_minor": reviewer_monthly_rem,
                    "effective_daily_remaining_minor": min(reviewer_daily_rem, global_daily_rem),
                    "effective_monthly_remaining_minor": min(reviewer_monthly_rem, global_monthly_rem),
                },
            },
            "deferred": deferred or {"total": 0, "admin": 0, "reviewer": 0, "by_reason": {}},
            "evidence": counts,
        }

    def expenditure(self, *, period="all", model="", source="", workspace="", mode="", role="",
                    start_date=None, end_date=None):
        today = datetime.fromtimestamp(self.clock(), self.zone).date()
        starts = {"all": None, "today": today, "week": today - timedelta(days=6),
                  "month": today.replace(day=1)}
        if period not in starts:
            raise ValueError("Invalid reporting period")
        if start_date and end_date and start_date > end_date:
            raise ValueError("Invalid reporting date range")
        start = starts[period]
        filters = [(column, operator, value) for column, operator, value in (
            ("day", ">=", start.isoformat() if start else ""),
            ("day", "<=", today.isoformat() if start else ""),
            ("day", ">=", start_date.isoformat() if start_date else ""),
            ("day", "<=", end_date.isoformat() if end_date else ""),
            ("COALESCE(response_model,model)", "=", model),
            ("source", "=", source), ("workspace", "=", workspace), ("mode", "=", mode), ("role", "=", role),
        ) if value]
        clause = "".join(f" AND {column}{operator}?" for column, operator, _ in filters)
        values = tuple(value for _, _, value in filters)
        with closing(self.connect()) as db:
            records = [dict(row) for row in db.execute("""
                SELECT COALESCE(response_model,model) AS model,source,mode,role,
                       COUNT(*) AS known_requests,COUNT(reported) AS priced_documents,
                       SUM(input_tokens) AS input_tokens,SUM(output_tokens) AS output_tokens,
                       SUM(total_tokens) AS total_tokens, SUM(latency_ms) AS latency_sum,
                       COUNT(latency_ms) AS latency_count,
                       SUM(reported) AS reported_minor,SUM(estimated_cost) AS estimated_minor
                FROM usage_attempts WHERE state IN ('reported','unpriced','reconciled')
                """ + clause + " GROUP BY 1,source,mode,role ORDER BY 1,source,mode,role", values)]
        keys = ("known_requests", "priced_documents", "input_tokens", "output_tokens", "total_tokens",
                "latency_sum", "latency_count", "reported_minor", "estimated_minor")
        totals = {key: sum(row[key] or 0 for row in records) for key in keys}
        totals["average_latency_ms"] = (
            totals["latency_sum"] // totals["latency_count"] if totals["latency_count"] else None
        )
        totals["average_reported_minor"] = (
            int((Decimal(totals["reported_minor"]) / totals["priced_documents"]).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )) if totals["priced_documents"] else None
        )
        return {"totals": totals, "expenditure": records}

    @staticmethod
    def _format_job_cost_row(row) -> dict:
        state = row["state"]
        reported = row["reconciled"] if row["reconciled"] is not None else row["reported"]
        if state not in ("reported", "reconciled"):
            reported = None
        estimated = row["estimated_cost"] if reported is None else None
        reported_ngn = (
            f"{Decimal(reported) / Decimal(100):.2f}" if reported is not None else None
        )
        return {
            "reported_minor": reported,
            "estimated_minor": estimated,
            "reported_ngn": reported_ngn,
            "cost_state": state,
            "mode": row["mode"],
            "batch_id": row["batch_id"],
            "request_id": row["request_id"],
            "input_tokens": row["input_tokens"],
            "output_tokens": row["output_tokens"],
            "total_tokens": row["total_tokens"],
            "latency_ms": row["latency_ms"],
        }

    def job_expenditure(
        self,
        *,
        role: str,
        workspace: str,
        job: int,
        shared_admin: bool = False,
        attempt: str | None = None,
        request_id: str | None = None,
        batch_id: str | None = None,
    ) -> dict | None:
        """Authoritative workspace- and role-scoped cost lookup for one canonical invoice job."""
        if role not in ("admin", "reviewer") or not workspace:
            return None
        with closing(self.connect()) as db:
            if role == "reviewer" or not shared_admin:
                row = db.execute(
                    """SELECT attempt,workspace,role,job,mode,state,reported,reconciled,estimated_cost,
                              request_id,batch_id,input_tokens,output_tokens,total_tokens,latency_ms
                       FROM usage_attempts
                       WHERE role=? AND workspace=? AND job=? AND state!='released'
                       ORDER BY CASE state WHEN 'reconciled' THEN 0 WHEN 'reported' THEN 1
                                           WHEN 'unpriced' THEN 2 WHEN 'uncertain' THEN 3 ELSE 4 END,
                                created_at DESC LIMIT 1""",
                    (role, workspace, job),
                ).fetchone()
                return self._format_job_cost_row(row) if row else None

            # Shared administrator queue: match strictly role='admin', preferring exact attempt/request/workspace.
            rows = db.execute(
                """SELECT attempt,workspace,role,job,mode,state,reported,reconciled,estimated_cost,
                          request_id,batch_id,input_tokens,output_tokens,total_tokens,latency_ms
                   FROM usage_attempts
                   WHERE role='admin' AND job=? AND state!='released'
                   ORDER BY created_at DESC""",
                (job,),
            ).fetchall()
            if not rows:
                return None

            def score(r):
                return (
                    0 if (attempt and r["attempt"] == attempt) else 1,
                    0 if (request_id and r["request_id"] == request_id) else 1,
                    0 if (batch_id and r["batch_id"] == batch_id) else 1,
                    0 if r["workspace"] == workspace else 1,
                    0 if r["state"] == "reconciled" else 1 if r["state"] == "reported" else 2,
                )

            best = min(rows, key=score)
            return self._format_job_cost_row(best)

    def workspace_job_costs(
        self,
        *,
        role: str,
        workspace: str,
        shared_admin: bool = False,
    ) -> dict[int, dict]:
        """Batch read-only map of job_id -> authoritative ledger expenditure for one workspace."""
        if role not in ("admin", "reviewer") or not workspace:
            return {}
        with closing(self.connect()) as db:
            if role == "reviewer" or not shared_admin:
                rows = db.execute(
                    """SELECT attempt,workspace,role,job,mode,state,reported,reconciled,estimated_cost,
                              request_id,batch_id,input_tokens,output_tokens,total_tokens,latency_ms
                       FROM usage_attempts
                       WHERE role=? AND workspace=? AND state!='released'
                       ORDER BY CASE state WHEN 'reconciled' THEN 0 WHEN 'reported' THEN 1
                                           WHEN 'unpriced' THEN 2 WHEN 'uncertain' THEN 3 ELSE 4 END,
                                created_at DESC""",
                    (role, workspace),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT attempt,workspace,role,job,mode,state,reported,reconciled,estimated_cost,
                              request_id,batch_id,input_tokens,output_tokens,total_tokens,latency_ms
                       FROM usage_attempts
                       WHERE role='admin' AND state!='released'
                       ORDER BY CASE WHEN workspace=? THEN 0 ELSE 1 END,
                                CASE state WHEN 'reconciled' THEN 0 WHEN 'reported' THEN 1
                                           WHEN 'unpriced' THEN 2 WHEN 'uncertain' THEN 3 ELSE 4 END,
                                created_at DESC""",
                    (workspace,),
                ).fetchall()
        result: dict[int, dict] = {}
        for row in rows:
            jid = row["job"]
            if jid not in result:
                result[jid] = self._format_job_cost_row(row)
        return result
