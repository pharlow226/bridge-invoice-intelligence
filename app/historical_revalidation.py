"""Operator-only, zero-inference versioned historical invoice revalidation utility.

Safe dry-run is the default and produces a versioned, machine-readable plan artifact
with a cryptographic plan_digest. Every --apply invocation MUST bind explicitly to a
reviewed dry-run plan (--plan-file) and its approved digest (--approve-plan-digest).

Transaction boundary:
- Preflight validates the complete reviewed plan across ALL target workspaces before any
  database write occurs.
- Within each workspace SQLite database (Administrator drive-state.sqlite or each Reviewer
  jobs.sqlite), all approved supplements and revalidation updates commit atomically inside
  one BEGIN IMMEDIATE transaction with per-row compare-and-swap (CAS) protection.
- Across separate SQLite databases, full cross-database atomicity is NOT claimed; instead,
  execution uses a recoverable per-workspace protocol with explicit per-workspace status,
  non-zero exit on partial failure, and safe idempotent continuation using the same plan.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from app.financial_normalization import (
    NormalizationError,
    extract_verified_pdf_discount,
    extract_verified_pdf_v3_supplement,
    format_decimal,
    normalize_currency,
    parse_money,
    parse_percentage,
)
from app.invoice_policy import VALIDATION_VERSION, add_business_duplicate, decide, synthetic_policy
from app.job_repository import InvoiceJobRepository
from app.portal_accounts import PortalAccounts
from app.portal_analytics import WorkspaceAnalytics, read_db
from app.runtime_settings import RuntimeSettings, flag
from app.usage_ledger import UsageLedger

PLAN_SCHEMA_VERSION = 2
RELEASE_COMMIT_PATTERN = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$", re.IGNORECASE)


class PlanValidationError(ValueError):
    """Raised when a reviewed revalidation plan fails integrity, freshness, or safety checks."""

    def __init__(self, message: str, *, reasons: list[str] | None = None):
        super().__init__(message)
        self.reasons = list(reasons or [message])


def _format_wat_ms(ms: int | None, zone: ZoneInfo) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=zone).strftime("%d %b %Y, %I:%M %p WAT")


def _decision_fingerprint(decision: dict) -> str:
    return hashlib.sha256(json.dumps(decision, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def _resolve_release_commit() -> str:
    """Return the full immutable release commit, using Coolify metadata in containers.

    Production containers do not contain `.git`; Coolify injects SOURCE_COMMIT at
    runtime. Local development may resolve the full current commit from Git.
    """
    env_commit = os.getenv("SOURCE_COMMIT")
    if env_commit is not None:
        candidate = env_commit.strip()
        if not RELEASE_COMMIT_PATTERN.fullmatch(candidate):
            raise PlanValidationError("SOURCE_COMMIT must contain a full 40- or 64-character Git commit hash.")
        return candidate.lower()
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=Path(__file__).resolve().parents[1],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        candidate = out.strip()
        if RELEASE_COMMIT_PATTERN.fullmatch(candidate):
            return candidate.lower()
    except Exception as exc:
        raise PlanValidationError("A full release commit identity is unavailable.") from exc
    raise PlanValidationError("A full release commit identity is unavailable.")


def _extraction_payload_sha256(raw_extraction: str | None) -> str | None:
    """Hash the exact persisted SQLite TEXT representation encoded as UTF-8.

    Do not parse or reserialize the JSON: insignificant whitespace and key order
    are part of this immutable source payload's identity.
    """
    if raw_extraction is None:
        return None
    if not isinstance(raw_extraction, str):
        raise PlanValidationError("Persisted extraction payload is not text.")
    return hashlib.sha256(raw_extraction.encode("utf-8")).hexdigest()


def compute_plan_digest(plan: dict) -> str:
    """Compute canonical SHA-256 digest of a revalidation plan excluding plan_digest itself."""
    body = {k: v for k, v in plan.items() if k != "plan_digest"}
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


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


def _discover_workspaces(root: Path, drive_state_file: Path | None, shared_admin: bool,
                         demo_email: str | None = None) -> list[dict]:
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
                "trusted_demo_context": bool(role == "reviewer" and demo_email and
                                             acc["email"].casefold() == demo_email.casefold()),
            })
    elif drive_state_file is not None and drive_state_file.with_suffix(".sqlite").is_file():
        targets.append({
            "role": "admin",
            "workspace": "admin",
            "db_path": drive_state_file.with_suffix(".sqlite"),
            "shared": True,
            "journal": drive_state_file,
            "trusted_demo_context": False,
        })
    targets.sort(key=lambda t: (t["role"], t["workspace"]))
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


def _normalize_supplement_for_compare(supplement: dict | None) -> dict | None:
    if not isinstance(supplement, dict):
        return None
    normalized = {
        "kind": supplement.get("kind") or "discount",
        "source": supplement.get("source"),
        "page": supplement.get("page"),
        "supporting_text": supplement.get("supporting_text"),
        "verification_method": supplement.get("verification_method"),
        "correction_version": int(supplement.get("correction_version") or 1),
    }
    for key in (
        "discounts", "discount_total", "tax_components", "tax_status",
        "purchase_order_number", "payment_reference",
        "document_classification_evidence", "date_disambiguation",
    ):
        if key in supplement and supplement[key] is not None:
            normalized[key] = supplement[key]
    return normalized


def _normalize_supplements_list(supplements: list[dict] | None) -> list[dict]:
    items = [
        _normalize_supplement_for_compare(s)
        for s in (supplements or ())
        if isinstance(s, dict)
    ]
    return sorted([i for i in items if i is not None], key=lambda s: str(s.get("kind") or ""))


def _verified_discount_matches_extraction(extraction: dict, supplement: dict) -> bool:
    """Allow a verified PDF supplement to clarify an uncheckable V2 discount only when it agrees."""
    try:
        currency = extraction.get("currency")
        extracted_total = parse_money(extraction.get("discount_total"), expected_currency=currency,
                                      allow_negative=False).amount
        verified_total = parse_money(supplement.get("discount_total"), expected_currency=currency,
                                     allow_negative=False).amount
        extracted_discounts = extraction.get("discounts")
        verified_discounts = supplement.get("discounts")
        if extracted_total != verified_total or not isinstance(extracted_discounts, list):
            return False
        if not isinstance(verified_discounts, list) or len(extracted_discounts) != len(verified_discounts):
            return False
        for extracted, verified in zip(extracted_discounts, verified_discounts):
            if not isinstance(extracted, dict) or not isinstance(verified, dict):
                return False
            extracted_amount = parse_money(extracted.get("amount"), expected_currency=currency,
                                           allow_negative=False).amount
            verified_amount = parse_money(verified.get("amount"), expected_currency=currency,
                                          allow_negative=False).amount
            if extracted_amount != verified_amount or extracted.get("application") != verified.get("application"):
                return False
            if extracted.get("kind") != verified.get("kind"):
                return False
            if extracted.get("kind") == "percentage":
                try:
                    extracted_rate = parse_percentage(extracted.get("rate"))
                except NormalizationError:
                    raw_rate = Decimal(str(extracted.get("rate")).strip())
                    if not raw_rate.is_finite() or raw_rate < 0 or raw_rate > 100:
                        return False
                    extracted_rate = raw_rate
                if extracted_rate != parse_percentage(verified.get("rate")):
                    return False
        return True
    except (NormalizationError, TypeError, ValueError):
        return False


def _merge_supplements(discount_supp: dict | None, v3_supp: dict | None) -> dict | None:
    if discount_supp is None and v3_supp is None:
        return None
    if discount_supp is not None and v3_supp is None:
        return discount_supp
    if v3_supp is not None and discount_supp is None:
        return v3_supp
    merged = dict(discount_supp)
    for key in (
        "tax_components", "tax_status", "purchase_order_number", "payment_reference",
        "document_classification_evidence", "date_disambiguation",
    ):
        if key in v3_supp and v3_supp[key] is not None:
            merged[key] = v3_supp[key]
    merged["supporting_text"] = f"{discount_supp['supporting_text']} | {v3_supp['supporting_text']}"[:480]
    return merged


def _evaluate_environment(
    *,
    root: Path,
    drive_state_file: Path | None,
    shared_admin: bool,
    allow_pdf_supplements: bool,
    enforce_reviewer_retention: bool,
    settings: RuntimeSettings,
    clock,
    extra_pdf_dirs: list[Path] | None,
) -> dict:
    """Read-only inspection of all workspaces producing the full deterministic revalidation plan."""
    release_commit = _resolve_release_commit()
    zone = ZoneInfo(settings.timezone)
    now = clock()
    usage_path = root / "usage.sqlite"
    usage = UsageLedger(usage_path, settings, clock) if usage_path.is_file() else None
    workspaces = _discover_workspaces(root, drive_state_file, shared_admin, settings.demo_email)

    extra_pdfs_by_hash: dict[str, bytes] = {}
    for directory in extra_pdf_dirs or ():
        if directory.is_dir():
            for pdf_path in directory.rglob("*.pdf"):
                try:
                    data = pdf_path.read_bytes()
                    extra_pdfs_by_hash[hashlib.sha256(data).hexdigest()] = data
                except OSError:
                    continue

    target_workspaces = [
        {
            "role": ws["role"],
            "workspace": ws["workspace"],
            "db_name": ws["db_path"].name,
            "shared": bool(ws["shared"]),
            "trusted_demo_context": bool(ws["trusted_demo_context"]),
        }
        for ws in workspaces
    ]
    canonical_inventory: list[dict] = []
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

                retention_expired = role == "reviewer" and _is_reviewer_expired(
                    row, outcome, now, settings.retention_hours, enforce_reviewer_retention,
                )
                extraction_sha256 = (
                    None if retention_expired else _extraction_payload_sha256(job_meta["extraction_json"])
                )
                canonical_inventory.append({
                    "role": role,
                    "workspace": workspace,
                    "job_id": jid,
                    "sha256": job_meta["sha256"],
                })

                if retention_expired:
                    summary_counts["skipped_retention_expired"] += 1
                    invoice_reports.append({
                        "workspace": workspace,
                        "role": role,
                        "job_id": jid,
                        "sha256": job_meta["sha256"],
                        "extraction_sha256": None,
                        "expected_outcome_digest": expected_outcome_digest,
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
                        "evidence": {"retention_expired": True},
                        "supplement_proposed": None,
                        "proposed_decision": None,
                        "historical_original_decision": None,
                        "current_decision": None,
                        "current_decision_digest": None,
                        "proposed_decision_digest": None,
                        "idempotency_key": None,
                        "additional_ai_required": False,
                        "changed": False,
                        "applied": False,
                    })
                    continue

                previous_decision = (outcome or {}).get("decision") or {}
                baseline_decision = (outcome or {}).get("original_decision") or previous_decision
                if job_meta["extraction_json"] is None or outcome is None or "receipt" not in outcome:
                    summary_counts["skipped_no_extraction"] += 1
                    invoice_reports.append({
                        "workspace": workspace,
                        "role": role,
                        "job_id": jid,
                        "sha256": job_meta["sha256"],
                        "extraction_sha256": extraction_sha256,
                        "expected_outcome_digest": expected_outcome_digest,
                        "supplier": row.get("supplier_name"),
                        "invoice_ref": row.get("invoice_number"),
                        "original_intake": row["source"],
                        "original_processed_at_wat": _format_wat_ms(row.get("processed_at_ms"), zone),
                        "eligibility": "skipped_no_extraction",
                        "original_findings": [],
                        "proposed_findings": [],
                        "original_destination": None,
                        "current_destination": row.get("destination"),
                        "proposed_destination": row.get("destination"),
                        "routing_change_required": False,
                        "original_value": row.get("amount"),
                        "normalized_value": row.get("normalized_amount"),
                        "original_cost_details": orig_receipt_cost,
                        "reconciled_cost_ledger": reconciled_cost,
                        "evidence": {"no_extraction": True},
                        "supplement_proposed": None,
                        "proposed_decision": None,
                        "historical_original_decision": None,
                        "current_decision": previous_decision,
                        "current_decision_digest": _decision_fingerprint(previous_decision),
                        "proposed_decision_digest": None,
                        "idempotency_key": None,
                        "additional_ai_required": False,
                        "changed": False,
                        "applied": False,
                    })
                    continue

                summary_counts["eligible"] += 1
                extraction = json.loads(job_meta["extraction_json"])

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

                existing_discount_supp = None
                existing_v3_supp = None
                supp_table = ro_db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='extraction_supplements'"
                ).fetchone()
                if supp_table:
                    for kind_name in ("discount", "v3_evidence"):
                        s_row = ro_db.execute(
                            """SELECT id, kind, source, page, supporting_text, verification_method,
                                      correction_version, payload_json, recorded_at
                               FROM extraction_supplements
                               WHERE job_id=? AND kind=? AND sha256=?
                               ORDER BY correction_version DESC, id DESC LIMIT 1""",
                            (jid, kind_name, job_meta["sha256"]),
                        ).fetchone()
                        if s_row:
                            loaded = {
                                "id": s_row["id"],
                                "kind": s_row["kind"],
                                "source": s_row["source"],
                                "page": s_row["page"],
                                "supporting_text": s_row["supporting_text"],
                                "verification_method": s_row["verification_method"],
                                "correction_version": s_row["correction_version"],
                                "recorded_at": s_row["recorded_at"],
                                **json.loads(s_row["payload_json"]),
                            }
                            if kind_name == "discount":
                                existing_discount_supp = loaded
                            else:
                                existing_v3_supp = loaded

                proposed_discount_supp = existing_discount_supp
                proposed_v3_supp = existing_v3_supp
                new_supplements_to_save: list[dict] = []
                is_v1_extraction = (
                    extraction.get("contract_version") not in (2, 3)
                    and "discounts" not in extraction
                    and "discount_total" not in extraction
                )
                has_ambiguous_v2_discount = (
                    extraction.get("contract_version") == 2
                    and isinstance(extraction.get("discounts"), list)
                    and bool(extraction.get("discounts"))
                    and extraction.get("discount_total") is not None
                    and (previous_decision.get("check_states") or {}).get("discount_matches") == "uncheckable"
                )
                if (
                    proposed_discount_supp is None
                    and allow_pdf_supplements
                    and (is_v1_extraction or has_ambiguous_v2_discount)
                    and pdf_bytes is not None
                ):
                    extracted_disc = extract_verified_pdf_discount(
                        pdf_bytes, expected_currency=extraction.get("currency"),
                    )
                    v2_evidence_agrees = (
                        not has_ambiguous_v2_discount
                        or extracted_disc is not None
                        and _verified_discount_matches_extraction(extraction, extracted_disc)
                    )
                    if extracted_disc is not None and v2_evidence_agrees:
                        proposed_discount_supp = {
                            "kind": "discount",
                            "source": "verified_pdf_text",
                            "correction_version": 1,
                            **extracted_disc,
                        }
                        new_supplements_to_save.append(proposed_discount_supp)
                        summary_counts["supplements_proposed"] += 1

                is_pre_v3_extraction = extraction.get("contract_version") != 3
                if (
                    proposed_v3_supp is None
                    and allow_pdf_supplements
                    and is_pre_v3_extraction
                    and pdf_bytes is not None
                ):
                    extracted_v3 = extract_verified_pdf_v3_supplement(
                        pdf_bytes, extraction=extraction, expected_currency=extraction.get("currency"),
                    )
                    if extracted_v3 is not None:
                        proposed_v3_supp = {
                            "kind": "v3_evidence",
                            "source": "verified_pdf_text",
                            "correction_version": 1,
                            **extracted_v3,
                        }
                        new_supplements_to_save.append(proposed_v3_supp)
                        summary_counts["supplements_proposed"] += 1

                merged_supplement = _merge_supplements(proposed_discount_supp, proposed_v3_supp)
                all_active_supplements = [
                    s for s in (proposed_discount_supp, proposed_v3_supp) if s is not None
                ]
                eff_synthetic_policy = synthetic_policy(
                    os.environ.get("INVOICE_SYNTHETIC_POLICY") or settings.synthetic_policy
                )

                new_decision = decide(
                    extraction,
                    supplement=merged_supplement,
                    document_bytes=pdf_bytes,
                    synthetic_policy_override=eff_synthetic_policy,
                    trusted_demo_context=bool(ws["trusted_demo_context"]),
                    canonical_document_sha256=job_meta["sha256"],
                )
                matching_jobs = baseline_decision.get("matching_jobs") or previous_decision.get("matching_jobs")
                if matching_jobs:
                    new_decision = add_business_duplicate(new_decision, matching_jobs)

                if role == "admin":
                    admin_proposed_dest[jid] = new_decision.get("folder")

                historical_original_dest = baseline_decision.get("folder")
                current_dest = previous_decision.get("folder")
                prop_dest = new_decision.get("folder")
                routing_changed = current_dest != prop_dest
                if routing_changed:
                    summary_counts["routing_changes_required"] += 1

                changed = (
                    _decision_fingerprint(previous_decision) != _decision_fingerprint(new_decision)
                    or bool(new_supplements_to_save)
                )
                if changed:
                    summary_counts["would_change"] += 1
                else:
                    summary_counts["already_current"] += 1

                norm_supps_list = _normalize_supplements_list(all_active_supplements)
                norm_supp = _normalize_supplement_for_compare(merged_supplement)
                supp_digest = hashlib.sha256(
                    json.dumps(norm_supps_list, sort_keys=True).encode("utf-8")
                ).hexdigest()[:16]
                dec_digest = _decision_fingerprint(new_decision)
                idem_key = hashlib.sha256(
                    f"{workspace}:{jid}:{job_meta['sha256']}:{extraction_sha256}:v{VALIDATION_VERSION}:{supp_digest}:{dec_digest}".encode("utf-8")
                ).hexdigest()

                evidence_payload = {
                    "sha256": job_meta["sha256"],
                    "extraction_sha256": extraction_sha256,
                    "pdf_verified": pdf_bytes is not None,
                    "supplement_source": merged_supplement["source"] if merged_supplement else None,
                    "supplement_text": merged_supplement["supporting_text"] if merged_supplement else None,
                    "supplement_kinds": [s["kind"] for s in norm_supps_list],
                    "synthetic_policy": eff_synthetic_policy,
                    "validation_version": VALIDATION_VERSION,
                }

                invoice_reports.append({
                    "workspace": workspace,
                    "role": role,
                    "job_id": jid,
                    "sha256": job_meta["sha256"],
                    "extraction_sha256": extraction_sha256,
                    "expected_outcome_digest": expected_outcome_digest,
                    "supplier": extraction.get("supplier_name"),
                    "invoice_ref": extraction.get("invoice_number"),
                    "original_intake": row["source"],
                    "original_processed_at_wat": _format_wat_ms(row.get("processed_at_ms"), zone),
                    "eligibility": "eligible",
                    "original_arithmetic": baseline_decision.get("arithmetic"),
                    "current_arithmetic": previous_decision.get("arithmetic"),
                    "proposed_arithmetic": new_decision.get("arithmetic"),
                    "proposed_check_states": new_decision.get("check_states"),
                    "original_reason_codes": baseline_decision.get("reason_codes", []),
                    "proposed_reason_codes": new_decision.get("reason_codes", []),
                    "original_findings": baseline_decision.get("reasons", []),
                    "current_findings": previous_decision.get("reasons", []),
                    "proposed_findings": new_decision.get("reasons", []),
                    "proposed_structured_findings": new_decision.get("findings", []),
                    "document_classification": new_decision.get("document_classification"),
                    "tax_status": new_decision.get("tax_status"),
                    "purchase_order_number": new_decision.get("purchase_order_number"),
                    "payment_reference": new_decision.get("payment_reference"),
                    "payment_restriction": new_decision.get("payment_restriction"),
                    "review_priority": new_decision.get("review_priority"),
                    "original_destination": historical_original_dest,
                    "current_destination": current_dest,
                    "proposed_destination": prop_dest,
                    "routing_change_required": routing_changed,
                    "original_value": extraction.get("total"),
                    "normalized_value": new_decision.get("normalized", {}).get("total"),
                    "original_cost_details": orig_receipt_cost,
                    "reconciled_cost_ledger": reconciled_cost,
                    "evidence": evidence_payload,
                    "supplement_proposed": norm_supp,
                    "supplements_proposed": norm_supps_list,
                    "supplement_is_new": bool(new_supplements_to_save),
                    "historical_original_decision": baseline_decision,
                    "current_decision": previous_decision,
                    "current_decision_digest": _decision_fingerprint(previous_decision),
                    "proposed_decision": new_decision,
                    "proposed_decision_digest": dec_digest,
                    "idempotency_key": idem_key,
                    "additional_ai_required": False,
                    "changed": changed,
                    "applied": False,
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

    plan = {
        "plan_schema_version": PLAN_SCHEMA_VERSION,
        "mode": "dry_run",
        "validation_version": VALIDATION_VERSION,
        "synthetic_policy": synthetic_policy(
            os.environ.get("INVOICE_SYNTHETIC_POLICY") or settings.synthetic_policy
        ),
        "release_commit": release_commit,
        "created_at_utc": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
        "executed_at_wat": datetime.fromtimestamp(now, tz=zone).strftime("%d %b %Y, %I:%M:%S %p WAT"),
        "target_workspaces": target_workspaces,
        "canonical_inventory": sorted(
            canonical_inventory, key=lambda x: (x["role"], x["workspace"], x["job_id"]),
        ),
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
    plan["plan_digest"] = compute_plan_digest(plan)
    return plan


def build_revalidation_plan(
    *,
    root: Path,
    drive_state_file: Path | None = None,
    shared_admin: bool = True,
    allow_pdf_supplements: bool = True,
    enforce_reviewer_retention: bool = True,
    settings: RuntimeSettings | None = None,
    clock=time.time,
    extra_pdf_dirs: list[Path] | None = None,
) -> dict:
    """Build a read-only, versioned revalidation plan artifact with plan_digest."""
    return _evaluate_environment(
        root=root,
        drive_state_file=drive_state_file,
        shared_admin=shared_admin,
        allow_pdf_supplements=allow_pdf_supplements,
        enforce_reviewer_retention=enforce_reviewer_retention,
        settings=settings or RuntimeSettings(),
        clock=clock,
        extra_pdf_dirs=extra_pdf_dirs,
    )


def apply_reviewed_plan(
    *,
    root: Path,
    plan: dict | None,
    approved_plan_digest: str | None,
    drive_state_file: Path | None = None,
    shared_admin: bool = True,
    allow_pdf_supplements: bool = True,
    enforce_reviewer_retention: bool = True,
    allow_routing_changes: bool = False,
    actor: str = "operator",
    settings: RuntimeSettings | None = None,
    clock=time.time,
    extra_pdf_dirs: list[Path] | None = None,
    _workspace_hook=None,
) -> dict:
    """Preflight and apply a reviewed dry-run plan with strict digest, freshness, and CAS checks.

    Never silently regenerates a different plan during apply. Preflights ALL workspaces before
    any write occurs, then commits each workspace SQLite database atomically in one BEGIN IMMEDIATE
    transaction and reports explicit per-workspace results for safe interruption recovery.
    """
    if not isinstance(plan, dict):
        raise PlanValidationError("A reviewed dry-run plan artifact is required for apply.")
    if not isinstance(approved_plan_digest, str) or not approved_plan_digest.strip():
        raise PlanValidationError("An explicit approved plan digest is required for apply.")
    approved_digest = approved_plan_digest.strip().lower()

    if plan.get("plan_schema_version") != PLAN_SCHEMA_VERSION:
        raise PlanValidationError(
            f"Unsupported plan_schema_version: {plan.get('plan_schema_version')!r} (expected {PLAN_SCHEMA_VERSION})"
        )
    if plan.get("validation_version") != VALIDATION_VERSION:
        raise PlanValidationError(
            f"Plan validation_version {plan.get('validation_version')!r} does not match engine version {VALIDATION_VERSION}"
        )

    executing_release = _resolve_release_commit()
    planned_release = plan.get("release_commit")
    if not isinstance(planned_release, str) or not RELEASE_COMMIT_PATTERN.fullmatch(planned_release):
        raise PlanValidationError("Reviewed plan is missing a valid full release commit identity.")
    if planned_release.lower() != executing_release:
        raise PlanValidationError(
            "Reviewed plan release commit does not match the executing application release.",
            reasons=[f"Plan release {planned_release.lower()} differs from executing release {executing_release}."],
        )

    recorded_digest = str(plan.get("plan_digest") or "").strip().lower()
    computed_digest = compute_plan_digest(plan)
    if not recorded_digest or computed_digest != recorded_digest:
        raise PlanValidationError(
            "Reviewed plan artifact digest mismatch (plan file was modified or corrupted)."
        )
    if approved_digest != recorded_digest:
        raise PlanValidationError(
            f"Approved plan digest {approved_digest} does not match plan_digest {recorded_digest}."
        )

    plan_invoices = plan.get("invoices")
    if not isinstance(plan_invoices, list):
        raise PlanValidationError("Reviewed plan is missing invoice entries.")

    if not allow_routing_changes:
        routing_changes = [
            f"{item.get('role')}:{item.get('workspace')}#{item.get('job_id')}"
            for item in plan_invoices
            if item.get("routing_change_required")
        ]
        if routing_changes or int((plan.get("summary") or {}).get("routing_changes_required") or 0) > 0:
            raise PlanValidationError(
                "Reviewed plan contains routing changes; explicit approval is required before applying.",
                reasons=[f"Unexpected routing changes: {', '.join(routing_changes) or 'summary>0'}"],
            )

    settings = settings or RuntimeSettings()
    zone = ZoneInfo(settings.timezone)
    now = clock()
    now_int = int(now)

    # Full read-only preflight across ALL workspaces before any write occurs.
    live = _evaluate_environment(
        root=root,
        drive_state_file=drive_state_file,
        shared_admin=shared_admin,
        allow_pdf_supplements=allow_pdf_supplements,
        enforce_reviewer_retention=enforce_reviewer_retention,
        settings=settings,
        clock=clock,
        extra_pdf_dirs=extra_pdf_dirs,
    )

    preflight_errors: list[str] = []
    if live["target_workspaces"] != plan.get("target_workspaces"):
        preflight_errors.append(
            f"Target workspace mismatch: expected {plan.get('target_workspaces')}, observed {live['target_workspaces']}"
        )
    if live["canonical_inventory"] != plan.get("canonical_inventory"):
        preflight_errors.append(
            "Canonical invoice inventory changed since dry-run (jobs added, removed, or document hashes changed)."
        )

    workspaces_by_key = {
        (ws["role"], ws["workspace"]): ws
        for ws in _discover_workspaces(root, drive_state_file, shared_admin, settings.demo_email)
    }
    live_by_key = {
        (item["role"], item["workspace"], item["job_id"]): item
        for item in live["invoices"]
    }
    plan_by_key = {
        (item["role"], item["workspace"], item["job_id"]): item
        for item in plan_invoices
    }

    if set(live_by_key) != set(plan_by_key):
        preflight_errors.append("Invoice set mismatch between reviewed plan and live workspaces.")

    if live.get("release_commit") != planned_release.lower():
        preflight_errors.append("Executing release identity changed during read-only preflight.")

    per_ws_plan_items: dict[tuple[str, str], list[dict]] = {
        (ws["role"], ws["workspace"]): [] for ws in live["target_workspaces"]
    }

    if not preflight_errors:
        for key, planned in sorted(plan_by_key.items()):
            current = live_by_key[key]
            role, workspace, jid = key
            ws_info = workspaces_by_key.get((role, workspace))
            if ws_info is None:
                preflight_errors.append(f"Workspace {role}:{workspace} unavailable on disk.")
                continue

            if current["sha256"] != planned["sha256"]:
                preflight_errors.append(f"{role}:{workspace}#{jid}: document SHA-256 changed since dry-run.")
                continue
            if current["eligibility"] != planned["eligibility"]:
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: retention/eligibility changed "
                    f"({planned['eligibility']} -> {current['eligibility']})."
                )
                continue
            planned_extraction_hash = planned.get("extraction_sha256")
            if planned["eligibility"] == "eligible" and (
                not isinstance(planned_extraction_hash, str)
                or not re.fullmatch(r"[0-9a-f]{64}", planned_extraction_hash)
            ):
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: reviewed plan has a missing or malformed extraction payload hash."
                )
                continue
            if current.get("extraction_sha256") != planned_extraction_hash:
                preflight_errors.append(f"{role}:{workspace}#{jid}: extraction payload changed since dry-run.")
                continue
            if planned["eligibility"] != "eligible" or not planned.get("changed"):
                continue

            current_decision_hash = planned.get("current_decision_digest")
            if (
                not isinstance(planned.get("current_decision"), dict)
                or not isinstance(current_decision_hash, str)
                or _decision_fingerprint(planned["current_decision"]) != current_decision_hash
            ):
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: reviewed plan current decision is missing or malformed."
                )
                continue

            idem_key = planned.get("idempotency_key")
            already_applied = False
            if idem_key:
                with read_db(ws_info["db_path"]) as ro_db:
                    if ro_db is not None:
                        has_table = ro_db.execute(
                            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='revalidation_history'"
                        ).fetchone()
                        if has_table:
                            already_applied = (
                                ro_db.execute(
                                    "SELECT 1 FROM revalidation_history WHERE idempotency_key=?",
                                    (idem_key,),
                                ).fetchone()
                                is not None
                            )

            if already_applied:
                # Safe idempotent replay / interruption recovery: verify live state matches target decision.
                if current["proposed_decision_digest"] != planned["proposed_decision_digest"]:
                    preflight_errors.append(
                        f"{role}:{workspace}#{jid}: already-applied record drifted from reviewed plan target."
                    )
                    continue
                if _normalize_supplements_list(current.get("supplements_proposed")) != _normalize_supplements_list(planned.get("supplements_proposed")):
                    preflight_errors.append(
                        f"{role}:{workspace}#{jid}: supplement evidence drifted from reviewed plan."
                    )
                    continue
                per_ws_plan_items[(role, workspace)].append({
                    "job_id": jid,
                    "workspace": workspace,
                    "expected_sha256": planned["sha256"],
                    "expected_extraction_sha256": planned["extraction_sha256"],
                    "expected_outcome_digest": planned["expected_outcome_digest"],
                    "validation_version": VALIDATION_VERSION,
                    "new_decision": planned["proposed_decision"],
                    "evidence": {
                        **(planned.get("evidence") or {}),
                        "actor": actor,
                        "approved_plan_digest": recorded_digest,
                    },
                    "idempotency_key": idem_key,
                    "supplement": planned.get("supplement_proposed"),
                    "supplements": planned.get("supplements_proposed"),
                })
                continue

            if current.get("current_decision_digest") != current_decision_hash:
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: current persisted decision changed since dry-run."
                )
                continue

            # Not yet applied: outcome digest, supplement, and proposed decision MUST match reviewed plan strictly.
            if current["expected_outcome_digest"] != planned["expected_outcome_digest"]:
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: processing outcome changed since dry-run (stale plan)."
                )
                continue
            if _normalize_supplements_list(current.get("supplements_proposed")) != _normalize_supplements_list(planned.get("supplements_proposed")):
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: unreviewed or modified supplement detected."
                )
                continue
            if current["proposed_decision_digest"] != planned["proposed_decision_digest"]:
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: proposed decision drifted from reviewed plan."
                )
                continue
            if current["routing_change_required"] and not allow_routing_changes:
                preflight_errors.append(
                    f"{role}:{workspace}#{jid}: unexpected routing change detected during preflight."
                )
                continue

            per_ws_plan_items[(role, workspace)].append({
                "job_id": jid,
                "workspace": workspace,
                "expected_sha256": planned["sha256"],
                "expected_extraction_sha256": planned["extraction_sha256"],
                "expected_outcome_digest": planned["expected_outcome_digest"],
                "validation_version": VALIDATION_VERSION,
                "new_decision": planned["proposed_decision"],
                "evidence": {
                    **(planned.get("evidence") or {}),
                    "actor": actor,
                    "approved_plan_digest": recorded_digest,
                },
                "idempotency_key": idem_key,
                "supplement": planned.get("supplement_proposed"),
                "supplements": planned.get("supplements_proposed"),
            })

    if preflight_errors:
        raise PlanValidationError(
            "Reviewed revalidation plan failed preflight checks; zero database writes were performed.",
            reasons=preflight_errors,
        )

    # Step C: Execute one atomic BEGIN IMMEDIATE transaction per SQLite workspace database.
    per_workspace_results: list[dict] = []
    total_applied = 0
    total_already_current = 0
    total_supplements_recorded = 0
    failed_workspaces = 0

    for ws_meta in live["target_workspaces"]:
        key = (ws_meta["role"], ws_meta["workspace"])
        ws_info = workspaces_by_key[key]
        ws_items = per_ws_plan_items[key]
        if not ws_items:
            per_workspace_results.append({
                "role": ws_meta["role"],
                "workspace": ws_meta["workspace"],
                "db_name": ws_meta["db_name"],
                "status": "no_changes",
                "applied": 0,
                "already_current": 0,
                "supplements_recorded": 0,
                "applied_jobs": [],
                "already_current_jobs": [],
                "error": None,
            })
            continue
        try:
            if _workspace_hook is not None:
                _workspace_hook(ws_meta["role"], ws_meta["workspace"], ws_info["db_path"])
            repo = InvoiceJobRepository(ws_info["db_path"])
            ws_res = repo.apply_workspace_revalidation_plan(ws_items, revalidated_at=now_int)
            total_applied += ws_res["applied"]
            total_already_current += ws_res["already_current"]
            total_supplements_recorded += ws_res["supplements_recorded"]
            ws_status = "applied" if ws_res["applied"] > 0 else "already_current"
            per_workspace_results.append({
                "role": ws_meta["role"],
                "workspace": ws_meta["workspace"],
                "db_name": ws_meta["db_name"],
                "status": ws_status,
                **ws_res,
                "error": None,
            })
        except Exception as exc:
            failed_workspaces += 1
            per_workspace_results.append({
                "role": ws_meta["role"],
                "workspace": ws_meta["workspace"],
                "db_name": ws_meta["db_name"],
                "status": "failed",
                "applied": 0,
                "already_current": 0,
                "supplements_recorded": 0,
                "applied_jobs": [],
                "already_current_jobs": [],
                "error": str(exc),
            })

    if failed_workspaces > 0:
        overall_status = "partially_applied" if (total_applied > 0 or total_already_current > 0) else "failed"
    elif total_applied > 0:
        overall_status = "applied"
    else:
        overall_status = "already_current"

    summary = dict(plan["summary"])
    summary["applied"] = total_applied
    summary["already_current"] = total_already_current
    summary["supplements_recorded"] = total_supplements_recorded
    summary["would_change"] = 0 if overall_status in ("applied", "already_current") else summary["would_change"]
    summary["bridge_calls"] = 0
    summary["additional_expenditure_ngn"] = "0.00"

    return {
        "plan_schema_version": PLAN_SCHEMA_VERSION,
        "mode": "apply",
        "overall_status": overall_status,
        "transaction_boundary": "per_workspace_sqlite_atomic",
        "cross_database_atomicity_note": (
            "Each workspace SQLite database commits all planned changes atomically inside one "
            "BEGIN IMMEDIATE transaction with per-row CAS protection. Separate Administrator and "
            "Reviewer SQLite files do not share a two-phase distributed commit; if any workspace "
            "fails, overall_status is 'partially_applied' or 'failed' and re-running the exact "
            "same reviewed plan recovers idempotently."
        ),
        "actor": actor,
        "approved_plan_digest": recorded_digest,
        "validation_version": VALIDATION_VERSION,
        "release_commit": _resolve_release_commit(),
        "executed_at_wat": datetime.fromtimestamp(now, tz=zone).strftime("%d %b %Y, %I:%M:%S %p WAT"),
        "per_workspace_results": per_workspace_results,
        "summary": summary,
        "financial_reconciliation": live["financial_reconciliation"],
    }


def revalidate_all(
    *,
    root: Path,
    drive_state_file: Path | None = None,
    shared_admin: bool = True,
    apply: bool = False,
    plan: dict | None = None,
    approved_plan_digest: str | None = None,
    allow_pdf_supplements: bool = True,
    enforce_reviewer_retention: bool = True,
    allow_routing_changes: bool = False,
    actor: str = "operator",
    settings: RuntimeSettings | None = None,
    clock=time.time,
    extra_pdf_dirs: list[Path] | None = None,
) -> dict:
    """Entry point preserving dry-run default while enforcing reviewed plan binding on apply."""
    if not apply:
        return build_revalidation_plan(
            root=root,
            drive_state_file=drive_state_file,
            shared_admin=shared_admin,
            allow_pdf_supplements=allow_pdf_supplements,
            enforce_reviewer_retention=enforce_reviewer_retention,
            settings=settings,
            clock=clock,
            extra_pdf_dirs=extra_pdf_dirs,
        )
    return apply_reviewed_plan(
        root=root,
        plan=plan,
        approved_plan_digest=approved_plan_digest,
        drive_state_file=drive_state_file,
        shared_admin=shared_admin,
        allow_pdf_supplements=allow_pdf_supplements,
        enforce_reviewer_retention=enforce_reviewer_retention,
        allow_routing_changes=allow_routing_changes,
        actor=actor,
        settings=settings,
        clock=clock,
        extra_pdf_dirs=extra_pdf_dirs,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(os.getenv("PORTAL_DATA_DIR") or "/data/portal"))
    parser.add_argument("--drive-state-file", type=Path, default=Path(os.getenv("DRIVE_STATE_FILE") or "/data/drive-state.json"))
    parser.add_argument("--plan-out", type=Path, help="Optional path to write the dry-run plan JSON artifact (0600 permissions).")
    parser.add_argument("--apply", action="store_true", help="Apply an explicitly reviewed dry-run plan (requires --plan-file and --approve-plan-digest).")
    parser.add_argument("--plan-file", type=Path, help="Path to the reviewed dry-run plan JSON artifact (required with --apply).")
    parser.add_argument("--approve-plan-digest", type=str, help="Expected 64-hex SHA-256 plan_digest of the reviewed plan (required with --apply).")
    parser.add_argument("--actor", type=str, default="operator", help="Operator attribution label recorded in revalidation_history.evidence_json.")
    parser.add_argument("--allow-routing-changes", action="store_true", help="Explicitly permit applying a reviewed plan that includes destination routing changes.")
    parser.add_argument("--no-pdf-supplements", action="store_true", help="Disable Option A verified PDF discount supplements.")
    parser.add_argument("--extra-pdf-dir", type=Path, action="append", default=[], help="Optional read-only directory of hash-verified PDF copies.")
    args = parser.parse_args(argv)

    if args.apply:
        if args.plan_file is None or not args.approve_plan_digest:
            parser.error("--apply requires both --plan-file <path> and --approve-plan-digest <sha256>.")
        if args.plan_out is not None:
            parser.error("--plan-out is only supported in dry-run mode.")

    settings = RuntimeSettings.from_env() if os.getenv("ADMIN_EMAIL") else RuntimeSettings()
    shared_admin = flag(os.environ, "ADMIN_SHARED_DRIVE_QUEUE", True)

    if not args.apply:
        plan = build_revalidation_plan(
            root=args.root,
            drive_state_file=args.drive_state_file,
            shared_admin=shared_admin,
            allow_pdf_supplements=not args.no_pdf_supplements,
            settings=settings,
            extra_pdf_dirs=args.extra_pdf_dir,
        )
        encoded = json.dumps(plan, indent=2, ensure_ascii=False)
        if args.plan_out is not None:
            args.plan_out.parent.mkdir(parents=True, exist_ok=True)
            args.plan_out.write_text(encoded, encoding="utf-8")
            try:
                os.chmod(args.plan_out, 0o600)
            except OSError:
                pass
        print(encoded)
        return 0

    try:
        plan_data = json.loads(args.plan_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"overall_status": "rejected", "error": f"Could not read reviewed plan file: {exc}"}, indent=2), file=sys.stderr)
        return 2

    try:
        result = apply_reviewed_plan(
            root=args.root,
            plan=plan_data,
            approved_plan_digest=args.approve_plan_digest,
            drive_state_file=args.drive_state_file,
            shared_admin=shared_admin,
            allow_pdf_supplements=not args.no_pdf_supplements,
            allow_routing_changes=args.allow_routing_changes,
            actor=args.actor,
            settings=settings,
            extra_pdf_dirs=args.extra_pdf_dir,
        )
    except PlanValidationError as exc:
        print(json.dumps({"overall_status": "rejected", "error": str(exc), "reasons": exc.reasons}, indent=2), file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["overall_status"] in ("applied", "already_current") else 2


if __name__ == "__main__":
    raise SystemExit(main())
