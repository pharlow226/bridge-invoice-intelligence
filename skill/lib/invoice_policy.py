"""Versioned deterministic backend decisions over v1 and v2 Bridge extractions."""

import hashlib
import os
import re
import time
import unicodedata

from pydantic import ValidationError

from .financial_normalization import (
    classify_document,
    detect_not_payable_evidence,
    extract_pdf_pages,
    normalize_invoice_dates,
)
from .financial_validation import evaluate_financial_validation
from .finding_registry import make_finding, normalize_finding_label
from .invoice_contract import validate_extraction

stamp = time.time  # Replace app.execution_events dependency

PROCESSED = "03_Processed"
REVIEW = "04_Human_Review"
FAILED = "05_Failed"
VALIDATION_VERSION = 3
SYNTHETIC_POLICIES = {"review", "allow_demo"}


def synthetic_policy(value=None):
    """Validated INVOICE_SYNTHETIC_POLICY; any missing or invalid value safely defaults to review."""
    candidate = (os.environ.get("INVOICE_SYNTHETIC_POLICY") if value is None else value) or "review"
    candidate = str(candidate).strip().lower()
    return candidate if candidate in SYNTHETIC_POLICIES else "review"

# Match narrowly phrased observations. Unrecognised or negated text stays free-form.
OBSERVATIONS = {
    "not payable": ("NOT_PAYABLE_MARKING", "payment_restriction", "not_payable"),
    "proforma invoice": ("PROFORMA_DOCUMENT", "document_type", "proforma"),
    "pro forma invoice": ("PROFORMA_DOCUMENT", "document_type", "proforma"),
    "credit note": ("CREDIT_NOTE", "document_type", "credit_note"),
    "already paid": ("ALREADY_PAID", "stated_payment_status", "paid"),
    "paid": ("ALREADY_PAID", "stated_payment_status", "paid"),
    "partially paid": ("MODEL_REVIEW_REQUIRED", "stated_payment_status", "partially_paid"),
    "unpaid": ("MODEL_REVIEW_REQUIRED", "stated_payment_status", "unpaid"),
}


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def invoice_identity(raw):
    supplier = raw.get("supplier_name")
    number = raw.get("invoice_number")
    if isinstance(supplier, str) and isinstance(number, str):
        identity = normalize(supplier), normalize(number)
        if all(identity):
            return identity
    return None


def invalid_response(schema_errors=None):
    return {"version": 1, "validation_version": VALIDATION_VERSION, "folder": FAILED,
            "reason_codes": ["INVALID_AI_RESPONSE"],
            "reasons": ["Bridge returned an unusable structured response"],
            "schema_errors": schema_errors or [], "document_type": None,
            "stated_payment_status": None, "payment_restriction": None, "review_priority": None}


def decide(
    raw,
    observe=None,
    *,
    supplement=None,
    document_text=None,
    document_bytes=None,
    verified_restriction=None,
    require_document_evidence=False,
    synthetic_policy_override=None,
    trusted_demo_context=False,
    synthetic_demo_authorization=None,
    canonical_document_sha256=None,
):
    started = stamp()
    try:
        parsed, contract_version = validate_extraction(raw)
    except ValidationError as error:
        if observe:
            observe("schema", started=started, status="failed", code="INVALID_AI_RESPONSE")
        return invalid_response([
            {"path": list(item["loc"]), "type": item["type"]}
            for item in error.errors(include_input=False, include_context=False, include_url=False)
        ])

    if observe:
        observe("schema", started=started)
    started = stamp()
    observations = {"document_type": None, "stated_payment_status": None, "payment_restriction": None}
    reasons = list(parsed.review_reasons)
    codes = set()
    values = {field: set() for field in observations}
    restriction_evidence = []

    for reason in reasons:
        phrase = normalize(reason).strip(" .!\"'")
        phrase = re.sub(r'^(?:invoice|document) (?:is |contains(?: a)?(?: marking)? |marked )', '', phrase)
        phrase = re.sub(r' marking$', '', phrase).strip(" \"'")
        match = OBSERVATIONS.get(phrase)
        if match:
            code, field, value = match
            codes.add(code)
            values[field].add(value)
            if code == "NOT_PAYABLE_MARKING":
                restriction_evidence.append({"source": "model_observation", "text": reason})
            continue
        not_payable_hit = detect_not_payable_evidence(reason)
        if not_payable_hit:
            codes.add("NOT_PAYABLE_MARKING")
            values["payment_restriction"].add("not_payable")
            restriction_evidence.append({"source": "model_observation", "text": not_payable_hit})

    # Inspect verified original PDF text independently so payment restrictions never depend solely on model review_reasons.
    # A plain text argument has no verifiable provenance; only extract from original bytes here.
    resolved_text = None
    resolved_pages = []
    if document_bytes:
        resolved_pages = extract_pdf_pages(document_bytes)
        resolved_text = "\n".join(resolved_pages) if resolved_pages else None
    document_checked = False
    if resolved_text:
        document_checked = True
        pdf_hit = detect_not_payable_evidence(resolved_text)
        if pdf_hit:
            codes.add("NOT_PAYABLE_MARKING")
            values["payment_restriction"].add("not_payable")
            restriction_evidence.append({"source": "verified_pdf_text", "text": pdf_hit})
            if not any(detect_not_payable_evidence(r) for r in reasons):
                reasons.append(f"Document carries explicit not-payable marking: {pdf_hit}")
    elif isinstance(verified_restriction, dict) and verified_restriction.get("checked") is True:
        document_checked = True
        if verified_restriction.get("has_not_payable"):
            hit_text = str(verified_restriction.get("supporting_text") or "NOT PAYABLE")
            codes.add("NOT_PAYABLE_MARKING")
            values["payment_restriction"].add("not_payable")
            restriction_evidence.append({"source": "verified_pdf_text", "text": hit_text})
            if not any(detect_not_payable_evidence(r) for r in reasons):
                reasons.append(f"Document carries explicit not-payable marking: {hit_text}")
    if require_document_evidence and not document_checked:
        codes.add("AMBIGUOUS_FIELD")
        reasons.append("Verified source document payment-restriction evidence was unavailable")
    if isinstance(document_text, str) and detect_not_payable_evidence(document_text):
        hit = detect_not_payable_evidence(document_text)
        codes.add("NOT_PAYABLE_MARKING")
        values["payment_restriction"].add("not_payable")
        restriction_evidence.append({"source": "model_observation", "text": hit})

    semantic_exception = bool(codes)
    for field, detected in values.items():
        if len(detected) == 1:
            observations[field] = next(iter(detected))
        elif len(detected) > 1:
            codes.add("AMBIGUOUS_FIELD")
    if len(values["document_type"]) > 1 or any(
        normalize(item.field).replace(" ", "_") == "document_type" for item in parsed.ambiguous_fields
    ):
        codes.add("DOCUMENT_TYPE_UNCERTAIN")

    semantic_ms = stamp() - started
    started = stamp()
    evaluation = evaluate_financial_validation(
        raw, supplement=supplement, contract_version=contract_version,
    )
    arithmetic = evaluation["arithmetic"]
    check_states = evaluation["check_states"]
    if observe:
        observe("finance", started=started, metadata={"passed": bool(arithmetic) and all(arithmetic.values())})
    started = stamp()
    if any(not passed for check, passed in arithmetic.items() if check != "printed_arithmetic_checkable"):
        codes.add("ARITHMETIC_MISMATCH")
        reasons.append("Printed arithmetic did not pass all checks")
    if "printed_arithmetic_checkable" in arithmetic:
        codes.add("ARITHMETIC_UNCHECKABLE")
        reasons.append("Printed arithmetic could not be checked unambiguously")
    if evaluation["currency_conflicts"]:
        codes.add("AMBIGUOUS_FIELD")
        reasons.append("Conflicting currency symbols or codes appear across monetary fields")
    if evaluation["discount_status"] == "ambiguous":
        codes.add("AMBIGUOUS_FIELD")
        reasons.append("Document discount treatment is ambiguous and requires human review")

    # Independent explicit required-field checks (including supplier_tax_id and due_date explicitly).
    supp_components = (supplement or {}).get("tax_components") if isinstance(supplement, dict) else None
    components_present = bool(getattr(parsed, "tax_components", None) or supp_components)
    supp_tax_status = (supplement or {}).get("tax_status") if isinstance(supplement, dict) else None
    tax_exempt_declared = (getattr(parsed, "tax_status", None) or supp_tax_status) == "exempt"
    missing_core = (
        not all((parsed.supplier_name, parsed.invoice_number, parsed.currency,
                 parsed.invoice_date, parsed.subtotal,
                 parsed.tax_rate or components_present or tax_exempt_declared,
                 parsed.tax or tax_exempt_declared,
                 parsed.total, parsed.line_items))
        or any(not all((line.description, line.quantity, line.unit_price, line.amount))
               for line in parsed.line_items)
    )
    missing_tax_id = parsed.supplier_tax_id is None
    missing_due_date = parsed.due_date is None
    if parsed.missing_fields or missing_core or missing_tax_id or missing_due_date:
        codes.add("MISSING_REQUIRED_FIELD")
        if missing_tax_id and not any("tax id" in normalize(r).replace("_", " ") for r in reasons):
            reasons.append("Missing supplier tax ID")
        if missing_due_date and not any("due date" in normalize(r).replace("_", " ") for r in reasons):
            reasons.append("Missing due date")
        reasons.append("Required invoice information is missing")

    if tax_exempt_declared:
        codes.add("TAX_EXEMPTION_DECLARED")
        reasons.append("Declared tax exemption requires verification")

    supp_class_ev = []
    unverified_supp_class_ev = []
    if isinstance(supplement, dict):
        if supplement.get("integrity_error") is True:
            codes.add("AMBIGUOUS_FIELD")
            reasons.append("A stored verified evidence supplement could not be read and requires human verification")
        candidate_evidence = supplement.get("document_classification_evidence") or []
        if isinstance(candidate_evidence, str):
            candidate_evidence = [candidate_evidence]
        elif not isinstance(candidate_evidence, (list, tuple)):
            candidate_evidence = []
        supp_hash = supplement.get("sha256")
        supp_text = supplement.get("supporting_text")
        supp_method = supplement.get("verification_method")
        supp_page = supplement.get("page")
        hash_is_digest = isinstance(supp_hash, str) and len(supp_hash) == 64
        hash_matches = (
            supplement.get("source") == "verified_pdf_text" and hash_is_digest and
            (canonical_document_sha256 == supp_hash if document_bytes is None else
             hashlib.sha256(document_bytes).hexdigest() == supp_hash)
        )
        if (resolved_text is None and hash_matches and isinstance(supp_text, str) and supp_text.strip()
                and isinstance(supp_method, str) and supp_method.startswith("pypdfium2_")
                and type(supp_page) is int and supp_page > 0):
            supp_class_ev = [value for value in (supplement.get("document_classification_evidence") or [])
                             if isinstance(value, str) and value.strip() and value in supp_text]
        if resolved_text is None:
            unverified_supp_class_ev = [value for value in candidate_evidence if value not in supp_class_ev]
    unverified_text_observation = ([document_text] if isinstance(document_text, str) and document_text.strip() else [])
    classification = classify_document(
        resolved_text,
        [*list(getattr(parsed, "document_classification_evidence", []) or []),
         *unverified_supp_class_ev, *unverified_text_observation],
        [parsed.supplier_name, parsed.invoice_number, parsed.supplier_tax_id],
        verified_supplement_evidence=supp_class_ev,
    )
    classified_evidence = []
    if resolved_text is not None and document_bytes is not None:
        source_pages = extract_pdf_pages(document_bytes)
        source_hash = hashlib.sha256(document_bytes).hexdigest()
        for evidence in classification["evidence"]:
            page_number = next((index for index, page in enumerate(resolved_pages, start=1)
                                if evidence["text"].casefold() in page.casefold()), None)
            classified_evidence.append({**evidence, "canonical_document_sha256": source_hash,
                                        "page": page_number,
                                        "verification_method": "pypdfium2_pdf_text_v1",
                                        "verification_provenance": "original_pdf_bytes"})
    elif supp_class_ev and isinstance(supplement, dict):
        for evidence in classification["evidence"]:
            classified_evidence.append({**evidence,
                                        "canonical_document_sha256": supplement["sha256"],
                                        "page": supplement["page"],
                                        "verification_method": supplement["verification_method"],
                                        "verification_provenance": "verified_evidence_supplement",
                                        "supplement_id": supplement.get("id")})
    policy = synthetic_policy(synthetic_policy_override)
    if synthetic_demo_authorization not in {None, "admin_sha256_allowlist"}:
        synthetic_demo_authorization = None
    if classification["classification"] == "UNKNOWN" and classification.get("model_observations"):
        codes.add("SYNTHETIC_EVIDENCE_UNVERIFIED")
        reasons.append("Model reported a synthetic or sample marking, but source-document evidence could not verify it")
    allow_synthetic = policy == "allow_demo" and trusted_demo_context is True
    if classification["classification"] in {"SYNTHETIC", "SAMPLE"} and not allow_synthetic:
        codes.add("SYNTHETIC_DOCUMENT")
        reasons.append("Verified synthetic or sample document requires review unless demo processing is explicitly authorized")

    if parsed.ambiguous_fields or parsed.category == "Unclassified":
        codes.add("AMBIGUOUS_FIELD")
        reasons.append("Some extracted information needs clarification")
    if (parsed.review_required or parsed.review_reasons) and not semantic_exception:
        codes.add("MODEL_REVIEW_REQUIRED")
        if not parsed.review_reasons:
            reasons.append("Bridge requested review")

    # Normalize dates using unambiguous formats or verified sibling/locale context (never guessing ambiguous dates).
    supp_dates = (supplement or {}).get("date_disambiguation") if isinstance(supplement, dict) else None
    locale_hint = supp_dates.get("locale_hint") if isinstance(supp_dates, dict) else None
    date_info = normalize_invoice_dates(parsed.invoice_date, parsed.due_date, locale_hint=locale_hint)

    # Optional PO and payment references (from V3 contract or verified PDF supplement; never invent or require by default).
    supp_po = (supplement or {}).get("purchase_order_number") if isinstance(supplement, dict) else None
    supp_ref = (supplement or {}).get("payment_reference") if isinstance(supplement, dict) else None
    po_number = getattr(parsed, "purchase_order_number", None) or supp_po
    payment_ref = getattr(parsed, "payment_reference", None) or supp_ref

    # Build authoritative deterministic findings from FINDING_RULES while keeping raw AI observations separate.
    findings: list[dict] = []
    seen_finding_codes: set[str] = set()

    def emit_finding(rule_code: str, **params):
        if rule_code not in seen_finding_codes:
            seen_finding_codes.add(rule_code)
            findings.append(make_finding(rule_code, **params))

    if "NOT_PAYABLE_MARKING" in codes:
        emit_finding("NOT_PAYABLE_MARKING")
    if "SYNTHETIC_EVIDENCE_UNVERIFIED" in codes:
        emit_finding("SYNTHETIC_EVIDENCE_UNVERIFIED")
    if "PROFORMA_DOCUMENT" in codes:
        emit_finding("PROFORMA_DOCUMENT")
    if "CREDIT_NOTE" in codes:
        emit_finding("CREDIT_NOTE")
    if "ALREADY_PAID" in codes:
        emit_finding("ALREADY_PAID")

    if missing_tax_id:
        emit_finding("MISSING_SUPPLIER_TAX_ID")
    if missing_due_date:
        emit_finding("MISSING_DUE_DATE")
    other_missing = [
        f for f in parsed.missing_fields
        if normalize(f).replace("_", " ") not in {"supplier tax id", "due date", "tax", "tax rate"}
    ]
    if missing_core or other_missing:
        emit_finding("MISSING_MANDATORY_FIELDS", fields=other_missing or None)

    tax_comp_state = check_states.get("tax_components_match")
    tax_state = check_states.get("tax_matches")
    total_state = check_states.get("total_matches")
    if evaluation["tax_status"] == "absent":
        emit_finding("MISSING_TAX_INFORMATION", subtotal_equals_total=evaluation["subtotal_equals_total"])
    elif tax_comp_state == "uncheckable":
        emit_finding("INCOMPLETE_TAX_COMPONENT_EXTRACTION")
    if tax_comp_state == "passed" and tax_state == "failed":
        emit_finding("AGGREGATE_TAX_DISCREPANCY")
    elif tax_state == "failed":
        tax_comp = next((c for c in evaluation["comparisons"] if c["field"] == "tax"), None)
        emit_finding("TAX_CALCULATION_DISCREPANCY", difference=tax_comp["difference"] if tax_comp else None)
    if total_state == "failed":
        tot_comp = next((c for c in evaluation["comparisons"] if c["field"] == "total"), None)
        emit_finding("TOTAL_CALCULATION_DISCREPANCY", difference=tot_comp["difference"] if tot_comp else None)
    if check_states.get("lines_match") == "failed" or check_states.get("subtotal_matches") == "failed" or check_states.get("discount_matches") == "failed":
        emit_finding("LINE_OR_SUBTOTAL_DISCREPANCY")
    if "ARITHMETIC_UNCHECKABLE" in codes and evaluation["tax_status"] != "absent" and tax_comp_state != "uncheckable":
        emit_finding("ARITHMETIC_UNCHECKABLE_FINDING")

    if tax_exempt_declared:
        emit_finding("TAX_EXEMPTION_DECLARED")
    if classification["classification"] in {"SYNTHETIC", "SAMPLE"}:
        emit_finding("SYNTHETIC_DOCUMENT_CLASSIFICATION", classification=classification["classification"], policy=policy)
    if date_info["ambiguous_dates"]:
        emit_finding("AMBIGUOUS_DATE", fields=date_info["ambiguous_dates"])
    if "AMBIGUOUS_FIELD" in codes:
        emit_finding("AMBIGUOUS_EXTRACTED_FIELD")
    if "MODEL_REVIEW_REQUIRED" in codes and not findings:
        emit_finding("MODEL_REVIEW_FLAGGED")

    # Normalize inconsistent legacy missing-TIN / missing-due-date wording in reasons while preserving raw AI observations separately.
    normalized_reasons: list[str] = []
    for r in reasons:
        label = normalize_finding_label(r)
        if label and label not in normalized_reasons:
            normalized_reasons.append(label)

    if observe:
        observe("exceptions", duration=semantic_ms + stamp() - started, metadata={"count": len(codes)})
    return {
        "version": 1,
        "validation_version": VALIDATION_VERSION,
        "contract_version": contract_version,
        "folder": REVIEW if codes else PROCESSED,
        "arithmetic": arithmetic,
        "check_states": check_states,
        "discount_status": evaluation["discount_status"],
        "normalized": evaluation["normalized"],
        "normalized_dates": date_info,
        "purchase_order_number": po_number,
        "payment_reference": payment_ref,
        "subtotal_equals_total": evaluation["subtotal_equals_total"],
        "reason_codes": sorted(codes),
        "reasons": normalized_reasons,
        "findings": findings,
        "ai_observations": list(parsed.review_reasons),
        **observations,
        "payment_restriction_evidence": restriction_evidence,
        "tax_status": evaluation["tax_status"],
        "document_classification": classification["classification"],
        "classification_model_observations": classification.get("model_observations", []),
        "classification_evidence_status": classification.get("evidence_status"),
        "classification_evidence": classified_evidence,
        "classification_indicators": classification["supporting_indicators"],
        "synthetic_policy": policy,
        "synthetic_demo_authorization": (
            synthetic_demo_authorization
            if allow_synthetic and classification["classification"] in {"SYNTHETIC", "SAMPLE"} else None
        ),
        "review_priority": ("high" if "NOT_PAYABLE_MARKING" in codes else "normal") if codes else None,
    }


def add_business_duplicate(decision, matches):
    existing_findings = list(decision.get("findings") or [])
    if not any(f.get("code") == "DUPLICATE_INVOICE_NUMBER" for f in existing_findings):
        existing_findings.append(make_finding("DUPLICATE_INVOICE_NUMBER", matching_jobs=matches))
    return {**decision, "folder": REVIEW,
            "reason_codes": sorted(set(decision["reason_codes"]) | {"DUPLICATE_INVOICE_NUMBER"}),
            "reasons": [*decision["reasons"], "Supplier and invoice number match earlier records"],
            "findings": existing_findings,
            "review_priority": decision["review_priority"] or "normal", "matching_jobs": matches}
