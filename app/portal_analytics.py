"""Read-only reporting over the portal's existing workspace databases."""

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager
from decimal import DecimalException, localcontext

from app.execution_events import SCAN_RECHECK_SQL, safe_identifier, source_execution
from app.financial_normalization import (
    NormalizationError,
    format_decimal,
    format_money_label,
    normalize_currency,
    normalize_date_display,
    parse_money,
)
from app.invoice_policy import FAILED, PROCESSED, REVIEW


SOURCES = ("portal", "drive", "gmail", "unattributed")
ACTIVE = ("queued", "claimed", "submitting", "extracted")
OUTCOMES = {PROCESSED: "processed", REVIEW: "review", FAILED: "failed"}

# The earliest sighting is the ingestion source. Drive handoff never replaces it.
JOBS = f"""
WITH portal_seen AS (
    SELECT job_id,MIN(rowid) AS first_row,MIN(created_at) AS first_received
    FROM portal_documents GROUP BY job_id
), first_sighting AS (
    SELECT job_id,MIN(rowid) AS first_row FROM document_sightings s
    WHERE NOT (s.source='drive' AND EXISTS (
        SELECT 1 FROM json_each(:handoffs) h
        WHERE h.key=CAST(s.job_id AS TEXT) AND h.value=drive_trace(s.external_id)
    )) GROUP BY job_id
), drive_seen AS (
    SELECT DISTINCT job_id FROM drive_sightings WHERE :shared
), visible AS (
    SELECT j.id AS job_id,j.state,j.fence,
           CASE WHEN :shared AND drive.job_id IS NOT NULL AND s.source IS NOT 'portal'
                THEN 'drive-job:' || j.id ELSE COALESCE(d.document_id, 'drive-job:' || j.id) END AS document_id,
           COALESCE(CASE WHEN s.source='portal' OR drive.job_id IS NULL THEN d.created_at END,
                    (SELECT datetime(MIN(started_ms) / 1000, 'unixepoch')
                     FROM execution_events WHERE job=j.id)) AS created_at,
           COALESCE(
               (SELECT MIN(e.started_ms) FROM execution_events e
                WHERE e.job=j.id AND e.stage IN ('portal_upload','gmail_attachment','drive_read','queue')
                  AND e.started_ms IS NOT NULL),
               CASE WHEN seen.first_received IS NOT NULL
                    THEN CAST(strftime('%s', seen.first_received) AS INTEGER) * 1000 END,
               (SELECT MIN(CAST(strftime('%s', t.created_at) AS INTEGER) * 1000)
                FROM job_transitions t WHERE t.job_id=j.id AND t.next_state='queued')
           ) AS received_at_ms,
           COALESCE(
               (SELECT MIN(e.started_ms) FROM execution_events e
                WHERE e.job=j.id AND e.stage='claim' AND e.execution='job:' || j.id || ':' || j.fence
                  AND e.started_ms IS NOT NULL),
               (SELECT MAX(e.started_ms) FROM execution_events e
                WHERE e.job=j.id AND e.stage='claim' AND e.started_ms IS NOT NULL),
               (SELECT MAX(CAST(strftime('%s', t.created_at) AS INTEGER) * 1000)
                FROM job_transitions t WHERE t.job_id=j.id AND t.next_state='claimed' AND t.fence=j.fence),
               (SELECT MAX(CAST(strftime('%s', t.created_at) AS INTEGER) * 1000)
                FROM job_transitions t WHERE t.job_id=j.id AND t.next_state='claimed')
           ) AS processing_started_at_ms,
           CASE WHEN j.state IN ('extracted','routed') THEN COALESCE(
               (SELECT MIN(COALESCE(e.completed_ms, e.started_ms)) FROM execution_events e
                WHERE e.job=j.id AND e.stage='persisted' AND COALESCE(e.completed_ms, e.started_ms) IS NOT NULL),
               (SELECT MIN(COALESCE(e.completed_ms, e.started_ms)) FROM execution_events e
                WHERE e.job=j.id AND e.stage='decision' AND COALESCE(e.completed_ms, e.started_ms) IS NOT NULL),
               (SELECT MIN(CAST(strftime('%s', t.created_at) AS INTEGER) * 1000)
                FROM job_transitions t WHERE t.job_id=j.id AND t.next_state='extracted')
           ) ELSE NULL END AS processed_at_ms,
           CASE WHEN j.state='routed' THEN COALESCE(
               (SELECT MIN(COALESCE(e.completed_ms, e.started_ms)) FROM execution_events e
                WHERE e.job=j.id AND e.stage='completed' AND COALESCE(e.completed_ms, e.started_ms) IS NOT NULL),
               (SELECT MIN(CAST(strftime('%s', t.created_at) AS INTEGER) * 1000)
                FROM job_transitions t WHERE t.job_id=j.id AND t.next_state='routed')
           ) ELSE NULL END AS routed_at_ms,
           seen.first_received,
           (SELECT MAX(CAST(strftime('%s', pd.created_at) AS INTEGER) * 1000)
            FROM portal_documents pd WHERE pd.job_id=j.id) AS last_portal_ms,
           j.request_id,j.cost_ngn,
           json_extract(COALESCE(p.outcome_json,r.evidence_json,'{{}}'), '$.revalidation.revalidated_at') AS revalidated_at,
           EXISTS (SELECT 1 FROM administrator_drive_originals a WHERE a.job_id=j.id) AS original_available,
           COALESCE(s.source,'unattributed') AS original_source,
           d.filename AS portal_filename,w.name AS drive_filename,
           CASE WHEN json_extract(p.outcome_json,'$.batch_id') IS NOT NULL THEN 'batch'
                ELSE COALESCE(m.mode,'direct') END AS mode,
           COALESCE(p.outcome_json,r.evidence_json,'{{}}') AS outcome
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
      AND (:cutoff IS NULL OR (
            seen.first_received > :cutoff
        AND COALESCE(d.filename, '') != 'Expired document'
        AND COALESCE(json_extract(p.outcome_json, '$.retention_expired'), 0) != 1
      ))
), invoices AS (
    SELECT job_id,state,mode,
           CASE WHEN original_source='portal' THEN portal_filename
                ELSE COALESCE(drive_filename,portal_filename,'Drive invoice #' || job_id) END AS filename,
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
           json_extract(outcome,'$.receipt.extraction.due_date') AS due_date,
           COALESCE(json_extract(outcome,'$.decision.purchase_order_number'),
                    json_extract(outcome,'$.receipt.extraction.purchase_order_number')) AS purchase_order_number,
           COALESCE(json_extract(outcome,'$.decision.payment_reference'),
                    json_extract(outcome,'$.receipt.extraction.payment_reference')) AS payment_reference,
           json_extract(outcome,'$.decision.document_classification') AS document_classification,
           json_extract(outcome,'$.decision.tax_status') AS tax_status,
           json_extract(outcome,'$.decision.reason_codes') AS reason_codes_json,
           json_extract(outcome,'$.decision.findings') AS findings_json,
           json_extract(outcome,'$.decision.check_states') AS check_states_json,
           visible.received_at_ms,visible.processing_started_at_ms,visible.processed_at_ms,
           visible.routed_at_ms,visible.revalidated_at
    FROM visible
), intake_events AS (
    SELECT e.*, CASE
        WHEN e.stage='drive_link' THEN 'transfer'
        WHEN {SCAN_RECHECK_SQL} THEN 'recheck'
        WHEN e.source='drive' AND EXISTS (
            SELECT 1 FROM json_each(:handoffs) h
            WHERE h.key=CAST(e.job AS TEXT) AND h.value=e.execution
        ) THEN 'transfer'
        WHEN e.source='drive' AND NOT EXISTS (
            SELECT 1 FROM json_each(:handoffs) h WHERE h.key=CAST(e.job AS TEXT)
        ) AND EXISTS (
            SELECT 1 FROM execution_events h WHERE h.job=e.job AND h.stage='drive_intent'
              AND h.source IN ('portal','gmail')
        ) THEN 'unverified'
        WHEN e.source IN ('portal','gmail','drive') THEN 'duplicate'
        ELSE 'unverified' END AS category
    FROM execution_events e WHERE e.stage='duplicate' OR
        (e.stage='drive_link' AND e.source='drive' AND json_extract(e.metadata,'$.internal_transfer')=1)
)
"""
FIELDS = "job_id,state,filename,mode,source,destination,supplier_name,invoice_number,invoice_date,due_date,purchase_order_number,payment_reference,document_classification,tax_status,reason_codes_json,findings_json,check_states_json,currency,amount,received_at_ms,processing_started_at_ms,processed_at_ms,routed_at_ms,revalidated_at"
SEARCH = """instr(casefold(COALESCE(filename,'') || ' ' || COALESCE(supplier_name,'') || ' '
    || COALESCE(invoice_number,'') || ' ' || COALESCE(purchase_order_number,'') || ' '
    || COALESCE(payment_reference,'')),casefold(:q))>0"""


@contextmanager
def read_db(path):
    """Open an existing database without creating files or running schema setup."""
    if not path.is_file():
        yield None
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.create_function("casefold", 1, str.casefold, deterministic=True)
        db.create_function("drive_trace", 1, lambda value: source_execution("drive", value), deterministic=True)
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


def usage_breakdown(rows):
    """Summarize the same ledger snapshot for the platform and each role."""
    return {
        "platform": usage_totals(rows),
        "admin": usage_totals([row for row in rows if row["role"] == "admin"]),
        "reviewer": usage_totals([row for row in rows if row["role"] == "reviewer"]),
    }


def empty_metrics():
    return dict.fromkeys(("unique", "processed", "review", "failed", "queued", "active", "scheduled",
                          "uncertain", "awaiting_batch", "duplicate_sightings", "scan_rechecks",
                          "internal_transfers", "unverified_intake"), 0)


def record_amount(row):
    if row["ambiguous_value"]:
        return None
    currency = normalize_currency(row["currency"])
    if not currency:
        return None
    try:
        amount = parse_money(row["amount"], expected_currency=currency, allow_negative=False).amount
    except (NormalizationError, DecimalException, ValueError, TypeError):
        return None
    if abs(amount.adjusted()) > 100 or abs(amount.as_tuple().exponent) > 100:
        return None
    return currency, amount


def _enrich_row(row: dict) -> dict:
    try:
        codes = json.loads(row.pop("reason_codes_json", None) or "[]")
    except (TypeError, ValueError):
        codes = []
    try:
        findings = json.loads(row.pop("findings_json", None) or "[]")
    except (TypeError, ValueError):
        findings = []
    try:
        checks = json.loads(row.pop("check_states_json", None) or "null")
    except (TypeError, ValueError):
        checks = None
    from app.finding_registry import recommended_actions_from_findings
    review_reasons = [item.get("label") for item in findings if isinstance(item, dict) and item.get("label")]
    if not review_reasons and row.get("destination") == REVIEW:
        review_reasons = recommended_actions_from_findings([], codes)
    if row.get("destination") == REVIEW and row.get("document_classification") in {"SYNTHETIC", "SAMPLE"}:
        policy_reason = "The active synthetic document safety policy requires Human Review."
        if not any("synthetic document safety policy" in reason.lower() for reason in review_reasons):
            review_reasons.insert(0, policy_reason)
    row["reason_codes"] = codes
    row["review_reasons"] = review_reasons
    row["financial_validation"] = (
        "Failed" if isinstance(checks, dict) and "failed" in checks.values()
        else "Uncheckable" if not isinstance(checks, dict) or "uncheckable" in checks.values()
        else "Passed"
    )
    if "INVALID_AI_RESPONSE" in codes:
        row["financial_validation"] = "Uncheckable"
    row["document_classification_label"] = {
        "SYNTHETIC": "Synthetic", "SAMPLE": "Synthetic", "STANDARD": "Standard"
    }.get(row.get("document_classification") or "UNKNOWN", "Unknown")
    currency = normalize_currency(row.get("currency"))
    amount_raw = row.get("amount")
    normalized_amount = None
    if amount_raw is not None:
        try:
            normalized_amount = format_decimal(
                parse_money(amount_raw, expected_currency=currency, allow_negative=True).amount
            )
        except (NormalizationError, DecimalException, ValueError, TypeError):
            normalized_amount = None
    row["normalized_currency"] = currency
    row["normalized_amount"] = normalized_amount
    row["formatted_amount"] = format_money_label(currency or row.get("currency"), amount_raw) if amount_raw is not None else None
    row["display_invoice_date"] = normalize_date_display(row.get("invoice_date"), sibling_date=row.get("due_date"))
    row["display_due_date"] = normalize_date_display(row.get("due_date"), sibling_date=row.get("invoice_date"))
    return row


def page(rows, limit, offset):
    return {"records": [dict(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


class WorkspaceAnalytics:
    def __init__(self, path, *, shared=False, cutoff=None, journal=None):
        self.path = path
        handoffs = {}
        if shared and journal is not None:
            try:
                saved = json.loads(journal.read_bytes()).get("content_handoffs", {})
                handoffs = {key: source_execution("drive", value) for key, value in saved.items()
                            if key.isdecimal() and isinstance(value, str)}
            except (OSError, ValueError, AttributeError):
                pass
        self.scope = {"shared": shared, "cutoff": cutoff, "handoffs": json.dumps(handoffs)}

    def intake_history(self, job):
        with read_db(self.path) as db:
            rows = db.execute(JOBS + """
                SELECT i.source AS original_source,e.category,e.source,COUNT(e.id) AS count
                FROM invoices i LEFT JOIN intake_events e ON e.job=i.job_id
                WHERE i.job_id=:job GROUP BY i.source,e.category,e.source
            """, {**self.scope, "job": job}).fetchall() if db else []
        return {"original_source": rows[0]["original_source"] if rows else "unattributed",
                "counts": [dict(category=r["category"], source=r["source"], count=r["count"])
                           for r in rows if r["count"]]}

    def annotate_intake(self, events):
        ids = [event["id"] for event in events if event["stage"] == "duplicate"
               or event["metadata"].get("internal_transfer") is True]
        if ids:
            with read_db(self.path) as db:
                categories = dict(db.execute(JOBS + """
                    SELECT id,category FROM intake_events
                    WHERE id IN (SELECT value FROM json_each(:event_ids))
                """, {**self.scope, "event_ids": json.dumps(ids)})) if db else {}
            for event in events:
                if event["id"] in categories:
                    event["intake_category"] = categories[event["id"]]
        return events

    def deferrals(self):
        """Read-only map of currently queued job deferrals, safe on pre-migration databases."""
        with read_db(self.path) as db:
            if db is None:
                return {}
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_deferrals'"
            ).fetchone()
            if not exists:
                return {}
            rows = db.execute(JOBS + """
                SELECT d.job_id,d.code,d.scope,d.reason,d.deferred_at,d.updated_at
                FROM job_deferrals d JOIN invoices i ON i.job_id=d.job_id
                WHERE i.state='queued'
            """, self.scope).fetchall()
            return {row["job_id"]: dict(row) for row in rows}

    def deferred_counts(self):
        rows = self.deferrals()
        by_reason = defaultdict(int)
        for row in rows.values():
            by_reason[row["code"]] += 1
        return {"total": len(rows), "by_reason": dict(sorted(by_reason.items()))}

    def expired_count(self) -> int:
        """Non-sensitive aggregate count of retention-expired reviewer canonical records."""
        if self.scope["cutoff"] is None:
            return 0
        with read_db(self.path) as db:
            if db is None:
                return 0
            row = db.execute("""
                WITH portal_seen AS (
                    SELECT job_id, MIN(rowid) AS first_row, MIN(created_at) AS first_received
                    FROM portal_documents GROUP BY job_id
                )
                SELECT COUNT(*) AS cnt
                FROM invoice_jobs j
                JOIN portal_seen seen ON seen.job_id=j.id
                LEFT JOIN portal_documents d ON d.rowid=seen.first_row
                LEFT JOIN processing_outcomes p ON p.job_id=j.id
                WHERE seen.first_received <= :cutoff
                   OR COALESCE(d.filename, '') = 'Expired document'
                   OR COALESCE(json_extract(p.outcome_json, '$.retention_expired'), 0) = 1
            """, {"cutoff": self.scope["cutoff"]}).fetchone()
            return int(row["cnt"]) if row else 0

    def inventory(self):
        """Canonical rows for the portal and CSV, including retained expiry placeholders."""
        with read_db(self.path) as db:
            if db is None:
                return []
            rows = [dict(row) for row in db.execute(JOBS + f"""
                SELECT i.*,v.document_id,v.created_at,v.first_received,v.request_id,v.cost_ngn,
                       v.original_available,
                       MAX(
                           COALESCE(v.received_at_ms, 0),
                           COALESCE(v.last_portal_ms, 0),
                           COALESCE((SELECT MAX(e.started_ms) FROM intake_events e
                                     WHERE e.job=i.job_id AND e.category='duplicate'), 0)
                       ) AS last_seen_at_ms_raw,
                       (SELECT COUNT(*) FROM intake_events e WHERE e.job=i.job_id
                        AND e.category='duplicate') AS duplicate_sightings,
                       (SELECT COUNT(*) FROM intake_events e WHERE e.job=i.job_id
                        AND e.category='transfer') AS internal_transfers,
                       (SELECT COUNT(*) FROM intake_events e WHERE e.job=i.job_id
                        AND e.category='recheck') AS scan_rechecks
                FROM invoices i JOIN visible v USING (job_id) ORDER BY i.job_id DESC
            """, self.scope)]
        for row in rows:
            raw_last = row.pop("last_seen_at_ms_raw", 0)
            row["last_seen_at_ms"] = raw_last if raw_last else None
            _enrich_row(row)
        return rows

    def job_timestamps(self, job_id: int) -> dict:
        """Authoritative persisted lifecycle timestamps for one canonical job."""
        with read_db(self.path) as db:
            if db is None:
                return {}
            row = db.execute(JOBS + """
                SELECT v.received_at_ms, v.processing_started_at_ms, v.processed_at_ms,
                       v.routed_at_ms, v.revalidated_at,
                       MAX(
                           COALESCE(v.received_at_ms, 0),
                           COALESCE(v.last_portal_ms, 0),
                           COALESCE((SELECT MAX(e.started_ms) FROM intake_events e
                                     WHERE e.job=v.job_id AND e.category='duplicate'), 0)
                       ) AS last_seen_at_ms_raw
                FROM visible v WHERE v.job_id=:job
            """, {**self.scope, "job": job_id}).fetchone()
            if row is None:
                return {}
            raw_last = row["last_seen_at_ms_raw"]
            return {
                "received_at_ms": row["received_at_ms"],
                "processing_started_at_ms": row["processing_started_at_ms"],
                "processed_at_ms": row["processed_at_ms"],
                "routed_at_ms": row["routed_at_ms"],
                "last_seen_at_ms": raw_last if raw_last else None,
                "revalidated_at": row["revalidated_at"],
            }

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
                for row in db.execute(JOBS + f"""
                    SELECT e.source, CASE e.category WHEN 'recheck' THEN 'scan_rechecks'
                        WHEN 'transfer' THEN 'internal_transfers' WHEN 'unverified' THEN 'unverified_intake'
                        ELSE 'duplicate_sightings' END AS metric,COUNT(*) AS count FROM intake_events e
                    JOIN invoices i ON i.job_id=e.job
                    GROUP BY e.source,metric
                """, self.scope):
                    totals[row["metric"]] += row["count"]
                    channels.get(row["source"], channels["unattributed"])[row["metric"]] += row["count"]
        for source, metrics in (("all", totals), *channels.items()):
            metrics["values"] = {outcome: {currency: format(amount, "f")
                                          for currency, amount in values[source, outcome].items()}
                                 for outcome in ("processed", "review")}
            metrics["unavailable_values"] = {outcome: missing[source, outcome] for outcome in ("processed", "review")}
            metrics["usage"] = usage_totals(usage_rows if source == "all" else [
                row for row in usage_rows if (row["source"] if row["source"] in SOURCES else "unattributed") == source
            ])
        totals["expired_documents"] = self.expired_count()
        return {"totals": totals, "channels": channels}

    def invoices(self, limit, offset, q, source, status, destination, sort=""):
        order = {
            "processed_at_desc": "CASE WHEN processed_at_ms IS NULL THEN 1 ELSE 0 END, processed_at_ms DESC, job_id DESC",
            "processed_at_asc": "CASE WHEN processed_at_ms IS NULL THEN 1 ELSE 0 END, processed_at_ms ASC, job_id ASC",
        }.get(sort, "job_id DESC")
        rows = self.query(f"""
            SELECT {FIELDS} FROM invoices
            WHERE {SEARCH} AND (:source='' OR source=:source) AND (:state='' OR state=:state)
              AND (:destination='' OR destination=:destination)
            ORDER BY {order} LIMIT :size OFFSET :offset
        """, limit, offset, q=q, source=source, state=status, destination=destination)
        result = page(rows, limit, offset)
        for row in result["records"]:
            _enrich_row(row)
        return result

    def uploads(self, limit, offset):
        rows = self.query("""
            SELECT i.job_id,d.filename,d.created_at,i.mode,
                   CASE WHEN i.source='portal' AND d.rowid=seen.first_row
                        THEN 'original' ELSE 'duplicate' END AS category
            FROM invoices i JOIN portal_documents d USING(job_id)
            JOIN portal_seen seen USING(job_id)
            ORDER BY d.rowid DESC LIMIT :size OFFSET :offset
        """, limit, offset)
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

    def duplicates(self, limit, offset, q, source, category=""):
        rows = self.query(f"""
            SELECT i.job_id,i.filename,i.supplier_name,i.invoice_number,i.state,i.destination,
                   i.source AS original_source,e.source AS encounter_source,e.started_ms,e.code,
                   e.category
            FROM intake_events e JOIN invoices i ON i.job_id=e.job
            WHERE {SEARCH} AND (:source='' OR e.source=:source)
              AND (:category='' OR :category=e.category)
            ORDER BY e.id DESC LIMIT :size OFFSET :offset
        """, limit, offset, q=q, source=source, category=category)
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
                       a.source,a.execution,a.first_ms,e.started_ms,e.completed_ms,e.stage,e.status AS stage_status,
                       encounter.category AS intake_category
                FROM attempts a LEFT JOIN invoices i USING(job_id)
                JOIN execution_events e ON e.id=a.last_event
                LEFT JOIN intake_events encounter ON encounter.job=a.job_id AND encounter.execution=a.execution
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
