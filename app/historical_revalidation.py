"""Operator-only, zero-inference versioned historical invoice revalidation utility.

Safe dry-run is the default. Passing --apply persists hash-bound evidence supplements
and versioned revalidation_history audit records without modifying original AI
extractions, provider receipts, processing timestamps, usage records, or Drive folders.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from app.financial_normalization import (
    NormalizationError,
    extract_verified_pdf_discount,
    format_decimal,
    normalize_currency,
    parse_money,
)
from app.invoice_policy import VALIDATION_VERSION, add_business_duplicate, decide
from app.job_repository import InvoiceJobRepository
from app.portal_accounts import PortalAccounts
from app.portal_analytics import WorkspaceAnalytics, read_db
from app.runtime_settings import RuntimeSettings, flag
from app.usage_ledger import UsageLedger


def _format_wat_ms(ms: int | None, zone: ZoneInfo) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=zone).strftime("%d %b %Y, %I:%M %p WAT")


def _decision_fingerprint(decision: dict) -> str:
    return hashlib.sha256(json.dumps(decision, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def _is_reviewer_expired(row: dict, outcome: dict | None, now: float, retention_hours: int, enforce_retention: bool) -> bool:
    if outcome and outcome.get("retention_expired"):
        return True
    if row["filename"] == "Expired document":
        return True
    if not enforce_retention:
        return False
    first_received = row.get("first_received") or row.get("created_at")
    if not first_received:
        return False
    try:
        created = datetime.fromisoformat(first_received).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return False
    return created <= now - retention_hours * 3600


def _discover_workspaces(root: Path, drive_state_file: Path | None, shared_admin: bool) -> list[dict]:
    accounts_db = root / "accounts.sqlite"
    targets: list[dict] = []
    seen: set[tuple[str, str]] = set()
    if accounts_db.is_file():
        accounts = PortalAccounts(accounts_db, time.time).workspaces()
        for acc in accounts:
            role = acc["role"]
            is_shared = role == "admin" and shared_admin and drive_state_file is not None
            db_path = drive_state_file.with_suffix(".sqlite") if is_shared else root / acc["workspace"] / "jobs.sqlite"
            journal = drive_state_file if is_shared else None
            key = (role, str(db_path))
            if key in seen or not db_path.is_file():
                continue
            seen.add(key)
            targets.append({
                "role": role,
                "workspace": acc["workspace"],
                "db_path": db_path,
                "shared": is_shared,
                "journal": journal,
            })
    elif drive_state_file is not None and drive_state_file.with_suffix(".sqlite").is_file():
        targets.append({
            "role": "admin",
            "workspace": "admin",
            "db_path": drive_state_file.with_suffix(".sqlite"),
            "shared": True,
            "journal": drive_state_file,
        })
    return targets


def _legacy_gmail_value_ngn(records: list[dict]) -> tuple[Decimal, int]:
    """Reproduce f0062fe raw-Decimal Gmail Human Review aggregate for before/after comparison."""
    total = Decimal("0")
    unavailable = 0
    for rec in records:
        if rec["source"] != "gmail" or rec["state"] != "routed" or rec["destination"] != "04_Human_Review":
            continue
        cur = rec.get("currency")
        amt = rec.get("amount")
        if not isinstance(cur, str) or cur.strip().upper() != "NGN" or not isinstance(amt, str):
            unavailable += 1
            continue
        try:
            total += Decimal(amt)
        except Exception:
            unavailable += 1
    return total, unavailable


def _normalized_gmail_value_ngn(records: list[dict], proposed_destinations: dict[int, str | None]) -> tuple[Decimal, int]:
    total = Decimal("0")
    unavailable = 0
    for rec in records:
        dest = proposed_destinations.get(rec["job_id"], rec["destination"])
        if rec["source"] != "gmail" or rec["state"] != "routed" or dest != "04_Human_Review":
            continue
        cur = normalize_currency(rec.get("currency"))
        amt = rec.get("amount")
        if cur != "NGN" or amt is None:
            unavailable += 1
            continue
        try:
            total += parse_money(amt, expected_currency="NGN", allow_negative=False).amount
        except NormalizationError:
            unavailable += 1
    return total, unavailable


def revalidate_all(
    *,
    root: Path,
    drive_state_file: Path | None = None,
    shared_admin: bool = True,
    apply: bool = False,
    allow_pdf_supplements: bool = True,
    enforce_reviewer_retention: bool = True,
    settings: RuntimeSettings | None = None,
    clock=time.time,
    extra_pdf_dirs: list[Path] | None = None,
) -> dict:
    """Audit and optionally revalidate all canonical invoices across all workspaces with zero Bridge calls."""
    settings = settings or RuntimeSettings()
    zone = ZoneInfo(settings.timezone)
    now = clock()
    now_int = int(now)

    usage_path = root / "usage.sqlite"
    usage = UsageLedger(usage_path, settings, clock) if usage_path.is_file() else None
    workspaces = _discover_workspaces(root, drive_state_file, shared_admin)

    # Optional read-only hash-verified PDF lookup index for locally provided fixture copies
    # (never trusted unless exact SHA-256 matches invoice_jobs.sha256).
    extra_pdfs_by_hash: dict[str, bytes] = {}
    for directory in extra_pdf_dirs or ():
        if directory.is_dir():
            for pdf_path in directory.rglob("*.pdf"):
                try:
                    data = pdf_path.read_bytes()
                    extra_pdfs_by_hash[hashlib.sha256(data).hexdigest()] = data
                except OSError:
                    continue

    invoice_reports: list[dict] = []
    admin_records_raw: list[dict] = []
    admin_proposed_dest: dict[int, str | None] = {}
    summary_counts = {
        "canonical_total": 0,
        "admin_total": 0,
        "reviewer_total": 0,
        "eligible": 0,
        "skipped_retention_expired": 0,
        "skipped_no_extraction": 0,
        "would_change": 0,
        "applied": 0,
        "already_current": 0,
        "supplements_proposed": 0,
        "supplements_recorded": 0,
        "routing_changes_required": 0,
        "bridge_calls": 0,
        "additional_expenditure_ngn": "0.00",
    }

    for ws in workspaces:
        role = ws["role"]
        workspace = ws["workspace"]
        db_path = ws["db_path"]
        shared = ws["shared"]
        analytics = WorkspaceAnalytics(db_path, shared=shared, journal=ws["journal"])
        inventory = analytics.inventory()
        ledger_costs = (
            usage.workspace_job_costs(role=role, workspace=workspace, shared_admin=shared)
            if usage is not None else {}
        )
        repo = InvoiceJobRepository(db_path) if apply else None

        if role == "admin":
            admin_records_raw.extend(inventory)

        with read_db(db_path) as ro_db:
            if ro_db is None:
                continue
            for row in sorted(inventory, key=lambda r: r["job_id"]):
                jid = row["job_id"]
                summary_counts["canonical_total"] += 1
                if role == "admin":
                    summary_counts["admin_total"] += 1
                else:
                    summary_counts["reviewer_total"] += 1

                job_meta = ro_db.execute(
                    "SELECT sha256, state, extraction_json, request_id, cost_ngn FROM invoice_jobs WHERE id=?",
                    (jid,),
                ).fetchone()
                out_row = ro_db.execute(
                    "SELECT outcome_json FROM processing_outcomes WHERE job_id=?", (jid,),
                ).fetchone()
                raw_outcome_str = out_row["outcome_json"] if out_row else None
                outcome = json.loads(raw_outcome_str) if raw_outcome_str else None
                expected_outcome_digest = (
                    hashlib.sha256(raw_outcome_str.encode("utf-8")).hexdigest() if raw_outcome_str else None
                )

                cost_entry = ledger_costs.get(jid)
                reconciled_cost = (
                    cost_entry["reported_ngn"]
                    if (cost_entry and cost_entry["reported_ngn"] is not None)
                    else job_meta["cost_ngn"]
                )
                orig_receipt_cost = ((outcome or {}).get("receipt") or {}).get("cost_ngn")

                # Respect reviewer retention strictly: never reconstruct or mutate expired reviewer records.
                if role == "reviewer" and _is_reviewer_expired(
                    row, outcome, now, settings.retention_hours, enforce_reviewer_retention,
                ):
                    summary_counts["skipped_retention_expired"] += 1
                    invoice_reports.append({
                        "workspace": workspace,
                        "role": role,
                        "job_id": jid,
                        "sha256": job_meta["sha256"],
                        "supplier": "Expired document",
                        "invoice_ref": None,
                        "original_intake": row["source"],
                        "original_processed_at_wat": _format_wat_ms(row.get("processed_at_ms"), zone),
                        "eligibility": "skipped_retention_expired",
                        "original_findings": ["Retention-expired redacted placeholder"],
                        "proposed_findings": ["Retention-expired redacted placeholder (preserved untouched)"],
                        "original_destination": None,
                        "proposed_destination": None,
                        "routing_change_required": False,
                        "original_value": None,
                        "normalized_value": None,
                        "original_cost_details": orig_receipt_cost,
                        "reconciled_cost_ledger": reconciled_cost,
                        "evidence": "24-hour reviewer retention policy; original PDF and extraction redacted.",
                        "supplement_proposed": None,
                        "additional_ai_required": False,
                        "changed": False,
                        "applied": False,
                    })
                    continue

                if job_meta["extraction_json"] is None or outcome is None or "receipt" not in outcome:
                    summary_counts["skipped_no_extraction"] += 1
                    invoice_reports.append({
                        "workspace": workspace,
                        "role": role,
                        "job_id": jid,
                        "sha256": job_meta["sha256"],
                        "supplier": row.get("supplier_name"),
                        "invoice_ref": row.get("invoice_number"),
                        "original_intake": row["source"],
                        "original_processed_at_wat": _format_wat_ms(row.get("processed_at_ms"), zone),
                        "eligibility": "skipped_no_extraction",
                        "original_findings": [],
                        "proposed_findings": [],
                        "original_destination": row.get("destination"),
                        "proposed_destination": row.get("destination"),
                        "routing_change_required": False,
                        "original_value": row.get("amount"),
                        "normalized_value": row.get("normalized_amount"),
                        "original_cost_details": orig_receipt_cost,
                        "reconciled_cost_ledger": reconciled_cost,
                        "evidence": "No retained extraction payload available.",
                        "supplement_proposed": None,
                        "additional_ai_required": False,
                        "changed": False,
                        "applied": False,
                    })
                    continue

                summary_counts["eligible"] += 1
                extraction = json.loads(job_meta["extraction_json"])
                previous_decision = outcome.get("decision") or {}
                baseline_decision = outcome.get("original_decision") or previous_decision

                # Locate SHA-256-verified original PDF bytes (workspace-scoped only!).
                pdf_bytes: bytes | None = None
                if role == "admin":
                    adm_orig = ro_db.execute(
                        "SELECT document FROM administrator_drive_originals WHERE job_id=?", (jid,),
                    ).fetchone()
                    if adm_orig and adm_orig[0] and hashlib.sha256(adm_orig[0]).hexdigest() == job_meta["sha256"]:
                        pdf_bytes = adm_orig[0]
                if pdf_bytes is None:
                    port_orig = ro_db.execute(
                        "SELECT document FROM portal_documents WHERE job_id=? AND length(document)>0 ORDER BY rowid ASC LIMIT 1",
                        (jid,),
                    ).fetchone()
                    if port_orig and port_orig[0] and hashlib.sha256(port_orig[0]).hexdigest() == job_meta["sha256"]:
                        pdf_bytes = port_orig[0]
                if pdf_bytes is None and job_meta["sha256"] in extra_pdfs_by_hash:
                    pdf_bytes = extra_pdfs_by_hash[job_meta["sha256"]]

                # Load any existing persisted discount supplement or extract Option A verified PDF supplement.
                existing_supplement = None
                supp_table = ro_db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='extraction_supplements'"
                ).fetchone()
                if supp_table:
                    s_row = ro_db.execute(
                        """SELECT id, source, page, supporting_text, verification_method,
                                  correction_version, payload_json, recorded_at
                           FROM extraction_supplements
                           WHERE job_id=? AND kind='discount' AND sha256=?
                           ORDER BY correction_version DESC, id DESC LIMIT 1""",
                        (jid, job_meta["sha256"]),
                    ).fetchone()
                    if s_row:
                        existing_supplement = {
                            "id": s_row["id"],
                            "source": s_row["source"],
                            "page": s_row["page"],
                            "supporting_text": s_row["supporting_text"],
                            "verification_method": s_row["verification_method"],
                            "correction_version": s_row["correction_version"],
                            "recorded_at": s_row["recorded_at"],
                            **json.loads(s_row["payload_json"]),
                        }

                proposed_supplement = existing_supplement
                new_supplement_to_save = None
                is_v1_extraction = extraction.get("contract_version") != 2 and "discounts" not in extraction and "discount_total" not in extraction
                if (
                    proposed_supplement is None
                    and allow_pdf_supplements
                    and is_v1_extraction
                    and pdf_bytes is not None
                ):
                    extracted_disc = extract_verified_pdf_discount(
                        pdf_bytes, expected_currency=extraction.get("currency"),
                    )
                    if extracted_disc is not None:
                        proposed_supplement = {
                            "source": "verified_pdf_text",
                            "correction_version": 1,
                            **extracted_disc,
                        }
                        new_supplement_to_save = proposed_supplement
                        summary_counts["supplements_proposed"] += 1

                # Re-run deterministic policy with verified PDF text + supplement (0 Bridge calls).
                new_decision = decide(
                    extraction,
                    supplement=proposed_supplement,
                    document_bytes=pdf_bytes,
                )
                # Preserve any prior business-duplicate match recorded on this invoice.
                matching_jobs = baseline_decision.get("matching_jobs") or previous_decision.get("matching_jobs")
                if matching_jobs:
                    new_decision = add_business_duplicate(new_decision, matching_jobs)

                if role == "admin":
                    admin_proposed_dest[jid] = new_decision.get("folder")

                orig_dest = previous_decision.get("folder")
                prop_dest = new_decision.get("folder")
                routing_changed = orig_dest != prop_dest
                if routing_changed:
                    summary_counts["routing_changes_required"] += 1

                changed = _decision_fingerprint(previous_decision) != _decision_fingerprint(new_decision) or bool(new_supplement_to_save)
                if changed:
                    summary_counts["would_change"] += 1
                else:
                    summary_counts["already_current"] += 1

                evidence_payload = {
                    "sha256": job_meta["sha256"],
                    "pdf_verified": pdf_bytes is not None,
                    "supplement_source": proposed_supplement["source"] if proposed_supplement else None,
                    "supplement_text": proposed_supplement["supporting_text"] if proposed_supplement else None,
                    "validation_version": VALIDATION_VERSION,
                }
                supp_digest = hashlib.sha256(
                    json.dumps(proposed_supplement or {}, sort_keys=True).encode("utf-8")
                ).hexdigest()[:16]
                idem_key = hashlib.sha256(
                    f"{workspace}:{jid}:{job_meta['sha256']}:v{VALIDATION_VERSION}:{supp_digest}:{_decision_fingerprint(new_decision)}".encode("utf-8")
                ).hexdigest()

                applied_flag = False
                if apply and repo is not None:
                    supplement_id = existing_supplement["id"] if existing_supplement else None
                    if new_supplement_to_save is not None:
                        supplement_id, created_supp = repo.save_supplement(
                            job_id=jid,
                            workspace=workspace,
                            sha256=job_meta["sha256"],
                            kind="discount",
                            source="verified_pdf_text",
                            page=new_supplement_to_save.get("page"),
                            supporting_text=new_supplement_to_save["supporting_text"],
                            verification_method=new_supplement_to_save["verification_method"],
                            payload={
                                "discounts": new_supplement_to_save["discounts"],
                                "discount_total": new_supplement_to_save["discount_total"],
                            },
                            recorded_at=now_int,
                            correction_version=1,
                        )
                        if created_supp:
                            summary_counts["supplements_recorded"] += 1
                    if changed:
                        _, applied_flag = repo.apply_revalidation(
                            job_id=jid,
                            workspace=workspace,
                            expected_sha256=job_meta["sha256"],
                            expected_outcome_digest=expected_outcome_digest,
                            validation_version=VALIDATION_VERSION,
                            revalidated_at=now_int,
                            new_decision=new_decision,
                            evidence=evidence_payload,
                            idempotency_key=idem_key,
                            supplement_id=supplement_id,
                        )
                        if applied_flag:
                            summary_counts["applied"] += 1

                invoice_reports.append({
                    "workspace": workspace,
                    "role": role,
                    "job_id": jid,
                    "sha256": job_meta["sha256"],
                    "supplier": extraction.get("supplier_name"),
                    "invoice_ref": extraction.get("invoice_number"),
                    "original_intake": row["source"],
                    "original_processed_at_wat": _format_wat_ms(row.get("processed_at_ms"), zone),
                    "eligibility": "eligible",
                    "original_arithmetic": baseline_decision.get("arithmetic"),
                    "proposed_arithmetic": new_decision.get("arithmetic"),
                    "proposed_check_states": new_decision.get("check_states"),
                    "original_reason_codes": baseline_decision.get("reason_codes", []),
                    "proposed_reason_codes": new_decision.get("reason_codes", []),
                    "original_findings": baseline_decision.get("reasons", []),
                    "proposed_findings": new_decision.get("reasons", []),
                    "payment_restriction": new_decision.get("payment_restriction"),
                    "review_priority": new_decision.get("review_priority"),
                    "original_destination": orig_dest,
                    "proposed_destination": prop_dest,
                    "routing_change_required": routing_changed,
                    "original_value": extraction.get("total"),
                    "normalized_value": new_decision.get("normalized", {}).get("total"),
                    "original_cost_details": orig_receipt_cost,
                    "reconciled_cost_ledger": reconciled_cost,
                    "evidence": evidence_payload,
                    "supplement_proposed": (
                        {
                            "source": proposed_supplement["source"],
                            "page": proposed_supplement.get("page"),
                            "supporting_text": proposed_supplement.get("supporting_text"),
                            "discount_total": proposed_supplement.get("discount_total"),
                        }
                        if proposed_supplement else None
                    ),
                    "additional_ai_required": False,
                    "changed": changed,
                    "applied": applied_flag,
                })

    gmail_before_ngn, gmail_unavail_before = _legacy_gmail_value_ngn(admin_records_raw)
    gmail_after_ngn, gmail_unavail_after = _normalized_gmail_value_ngn(admin_records_raw, admin_proposed_dest)

    usage_summary = {}
    if usage is not None:
        all_exp = usage.expenditure(period="all")["totals"]
        adm_exp = usage.expenditure(period="all", role="admin")["totals"]
        rev_exp = usage.expenditure(period="all", role="reviewer")["totals"]
        usage_summary = {
            "inference_attempts": all_exp["known_requests"],
            "platform_expenditure_ngn": format_decimal(Decimal(all_exp["reported_minor"]) / Decimal(100)),
            "admin_expenditure_ngn": format_decimal(Decimal(adm_exp["reported_minor"]) / Decimal(100)),
            "reviewer_expenditure_ngn": format_decimal(Decimal(rev_exp["reported_minor"]) / Decimal(100)),
            "total_tokens": all_exp["total_tokens"],
        }

    return {
        "mode": "apply" if apply else "dry_run",
        "validation_version": VALIDATION_VERSION,
        "executed_at_wat": datetime.fromtimestamp(now, tz=zone).strftime("%d %b %Y, %I:%M:%S %p WAT"),
        "summary": summary_counts,
        "financial_reconciliation": {
            **usage_summary,
            "gmail_review_value_before_ngn": format_decimal(gmail_before_ngn),
            "gmail_unavailable_before": gmail_unavail_before,
            "gmail_review_value_after_ngn": format_decimal(gmail_after_ngn),
            "gmail_unavailable_after": gmail_unavail_after,
            "additional_inference_cost_ngn": "0.00",
        },
        "invoices": invoice_reports,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(os.getenv("PORTAL_DATA_DIR") or "/data/portal"))
    parser.add_argument("--drive-state-file", type=Path, default=Path(os.getenv("DRIVE_STATE_FILE") or "/data/drive-state.json"))
    parser.add_argument("--apply", action="store_true", help="Persist verified supplements and versioned revalidation records (default is read-only dry-run).")
    parser.add_argument("--no-pdf-supplements", action="store_true", help="Disable Option A verified PDF discount supplements.")
    parser.add_argument("--extra-pdf-dir", type=Path, action="append", default=[], help="Optional read-only directory of hash-verified PDF copies.")
    args = parser.parse_args()

    settings = RuntimeSettings.from_env() if os.getenv("ADMIN_EMAIL") else RuntimeSettings()
    shared_admin = flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE", True)
    report = revalidate_all(
        root=args.root,
        drive_state_file=args.drive_state_file,
        shared_admin=shared_admin,
        apply=args.apply,
        allow_pdf_supplements=not args.no_pdf_supplements,
        settings=settings,
        extra_pdf_dirs=args.extra_pdf_dir,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
