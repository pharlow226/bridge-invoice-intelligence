"""Persist independently verified PDF observations separately from Bridge extraction."""

from app.financial_normalization import extract_verified_pdf_discount


def persist_verified_discount(jobs, *, job_id, workspace, sha256, document, extraction, recorded_at):
    """Save a canonical-hash-bound discount supplement idempotently.

    The provider extraction is never changed. If a newer parser result differs from an
    older supplement, it is recorded as a new correction version rather than overwriting it.
    """
    if not hasattr(jobs, "save_supplement") or not hasattr(jobs, "latest_discount_supplement"):
        return None
    evidence = extract_verified_pdf_discount(
        document, expected_currency=(extraction or {}).get("currency"),
    )
    if evidence is None:
        return (jobs.merged_evidence_supplement(job_id)
                if hasattr(jobs, "merged_evidence_supplement") else None)
    payload = {
        "discounts": evidence["discounts"],
        "discount_total": evidence["discount_total"],
    }
    existing = jobs.latest_discount_supplement(job_id)
    correction_version = 1
    if existing:
        if (not existing.get("integrity_error") and existing.get("sha256") == sha256
                and existing.get("source") == "verified_pdf_text"
                and existing.get("discounts") == payload["discounts"]
                and existing.get("discount_total") == payload["discount_total"]):
            return (jobs.merged_evidence_supplement(job_id)
                    if hasattr(jobs, "merged_evidence_supplement") else existing)
        version = existing.get("correction_version")
        correction_version = version + 1 if type(version) is int and version >= 1 else 2
    jobs.save_supplement(
        job_id=job_id,
        workspace=workspace,
        sha256=sha256,
        kind="discount",
        source="verified_pdf_text",
        page=evidence["page"],
        supporting_text=evidence["supporting_text"],
        verification_method=evidence["verification_method"],
        payload=payload,
        recorded_at=int(recorded_at),
        correction_version=correction_version,
    )
    return (jobs.merged_evidence_supplement(job_id)
            if hasattr(jobs, "merged_evidence_supplement") else jobs.latest_discount_supplement(job_id))
