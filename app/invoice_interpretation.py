"""Read-only business interpretation of an authorized saved invoice."""

from decimal import Decimal, DecimalException

from app.invoice_policy import FAILED, PROCESSED, REVIEW
from app.usage_ledger import reported_or_estimated


ACTIONS = {
    "NOT_PAYABLE_MARKING": "Confirm the document's purpose before including it in a payment workflow.",
    "ARITHMETIC_MISMATCH": "Compare the extracted amounts against the original PDF before recording the invoice.",
    "ARITHMETIC_UNCHECKABLE": "Check the original PDF for the values needed to reconcile the amounts.",
    "MISSING_REQUIRED_FIELD": "Confirm the missing information against the original document.",
    "AMBIGUOUS_FIELD": "Resolve unclear values against the original PDF.",
    "DUPLICATE_INVOICE_NUMBER": "Compare the documents and confirm whether this is a duplicate or a correction.",
}


def decimal_value(value):
    number = Decimal(value)
    if not number.is_finite():
        raise ValueError("Expected a finite amount")
    return number


def display_decimal(number):
    text = format(number, "f")
    whole, _, fraction = text.partition(".")
    return f"{whole}.{fraction.rstrip('0').ljust(2, '0')}"


def financial_comparisons(extraction, checks):
    def line_totals():
        return sum(decimal_value(item["amount"]) for item in extraction["line_items"])

    formulas = {
        "subtotal_matches": ("subtotal", line_totals),
        "tax_matches": ("tax", lambda: decimal_value(extraction["subtotal"])
                        * decimal_value(extraction["tax_rate"].removesuffix("%")) / 100),
        "total_matches": ("total", lambda: decimal_value(extraction["subtotal"])
                          + decimal_value(extraction["tax"])),
    }
    comparisons = []
    for key, (field, calculation) in formulas.items():
        if key not in checks:
            continue
        try:
            extracted = decimal_value(extraction[field])
            calculated = calculation()
            comparisons.append({
                "field": field, "extracted": extraction[field], "calculated": display_decimal(calculated),
                "difference": display_decimal(extracted - calculated),
            })
        except (DecimalException, ValueError, TypeError, KeyError, AttributeError):
            continue
    return comparisons


def interpret_invoice(outcome, state, mode):
    outcome = outcome or {}
    receipt = outcome.get("receipt") or {}
    extraction = receipt.get("extraction") or {}
    decision = outcome.get("decision") or {}
    checks = decision.get("arithmetic") or {}
    codes = decision.get("reason_codes") or []
    destination = decision.get("folder")
    if state == "uncertain":
        status = "Submission needs verification"
        next_actions = ["Ask an administrator to reconcile the submission before retrying."]
    elif state == "routed" and destination == PROCESSED:
        status = "Processed"
        next_actions = ["Use the saved findings for your records."]
    elif destination == FAILED:
        status = "Processing failed"
        next_actions = ["Inspect the original PDF and the recorded processing details."]
    elif state == "routed" and destination == REVIEW:
        status = "Needs review"
        next_actions = list(dict.fromkeys(ACTIONS[code] for code in codes if code in ACTIONS))
        if not next_actions:
            next_actions = ["Review the saved findings and check the original PDF."]
    elif destination:
        status = "Decision saved, routing pending"
        next_actions = ["Check back for the final document destination."]
    else:
        status = "Waiting for a result"
        next_actions = ["Check the execution history for the most recent update."]
    comparisons = financial_comparisons(extraction, checks)
    tax_difference = next((item for item in comparisons if item["field"] == "tax"), None)
    if checks.get("tax_matches") is False and tax_difference and checks.get("total_matches") is True:
        next_actions = ["Compare the tax breakdown with the original invoice before proceeding.",
                        *[action for action in next_actions if action != ACTIONS["ARITHMETIC_MISMATCH"]]]
    reported, estimated = reported_or_estimated(receipt, "batch" if outcome.get("batch_id") else mode)
    return {
        "status": status, "next_actions": next_actions, "destination": destination if state == "routed" else None,
        "invoice": extraction, "financial_checks": checks,
        "comparisons": comparisons,
        "backend_findings": decision.get("reasons") or [],
        "reason_codes": codes,
        "reported_minor": reported, "estimated_minor": estimated,
    }
