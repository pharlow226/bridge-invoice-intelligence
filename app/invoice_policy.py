"""Versioned deterministic backend decisions over v1 and v2 Bridge extractions."""

import os
import re
import unicodedata

from pydantic import ValidationError

from app.execution_events import stamp
from app.financial_normalization import classify_document, detect_not_payable_evidence, extract_pdf_pages
from app.financial_validation import evaluate_financial_validation
from app.invoice_contract import validate_extraction

PROCESSED = "03_Processed"
REVIEW = "04_Human_Review"
FAILED = "05_Failed"
VALIDATION_VERSION = 2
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
    resolved_text = document_text
    if resolved_text is None and document_bytes:
        pages = extract_pdf_pages(document_bytes)
        resolved_text = "\n".join(pages) if pages else None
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
    components_present = bool(getattr(parsed, "tax_components", None))
    tax_exempt_declared = getattr(parsed, "tax_status", None) == "exempt"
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

    tax_exempt_declared = getattr(parsed, "tax_status", None) == "exempt"
    if tax_exempt_declared:
        codes.add("TAX_EXEMPTION_DECLARED")
        reasons.append("Declared tax exemption requires verification")

    classification = classify_document(
        resolved_text, list(getattr(parsed, "document_classification_evidence", []) or []),
        [parsed.supplier_name, parsed.invoice_number, parsed.supplier_tax_id],
    )
    policy = synthetic_policy(synthetic_policy_override)
    if classification["classification"] in {"SYNTHETIC", "SAMPLE"} and policy == "review":
        codes.add("SYNTHETIC_DOCUMENT")
        reasons.append("Synthetic or demonstration document requires review under the configured policy")

    if parsed.ambiguous_fields or parsed.category == "Unclassified":
        codes.add("AMBIGUOUS_FIELD")
        reasons.append("Some extracted information needs clarification")
    if (parsed.review_required or parsed.review_reasons) and not semantic_exception:
        codes.add("MODEL_REVIEW_REQUIRED")
        if not parsed.review_reasons:
            reasons.append("Bridge requested review")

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
        "reason_codes": sorted(codes),
        "reasons": reasons,
        **observations,
        "payment_restriction_evidence": restriction_evidence,
        "tax_status": evaluation["tax_status"],
        "document_classification": classification["classification"],
        "classification_evidence": classification["evidence"],
        "classification_indicators": classification["supporting_indicators"],
        "synthetic_policy": policy,
        "review_priority": ("high" if "NOT_PAYABLE_MARKING" in codes else "normal") if codes else None,
    }


def add_business_duplicate(decision, matches):
    return {**decision, "folder": REVIEW,
            "reason_codes": sorted(set(decision["reason_codes"]) | {"DUPLICATE_INVOICE_NUMBER"}),
            "reasons": [*decision["reasons"], "Supplier and invoice number match earlier records"],
            "review_priority": decision["review_priority"] or "normal", "matching_jobs": matches}
