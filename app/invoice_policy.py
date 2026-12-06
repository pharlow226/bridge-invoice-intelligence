"""Versioned backend decisions over the unchanged Bridge v1 extraction."""

import re
import unicodedata

from pydantic import ValidationError

from app.execution_events import stamp
from app.financial_validation import check_printed_arithmetic
from app.invoice_contract import InvoiceExtraction

PROCESSED = "03_Processed"
REVIEW = "04_Human_Review"
FAILED = "05_Failed"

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
    return {"version": 1, "folder": FAILED, "reason_codes": ["INVALID_AI_RESPONSE"],
            "reasons": ["Bridge returned an unusable structured response"],
            "schema_errors": schema_errors or [], "document_type": None,
            "stated_payment_status": None, "payment_restriction": None, "review_priority": None}


def decide(raw, observe=None):
    started = stamp()
    try:
        parsed = InvoiceExtraction.model_validate(raw)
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
    for reason in reasons:
        phrase = normalize(reason).strip(" .!\"'")
        phrase = re.sub(r'^(?:invoice|document) (?:is |contains(?: a)?(?: marking)? |marked )', '', phrase)
        phrase = re.sub(r' marking$', '', phrase).strip(" \"'")
        match = OBSERVATIONS.get(phrase)
        if match:
            code, field, value = match
            codes.add(code)
            values[field].add(value)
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
    arithmetic = check_printed_arithmetic(raw)
    if observe:
        observe("finance", started=started, metadata={"passed": bool(arithmetic) and all(arithmetic.values())})
    started = stamp()
    if any(not passed for check, passed in arithmetic.items() if check != "printed_arithmetic_checkable"):
        codes.add("ARITHMETIC_MISMATCH")
        reasons.append("Printed arithmetic did not pass all checks")
    if "printed_arithmetic_checkable" in arithmetic:
        codes.add("ARITHMETIC_UNCHECKABLE")
        reasons.append("Printed arithmetic could not be checked unambiguously")
    if (parsed.missing_fields or not all((parsed.supplier_name, parsed.invoice_number, parsed.currency,
                                         parsed.invoice_date, parsed.subtotal, parsed.tax_rate, parsed.tax,
                                         parsed.total, parsed.line_items))
            or any(not all((line.description, line.quantity, line.unit_price, line.amount))
                   for line in parsed.line_items)):
        codes.add("MISSING_REQUIRED_FIELD")
        reasons.append("Required invoice information is missing")
    if parsed.ambiguous_fields or parsed.category == "Unclassified":
        codes.add("AMBIGUOUS_FIELD")
        reasons.append("Some extracted information needs clarification")
    if (parsed.review_required or parsed.review_reasons) and not semantic_exception:
        codes.add("MODEL_REVIEW_REQUIRED")
        if not parsed.review_reasons:
            reasons.append("Bridge requested review")

    if observe:
        observe("exceptions", duration=semantic_ms + stamp() - started, metadata={"count": len(codes)})
    return {"version": 1, "folder": REVIEW if codes else PROCESSED, "arithmetic": arithmetic,
            "reason_codes": sorted(codes), "reasons": reasons, **observations,
            "review_priority": ("high" if "NOT_PAYABLE_MARKING" in codes else "normal") if codes else None}


def add_business_duplicate(decision, matches):
    return {**decision, "folder": REVIEW,
            "reason_codes": sorted(set(decision["reason_codes"]) | {"DUPLICATE_INVOICE_NUMBER"}),
            "reasons": [*decision["reasons"], "Supplier and invoice number match earlier records"],
            "review_priority": decision["review_priority"] or "normal", "matching_jobs": matches}
