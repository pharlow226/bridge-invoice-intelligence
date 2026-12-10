"""Read-only business interpretation of an authorized saved invoice."""

from decimal import Decimal, DecimalException

from app.financial_normalization import (
    NormalizationError,
    dedupe_observations,
    format_decimal,
    format_money_label,
    normalize_currency,
    normalize_date_display,
    parse_money,
    parse_percentage,
    round_money,
)
from app.financial_validation import evaluate_financial_validation
from app.invoice_policy import FAILED, PROCESSED, REVIEW
from app.usage_ledger import reported_or_estimated


ACTIONS = {
    "NOT_PAYABLE_MARKING": "This document carries an explicit not-payable marking and must not be treated as payable. Confirm its purpose before any accounting workflow.",
    "ARITHMETIC_MISMATCH": "Compare the extracted amounts against the original PDF before recording the invoice.",
    "ARITHMETIC_UNCHECKABLE": "Check the original PDF for the values needed to reconcile the amounts.",
    "MISSING_REQUIRED_FIELD": "Confirm the missing information against the original document.",
    "AMBIGUOUS_FIELD": "Resolve unclear values against the original PDF.",
    "DUPLICATE_INVOICE_NUMBER": "Compare the documents and confirm whether this is a duplicate or a correction.",
}


def decimal_value(value, *, expected_currency=None, allow_negative=True):
    """Normalize a printed monetary value into a finite Decimal (supports thousands commas & matching currency)."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Expected a finite amount")
        return value
    try:
        return parse_money(value, expected_currency=expected_currency, allow_negative=allow_negative).amount
    except NormalizationError as error:
        raise ValueError(str(error)) from error


def display_decimal(number):
    return format_decimal(number)


def financial_comparisons(extraction, checks, *, supplement=None):
    if not extraction:
        return []
    currency = normalize_currency(extraction.get("currency"))
    has_discount_context = bool(
        supplement
        or extraction.get("discounts")
        or extraction.get("discount_total") is not None
        or extraction.get("taxable_amount") is not None
    )
    if has_discount_context:
        contract_ver = 2 if (
            extraction.get("contract_version") == 2
            or extraction.get("discounts")
            or extraction.get("discount_total") is not None
            or extraction.get("taxable_amount") is not None
        ) else 1
        evaluated = evaluate_financial_validation(
            extraction, supplement=supplement, contract_version=contract_ver,
        )["comparisons"]
        allowed = set()
        if "subtotal_matches" in checks:
            allowed.add("subtotal")
        if "taxable_amount_matches" in checks:
            allowed.add("taxable_amount")
        if "tax_matches" in checks:
            allowed.add("tax")
        if "total_matches" in checks:
            allowed.add("total")
        return [item for item in evaluated if item["field"] in allowed]

    def line_totals():
        return round_money(sum(
            (decimal_value(item["amount"], expected_currency=currency, allow_negative=False)
             for item in extraction["line_items"]),
            Decimal("0"),
        ))

    formulas = {
        "subtotal_matches": ("subtotal", line_totals),
        "tax_matches": (
            "tax",
            lambda: round_money(
                decimal_value(extraction["subtotal"], expected_currency=currency, allow_negative=False)
                * parse_percentage(extraction["tax_rate"]) / Decimal("100")
            ),
        ),
        "total_matches": (
            "total",
            lambda: round_money(
                decimal_value(extraction["subtotal"], expected_currency=currency, allow_negative=False)
                + decimal_value(extraction["tax"], expected_currency=currency, allow_negative=False)
            ),
        ),
    }
    comparisons = []
    for key, (field, calculation) in formulas.items():
        if key not in checks:
            continue
        try:
            extracted = round_money(decimal_value(extraction[field], expected_currency=currency, allow_negative=False))
            calculated = calculation()
            comparisons.append({
                "field": field,
                "extracted": extraction[field],
                "calculated": display_decimal(calculated),
                "difference": display_decimal(extracted - calculated),
            })
        except (DecimalException, NormalizationError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return comparisons


def money_label(currency, value):
    return format_money_label(currency, value)


def invoice_summary(extraction, checks, status, *, deferral=None, normalized=None):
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
        discount = (normalized or {}).get("discount_total")
        disc_text = (
            f" after a documented discount of {money_label(currency, discount)}"
            if discount and Decimal(discount) > 0 else ""
        )
        parts.append(f"The extracted total is {amount}{disc_text}{tax_text}.")
    if checks and all(checks.values()):
        parts.append("The extracted amounts passed all recorded arithmetic checks.")
    return " ".join(parts) or "An extraction is saved with limited invoice information."


def interpret_invoice(
    outcome,
    state,
    mode,
    *,
    deferral=None,
    ledger_cost=None,
    supplement=None,
    revalidation=None,
    timestamps=None,
):
    outcome = outcome or {}
    receipt = outcome.get("receipt") or {}
    extraction = receipt.get("extraction") or {}
    decision = outcome.get("decision") or {}
    checks = decision.get("arithmetic") or {}
    check_states = decision.get("check_states") or None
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

    comparisons = financial_comparisons(extraction, checks, supplement=supplement)
    tax_difference = next((item for item in comparisons if item["field"] == "tax"), None)
    if checks.get("tax_matches") is False and tax_difference and checks.get("total_matches") is True:
        next_actions = [
            "Compare the tax breakdown with the original invoice before proceeding.",
            *[action for action in next_actions if action != ACTIONS["ARITHMETIC_MISMATCH"]],
        ]

    # Prefer authoritative usage.sqlite ledger expenditure when available; fall back to receipt metadata.
    if ledger_cost is not None:
        reported = ledger_cost.get("reported_minor")
        estimated = ledger_cost.get("estimated_minor")
        if reported is None and estimated is None:
            reported, estimated = reported_or_estimated(receipt, "batch" if outcome.get("batch_id") else mode)
    else:
        reported, estimated = reported_or_estimated(receipt, "batch" if outcome.get("batch_id") else mode)

    normalized = decision.get("normalized") or {}
    if not normalized and extraction:
        contract_ver = 2 if extraction.get("contract_version") == 2 else 1
        normalized = evaluate_financial_validation(
            extraction, supplement=supplement, contract_version=contract_ver,
        )["normalized"]

    observations = dedupe_observations(
        extraction.get("review_reasons"),
        extraction.get("missing_fields"),
        extraction.get("ambiguous_fields"),
    ) if extraction else []

    normalized_dates = {
        "invoice_date": normalize_date_display(extraction.get("invoice_date")) if extraction else None,
        "due_date": normalize_date_display(extraction.get("due_date")) if extraction else None,
    }

    return {
        "status": status,
        "next_actions": next_actions,
        "destination": destination if state == "routed" else None,
        "summary": invoice_summary(extraction, checks, status, deferral=deferral, normalized=normalized),
        "invoice_amount": money_label(extraction.get("currency"), extraction["total"]) if extraction.get("total") is not None else None,
        "invoice": extraction,
        "normalized": normalized,
        "normalized_dates": normalized_dates,
        "financial_checks": checks,
        "check_states": check_states,
        "discount_status": decision.get("discount_status"),
        "payment_restriction": decision.get("payment_restriction"),
        "review_priority": decision.get("review_priority"),
        "payment_restriction_evidence": decision.get("payment_restriction_evidence") or [],
        "comparisons": comparisons,
        "backend_findings": decision.get("reasons") or [],
        "observations": observations,
        "reason_codes": codes,
        "reported_minor": reported,
        "estimated_minor": estimated,
        "deferral": deferral if state == "queued" and deferral else None,
        "supplement": supplement,
        "revalidation": revalidation,
        "timestamps": timestamps or {},
    }
