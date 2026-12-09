"""Atomic inference cost reservations shared across delivery modes."""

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
"""


class AdmissionDenied(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# Verified Stage 5A direct catalogue rates in NGN per million tokens.
DIRECT_PRICING = {"gemini-3.5-flash-lite": (Decimal("471.90"), Decimal("3932.50"))}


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
    """Use one ledger file for administrator and reviewer inference."""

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
                    ("role", "TEXT NOT NULL DEFAULT 'reviewer'"), ("response_model", "TEXT"),
                    ("estimated_cost", "INTEGER"),
                ):
                    if name not in columns:
                        db.execute(f"ALTER TABLE usage_attempts ADD COLUMN {name} {definition}")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def day(self, timestamp):
        return datetime.fromtimestamp(timestamp, self.zone).date().isoformat()

    def pause(self, paused):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE demo_control SET paused=? WHERE id=1", (int(paused),))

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

    def reserve(self, *, attempt, workspace, account, job, model, source, mode):
        if mode not in {"direct", "batch"} or source not in {"portal", "drive", "gmail"}:
            raise ValueError("Invalid inference provenance")
        if attempt.startswith("admin:"):
            return self.reserve_admin(attempt=attempt, workspace=workspace, account=account, job=job,
                                      model=model, source=source, mode=mode)
        timestamp = int(self.clock())
        day = self.day(timestamp)
        settings = self.settings
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if (not settings.enabled or not settings.live_inference
                    or (mode == "batch" and not settings.batch_enabled)
                    or db.execute("SELECT paused FROM demo_control WHERE id=1").fetchone()[0]):
                raise AdmissionDenied("INFERENCE_DISABLED", "Reviewer inference is disabled")
            if db.execute("""SELECT 1 FROM usage_attempts WHERE attempt=?
                             OR (workspace=? AND job=? AND state!='released')""",
                          (attempt, workspace, job)).fetchone():
                raise AdmissionDenied("DUPLICATE_ATTEMPT", "This invoice already has an inference attempt")
            global_usage = self.totals(db, day)
            account_usage = self.totals(db, day, account)
            if account_usage["documents_today"] >= settings.daily_files:
                raise AdmissionDenied("DAILY_LIMIT", "Daily document allowance exhausted")
            if global_usage["active"] >= settings.max_concurrent:
                raise AdmissionDenied("CONCURRENCY_LIMIT", "Reviewer concurrency limit reached")
            db.execute(
                """INSERT INTO usage_attempts
                   (attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate)
                   VALUES (?,?,?,?,?,?,?,?,?,'reserved',0)""",
                (attempt, workspace, account, job, model, source, mode, day, timestamp),
            )

    def reserve_admin(self, *, attempt, workspace, account, job, model, source, mode):
        timestamp = int(self.clock())
        day = self.day(timestamp)
        settings = self.settings
        reserve = settings.admin_reserve_kobo
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("""SELECT 1 FROM usage_attempts WHERE
                             (attempt=? OR (workspace=? AND job=?)) AND state!='released'""",
                          (attempt, workspace, job)).fetchone():
                raise AdmissionDenied("DUPLICATE_ATTEMPT", "An administrator attempt already exists")
            totals = db.execute("""
                WITH amounts AS (
                    SELECT day,state,COALESCE(reported,reconciled,
                        MAX(estimate,COALESCE(estimated_cost,0),?)) AS held
                    FROM usage_attempts WHERE role='admin' AND state!='released'
                )
                SELECT COUNT(CASE WHEN day=? THEN 1 END) AS submitted,
                       COUNT(CASE WHEN state IN ('reserved','uncertain') THEN 1 END) AS active,
                       COALESCE(SUM(CASE WHEN day=? THEN held END),0) AS daily,
                       COALESCE(SUM(CASE WHEN substr(day,1,7)=? THEN held END),0) AS monthly
                FROM amounts
            """, (reserve, day, day, day[:7])).fetchone()
            if totals["submitted"] >= settings.admin_daily_submissions:
                raise AdmissionDenied("DAILY_LIMIT", "Administrator submission limit reached")
            if totals["active"] >= settings.admin_max_concurrent:
                raise AdmissionDenied("CONCURRENCY_LIMIT", "Administrator concurrency limit reached")
            if (totals["daily"] + reserve > settings.admin_daily_kobo
                    or totals["monthly"] + reserve > settings.admin_monthly_kobo):
                raise AdmissionDenied("BUDGET_LIMIT", "Administrator expenditure limit reached")
            db.execute("""
                INSERT INTO usage_attempts
                    (attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,role)
                VALUES (?,?,?,?,?,?,?,?,?,'reserved',?,'admin')
                ON CONFLICT(attempt) DO UPDATE SET state='reserved',model=excluded.model,
                    source=excluded.source,mode=excluded.mode,day=excluded.day,
                    created_at=excluded.created_at,estimate=excluded.estimate
                WHERE usage_attempts.state='released'
            """, (attempt, workspace, account, job, model, source, mode, day, timestamp, reserve))

    def recover_admin(self, workspace, jobs):
        """Release pre-intent crashes and hold ambiguous submissions across restarts."""
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute("""SELECT attempt,job FROM usage_attempts
                WHERE workspace=? AND role='admin' AND state='reserved'""", (workspace,)).fetchall()
            for row in pending:
                summary = jobs.trace_summary(row["job"])
                if not summary:
                    continue
                target = {"queued": "released", "uncertain": "uncertain"}.get(summary["state"])
                if target:
                    db.execute("UPDATE usage_attempts SET state=? WHERE attempt=?", (target, row["attempt"]))

    def change_pending(self, attempt, *, uncertain):
        target = "uncertain" if uncertain else "released"
        with closing(self.connect()) as db, db:
            return db.execute(
                "UPDATE usage_attempts SET state=? WHERE attempt=? AND state='reserved'",
                (target, attempt),
            ).rowcount == 1

    def record_response(self, attempt, receipt, *, batch_id=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._record_response(db, attempt, receipt, batch_id)

    def settle_batch_charge(self, *, workspace, account, role, job, batch_id, request_id, amount,
                            attempt=None, historical=False, apply=True):
        """Upgrade one matching unpriced item and insert its audit evidence together."""
        if not batch_id or not request_id:
            raise ValueError("Batch and provider request identifiers are required")
        charge = minor_units(amount)
        source = "historical_batch_status" if historical else "batch_status"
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
                    (batch_id, row["attempt"], request_id, charge, int(self.clock()), source))
                db.execute("""UPDATE usage_attempts SET state='reported',reported=?,estimated_cost=NULL
                    WHERE attempt=?""", (charge, row["attempt"]))
            return True

    @staticmethod
    def _record_response(db, attempt, receipt, batch_id):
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
                db.execute("""UPDATE usage_attempts SET state='reported',reported=?,estimated_cost=NULL
                              WHERE attempt=?""", (amount, attempt))
                return
            if tuple(row)[1:8] != fields[:7] or (
                row["response_model"] is not None and row["response_model"] != fields[7]
            ):
                raise ValueError("Conflicting response for recorded inference")
            db.execute("""UPDATE usage_attempts SET response_model=COALESCE(response_model,?),
                          estimated_cost=COALESCE(estimated_cost,?) WHERE attempt=?""",
                       (*fields[7:], attempt))
            return
        if row["state"] not in {"reserved", "uncertain"}:
            raise ValueError("Released reservations cannot accept responses")
        db.execute("""UPDATE usage_attempts SET state=?,reported=?,request_id=?,batch_id=?,
                      input_tokens=?,output_tokens=?,total_tokens=?,latency_ms=?,
                      response_model=?,estimated_cost=? WHERE attempt=?""",
                   ("reported" if amount is not None else "unpriced", *fields, attempt))

    def record_admin_response(self, *, workspace, account, job, source, mode, receipt, timestamp, batch_id=None):
        attempt = f"admin:{workspace}:{job}"
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """INSERT INTO usage_attempts
                   (attempt,workspace,account,job,model,source,mode,day,created_at,state,estimate,role)
                   VALUES (?,?,?,?,?,?,?,?,?,'reserved',0,'admin') ON CONFLICT(attempt) DO NOTHING""",
                (attempt, workspace, account, job, receipt.get("model") or "unknown",
                 source, mode, self.day(timestamp), int(timestamp)),
            )
            self._record_response(db, attempt, receipt, batch_id)

    def summary(self, account=None):
        day = self.day(self.clock())
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            result = self.totals(db, day, account)
            if account is None:
                result["paused"] = bool(db.execute("SELECT paused FROM demo_control WHERE id=1").fetchone()[0])
            else:
                tomorrow = datetime.fromtimestamp(self.clock(), self.zone).date() + timedelta(days=1)
                result["resets_at"] = datetime.combine(tomorrow, datetime.min.time(), self.zone).isoformat()
                result["remaining_documents"] = max(0, self.settings.daily_files - result["documents_today"])
            return result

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
