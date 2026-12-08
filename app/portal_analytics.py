"""Read-only reporting over the portal's existing workspace databases."""

import re
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager
from decimal import DecimalException, localcontext

from app.execution_events import safe_identifier
from app.invoice_interpretation import decimal_value
from app.invoice_policy import FAILED, PROCESSED, REVIEW


SOURCES = ("portal", "drive", "gmail", "unattributed")
ACTIVE = ("queued", "claimed", "submitting", "extracted")
OUTCOMES = {PROCESSED: "processed", REVIEW: "review", FAILED: "failed"}

# The earliest sighting is the ingestion source. Drive handoff never replaces it.
JOBS = """
WITH portal_seen AS (
    SELECT job_id,MIN(rowid) AS first_row,MIN(created_at) AS first_received
    FROM portal_documents GROUP BY job_id
), first_sighting AS (
    SELECT job_id,MIN(rowid) AS first_row FROM document_sightings GROUP BY job_id
), drive_seen AS (
    SELECT DISTINCT job_id FROM drive_sightings WHERE :shared
), visible AS (
    SELECT j.id AS job_id,j.state,j.fence,
           COALESCE(s.source,'unattributed') AS original_source,
           d.filename AS portal_filename,w.name AS drive_filename,
           CASE WHEN json_extract(p.outcome_json,'$.batch_id') IS NOT NULL THEN 'batch'
                ELSE COALESCE(m.mode,'direct') END AS mode,
           COALESCE(p.outcome_json,r.evidence_json,'{}') AS outcome
    FROM invoice_jobs j
    LEFT JOIN portal_seen seen ON seen.job_id=j.id
    LEFT JOIN portal_documents d ON d.rowid=seen.first_row
    LEFT JOIN drive_seen drive ON drive.job_id=j.id
    LEFT JOIN first_sighting fs ON fs.job_id=j.id
    LEFT JOIN document_sightings s ON s.rowid=fs.first_row
    LEFT JOIN portal_processing_modes m ON m.job_id=j.id
    LEFT JOIN processing_outcomes p ON p.job_id=j.id
    LEFT JOIN imported_receipts r ON r.job_id=j.id
    LEFT JOIN demo_work w ON w.job_id=j.id
    WHERE (seen.job_id IS NOT NULL OR drive.job_id IS NOT NULL)
      AND (:cutoff IS NULL OR seen.first_received > :cutoff)
), invoices AS (
    SELECT job_id,state,mode,
           CASE WHEN original_source='portal' THEN portal_filename ELSE drive_filename END AS filename,
           CASE WHEN original_source IN ('portal','drive','gmail') THEN original_source
                ELSE 'unattributed' END AS source,
           json_extract(outcome,'$.decision.folder') AS destination,
           CASE WHEN state='submitting' AND mode='batch' THEN EXISTS (
              SELECT 1 FROM execution_events e WHERE e.job=visible.job_id AND e.stage='batch_active'
                AND e.execution='job:' || visible.job_id || ':' || visible.fence
           ) ELSE 0 END AS awaiting_batch,
           EXISTS (SELECT 1 FROM json_each(outcome,'$.receipt.extraction.ambiguous_fields')
                   WHERE CASE WHEN type='object' THEN json_extract(value,'$.field') IN ('total','currency') ELSE 0 END) AS ambiguous_value,
           json_extract(outcome,'$.receipt.extraction.supplier_name') AS supplier_name,
           json_extract(outcome,'$.receipt.extraction.invoice_number') AS invoice_number,
           json_extract(outcome,'$.receipt.extraction.currency') AS currency,
           json_extract(outcome,'$.receipt.extraction.total') AS amount,
           json_extract(outcome,'$.receipt.extraction.invoice_date') AS invoice_date,
           json_extract(outcome,'$.receipt.extraction.due_date') AS due_date
    FROM visible
)
"""
FIELDS = "job_id,state,filename,mode,source,destination,supplier_name,invoice_number,invoice_date,due_date,currency,amount"
SEARCH = """instr(casefold(COALESCE(filename,'') || ' ' || COALESCE(supplier_name,'') || ' '
    || COALESCE(invoice_number,'')),casefold(:q))>0"""


@contextmanager
def read_db(path):
    """Open an existing database without creating files or running schema setup."""
    if not path.is_file():
        yield None
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.create_function("casefold", 1, str.casefold, deterministic=True)
        yield db


def usage_totals(rows):
    fields = ("reported_minor", "estimated_minor", "input_tokens", "output_tokens", "total_tokens")
    result = {field: sum(values) if (values := [r[field] for r in rows if r[field] is not None]) else None
              for field in fields}
    result.update(
        direct_items=sum(r["known_requests"] for r in rows if r["mode"] == "direct"),
        batch_items=sum(r["known_requests"] for r in rows if r["mode"] == "batch"),
        unpriced_items=sum(r["known_requests"] - r["priced_documents"] for r in rows),
    )
    return result


def empty_metrics():
    return dict.fromkeys(("unique", "processed", "review", "failed", "queued", "active", "scheduled",
                          "uncertain", "awaiting_batch", "duplicate_sightings"), 0)


def record_amount(row):
    if row["ambiguous_value"]:
        return None
    currency = row["currency"]
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency.strip().upper()):
        return None
    try:
        amount = decimal_value(row["amount"])
    except (DecimalException, ValueError, TypeError):
        return None
    if abs(amount.adjusted()) > 100 or abs(amount.as_tuple().exponent) > 100:
        return None
    return currency.strip().upper(), amount


def page(rows, limit, offset):
    return {"records": [dict(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


class WorkspaceAnalytics:
    def __init__(self, path, *, shared=False, cutoff=None):
        self.path = path
        self.scope = {"shared": shared, "cutoff": cutoff}

    def overview(self, usage_rows):
        totals = empty_metrics()
        channels = {source: empty_metrics() for source in SOURCES}
        values = defaultdict(dict)
        missing = defaultdict(int)
        with read_db(self.path) as db, localcontext() as context:
            context.prec = 64
            if db is not None:
                # One read snapshot for invoice and event counts.
                db.execute("BEGIN")
                for row in db.execute(JOBS + """
                    SELECT state,mode,source,destination,COUNT(*) AS count,
                           SUM(awaiting_batch) AS awaiting_batch
                    FROM invoices GROUP BY state,mode,source,destination
                """, self.scope):
                    outcome = OUTCOMES.get(row["destination"]) if row["state"] == "routed" else None
                    count = row["count"]
                    for group in (totals, channels[row["source"]]):
                        group["unique"] += count
                        if outcome:
                            group[outcome] += count
                        group["queued"] += count if row["state"] == "queued" else 0
                        group["uncertain"] += count if row["state"] == "uncertain" else 0
                        group["active"] += count if row["state"] in ACTIVE[1:] else 0
                        group["scheduled"] += count if row["mode"] == "batch" and row["state"] in ACTIVE else 0
                        group["awaiting_batch"] += row["awaiting_batch"]
                for row in db.execute(JOBS + """
                    SELECT source,destination,currency,amount,ambiguous_value FROM invoices
                    WHERE state='routed' AND destination IN (:processed,:review)
                """, {**self.scope, "processed": PROCESSED, "review": REVIEW}):
                    outcome = OUTCOMES[row["destination"]]
                    amount = record_amount(row)
                    for source in ("all", row["source"]):
                        key = (source, outcome)
                        if amount is None:
                            missing[key] += 1
                        else:
                            currency, number = amount
                            previous = values[key].get(currency)
                            if previous is not None:
                                context.prec = max(previous.adjusted(), number.adjusted()) - min(
                                    previous.as_tuple().exponent, number.as_tuple().exponent
                                ) + 2
                                number += previous
                            values[key][currency] = number
                for row in db.execute(JOBS + """
                    SELECT e.source,COUNT(*) AS count FROM execution_events e
                    JOIN invoices i ON i.job_id=e.job
                    WHERE e.stage='duplicate' GROUP BY e.source
                """, self.scope):
                    totals["duplicate_sightings"] += row["count"]
                    channels.get(row["source"], channels["unattributed"])["duplicate_sightings"] += row["count"]
        for source, metrics in (("all", totals), *channels.items()):
            metrics["values"] = {outcome: {currency: format(amount, "f")
                                          for currency, amount in values[source, outcome].items()}
                                 for outcome in ("processed", "review")}
            metrics["unavailable_values"] = {outcome: missing[source, outcome] for outcome in ("processed", "review")}
            metrics["usage"] = usage_totals(usage_rows if source == "all" else [
                row for row in usage_rows if (row["source"] if row["source"] in SOURCES else "unattributed") == source
            ])
        return {"totals": totals, "channels": channels}

    def invoices(self, limit, offset, q, source, status, destination):
        rows = self.query(f"""
            SELECT {FIELDS} FROM invoices
            WHERE {SEARCH} AND (:source='' OR source=:source) AND (:state='' OR state=:state)
              AND (:destination='' OR destination=:destination)
            ORDER BY job_id DESC LIMIT :size OFFSET :offset
        """, limit, offset, q=q, source=source, state=status, destination=destination)
        return page(rows, limit, offset)

    def active(self, limit, offset):
        rows = self.query("""
            SELECT i.*,e.stage,e.status AS stage_status,e.started_ms,e.completed_ms,
                   CASE WHEN i.state='queued' THEN 'queued'
                        WHEN i.awaiting_batch THEN 'awaiting_batch' ELSE 'processing' END AS execution_state
            FROM invoices i LEFT JOIN execution_events e ON e.id=(
                SELECT MAX(id) FROM execution_events WHERE job=i.job_id AND stage!='duplicate'
            ) WHERE i.state IN ('queued','claimed','submitting','extracted')
            ORDER BY COALESCE(e.id,0) DESC,i.job_id DESC LIMIT :size OFFSET :offset
        """, limit, offset)
        return page(rows, limit, offset)

    def duplicates(self, limit, offset, q, source):
        rows = self.query(f"""
            SELECT i.job_id,i.filename,i.supplier_name,i.invoice_number,i.state,i.destination,
                   i.source AS original_source,e.source AS encounter_source,e.started_ms,e.code
            FROM execution_events e JOIN invoices i ON i.job_id=e.job
            WHERE e.stage='duplicate' AND {SEARCH} AND (:source='' OR e.source=:source)
            ORDER BY e.id DESC LIMIT :size OFFSET :offset
        """, limit, offset, q=q, source=source)
        return page(rows, limit, offset)

    def history(self, limit, offset, q, source, mode, outcome, start_ms, end_ms, operator_path=None, workspace=None, status=""):
        with read_db(self.path) as db:
            if db is None:
                return page([], limit, offset)
            if operator_path:
                db.execute("ATTACH DATABASE ? AS operator", (operator_path.resolve().as_uri() + "?mode=ro",))
            operators = """
                UNION ALL
                SELECT e.execution,NULL,MAX(e.id),MIN(e.started_ms),o.action
                FROM execution_events e JOIN operator.operator_requests o ON e.execution=o.id
                WHERE o.workspace=:workspace GROUP BY e.execution,o.action
            """ if operator_path else ""
            intake = """
                UNION ALL
                SELECT e.execution,NULL,MAX(e.id),MIN(e.started_ms),e.source
                FROM execution_events e WHERE e.job IS NULL
                  AND e.source IN ('drive','gmail') AND e.execution NOT LIKE 'op:%'
                  AND NOT EXISTS (SELECT 1 FROM execution_events x
                                  WHERE x.execution=e.execution AND x.job IS NOT NULL)
                GROUP BY e.execution,e.source
            """ if self.scope["shared"] else ""
            rows = db.execute(JOBS + f"""
                , attempts AS (
                    SELECT e.execution,i.job_id,MAX(e.id) AS last_event,MIN(e.started_ms) AS first_ms,
                           i.source
                    FROM execution_events e JOIN invoices i ON i.job_id=e.job
                    WHERE e.execution NOT LIKE 'op:%' GROUP BY e.execution,i.job_id
                    {operators}
                    {intake}
                )
                SELECT i.job_id,i.filename,i.mode,i.state,i.destination,i.supplier_name,i.invoice_number,
                       a.source,a.execution,a.first_ms,e.started_ms,e.completed_ms,e.stage,e.status AS stage_status
                FROM attempts a LEFT JOIN invoices i USING(job_id)
                JOIN execution_events e ON e.id=a.last_event
                WHERE {SEARCH} AND (:source='' OR a.source=:source) AND (:mode='' OR i.mode=:mode)
                  AND (:outcome='' OR (i.state='routed' AND i.destination=:outcome))
                  AND (:status='' OR e.status=:status)
                  AND (:start IS NULL OR a.first_ms>=:start) AND (:end IS NULL OR a.first_ms<:end)
                ORDER BY a.last_event DESC LIMIT :size OFFSET :offset
            """, {**self.scope, "size": limit + 1, "offset": offset, "q": q, "source": source,
                  "mode": mode, "outcome": outcome, "start": start_ms, "end": end_ms,
                  "workspace": workspace, "status": status}).fetchall()
        data = page(rows, limit, offset)
        for row in data["records"]:
            # Existing trace selection accepts job references and sanitized execution IDs.
            row["execution"] = safe_identifier(row["execution"]) or f"job:{row['job_id']}"
        return data

    def query(self, sql, limit, offset, **filters):
        with read_db(self.path) as db:
            if db is None:
                return []
            return db.execute(JOBS + sql, {**self.scope, **filters, "size": limit + 1, "offset": offset}).fetchall()

    def scans(self, requests_path, workspace, source, limit, offset):
        # Bounded upper slices are enough to merge both time-sorted sources.
        size = limit + offset + 1
        rows = []
        with read_db(requests_path) as db:
            if db is not None:
                for row in db.execute("""
                    SELECT state,requested,started,finished,count FROM operator_requests
                    WHERE workspace=? AND action=? ORDER BY requested DESC,rowid DESC LIMIT ?
                """, (workspace, source, size)):
                    rows.append({"started_ms": (row["started"] or row["requested"]) * 1000,
                                 "trigger": "manual", "status": row["state"],
                                 "duration_ms": (row["finished"] - row["started"]) * 1000
                                 if row["finished"] is not None and row["started"] is not None else None,
                                 "recorded_result_count": row["count"]})
        with read_db(self.path) as db:
            if db is not None:
                observations = db.execute("""
                    SELECT json_extract(metadata,'$.trigger_id') AS trigger_id,
                           MIN(started_ms) AS started_ms,
                           MAX(CASE WHEN stage='drive_scan' THEN duration_ms END) AS duration_ms,
                           MAX(CASE WHEN stage='drive_scan' THEN json_extract(metadata,'$.count') END) AS discovered
                    FROM execution_events WHERE source=? AND stage=?
                         AND json_extract(metadata,'$.trigger')='scheduled'
                         AND json_extract(metadata,'$.trigger_id') IS NOT NULL
                    GROUP BY trigger_id ORDER BY started_ms DESC,MAX(id) DESC LIMIT ?
                """, (source, "drive_scan" if source == "drive" else "gmail_query", size))
                rows.extend({"started_ms": row["started_ms"], "trigger": "scheduled", "status": "observed",
                             "duration_ms": row["duration_ms"], "discovered": row["discovered"]}
                            for row in observations)
        rows.sort(key=lambda row: row["started_ms"] or 0, reverse=True)
        return {**page(rows[offset:], limit, offset), "coverage": "recorded manual requests and partial scheduled observations"}

    def gmail_skipped(self, limit, offset):
        with read_db(self.path) as db:
            rows = [] if db is None else db.execute("""
                SELECT started_ms,code,json_extract(metadata,'$.trigger') AS trigger
                FROM execution_events WHERE source='gmail' AND stage='gmail_skip'
                    AND code IN ('INLINE_ATTACHMENT','UNSUPPORTED_ATTACHMENT','SIZE_LIMIT','INVALID_PDF',
                                 'IRRELEVANT_PDF','GMAIL_ALREADY_SEEN','ENCRYPTED_PDF_REVIEW',
                                 'MULTIPLE_INVOICES_REVIEW','RELEVANCE_REVIEW')
                ORDER BY id DESC LIMIT ? OFFSET ?
            """, (limit + 1, offset)).fetchall()
        return {**page(rows, limit, offset), "coverage": "recorded attachment skip events without mailbox identifiers"}
