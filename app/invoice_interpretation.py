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


def money_label(currency, value):
    prefix = "₦" if currency == "NGN" else f"{currency} " if currency else ""
    try:
        whole, _, fraction = display_decimal(decimal_value(value)).partition(".")
        return f"{prefix}{int(whole):,}.{fraction}" if whole != "-0" else f"{prefix}{whole}.{fraction}"
    except (DecimalException, ValueError, TypeError):
        return f"{prefix}{value}"


def invoice_summary(extraction, checks, status, *, deferral=None):
    if not extraction:
        if status == "Processing deferred" and deferral and deferral.get("message"):
            return "No invoice analysis has been saved. " + deferral["message"]
        return "No invoice analysis has been saved. " + {
            "Submission needs verification": "The submission outcome is uncertain.",
            "Processing failed": "Processing stopped before an analysis was available.",
        }.get(status, "Check back after processing.")
    parts = []
    issuer = extraction.get("supplier_name")
    if issuer:
        parts.append(f"{issuer} issued this invoice.")
    items = [line["description"] for line in extraction.get("line_items", []) if line.get("description")]
    if items:
        parts.append("It covers " + ", ".join(items) + ".")
    total, currency = extraction.get("total"), extraction.get("currency")
    if total is not None:
        amount = money_label(currency, total)
        tax = extraction.get("tax")
        tax_text = f" including extracted tax of {money_label(currency, tax)}" if tax is not None else ""
        parts.append(f"The extracted total is {amount}{tax_text}.")
    if checks and all(checks.values()):
        parts.append("The extracted amounts passed all recorded arithmetic checks.")
    return " ".join(parts) or "An extraction is saved with limited invoice information."


def interpret_invoice(outcome, state, mode, *, deferral=None):
    outcome = outcome or {}
    receipt = outcome.get("receipt") or {}
    extraction = receipt.get("extraction") or {}
    decision = outcome.get("decision") or {}
    checks = decision.get("arithmetic") or {}
    codes = decision.get("reason_codes") or []
    if "INVALID_AI_RESPONSE" in codes:
        extraction = {}
    destination = decision.get("folder")
    if state == "uncertain":
        status = "Submission needs verification"
        next_actions = ["Ask an administrator to reconcile the submission before retrying."]
    elif state == "routed" and destination == PROCESSED:
        status = "Processed"
        next_actions = ["Use the saved findings in your normal accounting and internal approval workflow. Processing does not authorize payment."]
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
    elif state == "queued" and deferral:
        status = "Processing deferred"
        next_actions = [
            "No action is required. The invoice is preserved in the queue and will resume automatically when allowance or capacity becomes available."
        ]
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
        "summary": invoice_summary(extraction, checks, status, deferral=deferral),
        "invoice_amount": money_label(extraction.get("currency"), extraction["total"]) if extraction.get("total") is not None else None,
        "invoice": extraction, "financial_checks": checks,
        "comparisons": comparisons,
        "backend_findings": decision.get("reasons") or [],
        "reason_codes": codes,
        "reported_minor": reported, "estimated_minor": estimated,
        "deferral": deferral if state == "queued" and deferral else None,
    }
