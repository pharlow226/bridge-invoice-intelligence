"""Centralized deterministic finding registry (Stage 9B.3).

Authoritative source of rule codes, human-readable labels, severities, explanations,
and recommended next actions. AI-generated prose observations remain preserved separately
for technical inspection and provenance, and never determine routing severity.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FindingRule:
    code: str
    label: str
    severity: str  # "high" | "warning" | "info"
    explanation: str
    recommended_action: str


FINDING_RULES: dict[str, FindingRule] = {
    "NOT_PAYABLE_MARKING": FindingRule(
        code="NOT_PAYABLE_MARKING",
        label="Explicit Not Payable restriction",
        severity="high",
        explanation="The document carries an explicit not-payable marking and must not enter a payment workflow.",
        recommended_action=(
            "This document carries an explicit not-payable marking and must not be treated as payable. "
            "Confirm its purpose before any accounting workflow."
        ),
    ),
    "MISSING_SUPPLIER_TAX_ID": FindingRule(
        code="MISSING_SUPPLIER_TAX_ID",
        label="Missing supplier tax ID",
        severity="warning",
        explanation="No supplier tax identification number (TIN) was extracted from the invoice.",
        recommended_action="Confirm the supplier tax identification number against the original document or vendor record.",
    ),
    "MISSING_DUE_DATE": FindingRule(
        code="MISSING_DUE_DATE",
        label="Missing due date",
        severity="warning",
        explanation="No payment due date was printed or extracted on the invoice.",
        recommended_action="Confirm the agreed payment terms or due date against the original document or contract.",
    ),
    "MISSING_MANDATORY_FIELDS": FindingRule(
        code="MISSING_MANDATORY_FIELDS",
        label="Missing mandatory fields",
        severity="warning",
        explanation="One or more required core invoice fields are absent from the structured extraction.",
        recommended_action="Confirm the missing information against the original document.",
    ),
    "MISSING_TAX_INFORMATION": FindingRule(
        code="MISSING_TAX_INFORMATION",
        label="Missing tax information",
        severity="warning",
        explanation="Tax rate and tax amount are absent, preventing full tax-dependent financial reconciliation without assuming zero tax.",
        recommended_action="Check the original PDF to confirm whether tax was omitted, zero-rated, or exempt before recording.",
    ),
    "INCOMPLETE_TAX_COMPONENT_EXTRACTION": FindingRule(
        code="INCOMPLETE_TAX_COMPONENT_EXTRACTION",
        label="Incomplete tax component extraction",
        severity="warning",
        explanation="One or more tax or levy components lack a parseable rate, base, amount, or supported calculation treatment.",
        recommended_action="Compare the full tax and levy schedule on the original PDF before recording the invoice.",
    ),
    "TAX_CALCULATION_DISCREPANCY": FindingRule(
        code="TAX_CALCULATION_DISCREPANCY",
        label="Tax calculation discrepancy",
        severity="warning",
        explanation="Calculated tax from the extracted rate and taxable base does not match the reported tax figure.",
        recommended_action="Compare the tax breakdown with the original invoice before proceeding.",
    ),
    "AGGREGATE_TAX_DISCREPANCY": FindingRule(
        code="AGGREGATE_TAX_DISCREPANCY",
        label="Aggregate tax discrepancy",
        severity="warning",
        explanation="Individual tax components pass validation, but their sum does not equal the reported aggregate tax total.",
        recommended_action="Verify all printed tax and levy lines against the aggregate tax total on the original invoice.",
    ),
    "TOTAL_CALCULATION_DISCREPANCY": FindingRule(
        code="TOTAL_CALCULATION_DISCREPANCY",
        label="Invoice total calculation discrepancy",
        severity="warning",
        explanation="The reported invoice total does not match the subtotal, documented discounts, and tax figures.",
        recommended_action="Compare the extracted amounts against the original PDF before recording the invoice.",
    ),
    "LINE_OR_SUBTOTAL_DISCREPANCY": FindingRule(
        code="LINE_OR_SUBTOTAL_DISCREPANCY",
        label="Line item or subtotal discrepancy",
        severity="warning",
        explanation="Line-item multiplication or subtotal summation does not reconcile with the printed figures.",
        recommended_action="Compare the extracted line items and subtotal against the original PDF before recording.",
    ),
    "ARITHMETIC_UNCHECKABLE_FINDING": FindingRule(
        code="ARITHMETIC_UNCHECKABLE_FINDING",
        label="Financial arithmetic uncheckable",
        severity="warning",
        explanation="Available extracted figures could not be checked unambiguously using deterministic arithmetic rules.",
        recommended_action="Check the original PDF for the values needed to reconcile the amounts.",
    ),
    "TAX_EXEMPTION_DECLARED": FindingRule(
        code="TAX_EXEMPTION_DECLARED",
        label="Declared tax exemption requires verification",
        severity="warning",
        explanation="The invoice declares a tax exemption; arithmetic validation reconciles the non-tax total without establishing statutory compliance.",
        recommended_action="Verify that the declared tax exemption satisfies applicable organizational and tax policy.",
    ),
    "SYNTHETIC_DOCUMENT_CLASSIFICATION": FindingRule(
        code="SYNTHETIC_DOCUMENT_CLASSIFICATION",
        label="Synthetic document classification",
        severity="info",
        explanation="Verified document evidence identifies this file as synthetic, sample, or demonstration material.",
        recommended_action="Confirm demonstration context before allowing synthetic documents into an accounting workflow.",
    ),
    "SYNTHETIC_EVIDENCE_UNVERIFIED": FindingRule(
        code="SYNTHETIC_EVIDENCE_UNVERIFIED",
        label="Synthetic or sample claim needs source verification",
        severity="warning",
        explanation="Bridge reported a synthetic or sample marking, but independently readable source evidence did not confirm it.",
        recommended_action="Check the original PDF marking. Keep the classification unresolved until source evidence is available.",
    ),
    "AMBIGUOUS_DATE": FindingRule(
        code="AMBIGUOUS_DATE",
        label="Ambiguous date",
        severity="info",
        explanation="A numeric date could represent multiple calendar interpretations without verified day/month order evidence.",
        recommended_action="Confirm the exact calendar date on the original invoice before scheduling payment.",
    ),
    "AMBIGUOUS_EXTRACTED_FIELD": FindingRule(
        code="AMBIGUOUS_EXTRACTED_FIELD",
        label="Clarification required on extracted field",
        severity="warning",
        explanation="One or more extracted fields or category assignments are ambiguous or conflict across fields.",
        recommended_action="Resolve unclear values against the original PDF.",
    ),
    "PROFORMA_DOCUMENT": FindingRule(
        code="PROFORMA_DOCUMENT",
        label="Proforma invoice requires review",
        severity="warning",
        explanation="The document is identified as a proforma invoice rather than a final tax invoice.",
        recommended_action="Confirm whether a final commercial tax invoice has been issued before recording.",
    ),
    "CREDIT_NOTE": FindingRule(
        code="CREDIT_NOTE",
        label="Credit note requires review",
        severity="warning",
        explanation="The document is identified as a credit note rather than a standard payable supplier invoice.",
        recommended_action="Route through credit-note reconciliation against the referenced original invoice.",
    ),
    "ALREADY_PAID": FindingRule(
        code="ALREADY_PAID",
        label="Document marked paid",
        severity="warning",
        explanation="The document states that payment has already been settled.",
        recommended_action="Reconcile against payment records to prevent duplicate settlement.",
    ),
    "DUPLICATE_INVOICE_NUMBER": FindingRule(
        code="DUPLICATE_INVOICE_NUMBER",
        label="Duplicate supplier invoice reference",
        severity="warning",
        explanation="Another canonical record in this workspace shares the same normalized supplier name and invoice number.",
        recommended_action="Compare the documents and confirm whether this is a duplicate or a correction.",
    ),
    "MODEL_REVIEW_FLAGGED": FindingRule(
        code="MODEL_REVIEW_FLAGGED",
        label="Document flagged for human verification",
        severity="warning",
        explanation="Extraction metadata flagged this invoice for human verification.",
        recommended_action="Review the saved findings and check the original PDF.",
    ),
}


def make_finding(rule_code: str, **parameters) -> dict:
    """Instantiate a canonical structured finding from FINDING_RULES."""
    rule = FINDING_RULES[rule_code]
    entry = {
        "code": rule.code,
        "label": rule.label,
        "severity": rule.severity,
        "explanation": rule.explanation,
        "recommended_action": rule.recommended_action,
    }
    clean_params = {k: v for k, v in parameters.items() if v is not None}
    if clean_params:
        entry["parameters"] = clean_params
    return entry


def normalize_finding_label(text: str) -> str:
    """Normalize legacy free-form missing-field labels to deterministic registry labels."""
    cleaned = " ".join(str(text or "").strip().split())
    lowered = cleaned.casefold().replace("_", " ").strip(" .")
    if lowered in {
        "missing supplier tax id",
        "supplier tax id is missing",
        "absent supplier tax id",
        "supplier tax id absent",
    }:
        return FINDING_RULES["MISSING_SUPPLIER_TAX_ID"].label
    if lowered in {
        "missing due date",
        "due date is missing",
        "absent due date",
        "due date absent",
    }:
        return FINDING_RULES["MISSING_DUE_DATE"].label
    return cleaned


def recommended_actions_from_findings(findings: list[dict] | None, reason_codes: list[str] | None = None) -> list[str]:
    """Derive deduplicated, deterministic next actions from structured findings or legacy reason codes."""
    actions: list[str] = []
    for item in findings or ():
        if isinstance(item, dict):
            code = item.get("code")
            act = item.get("recommended_action") or (FINDING_RULES[code].recommended_action if code in FINDING_RULES else None)
            if act and act not in actions:
                actions.append(act)
    if actions:
        return actions
    legacy_map = {
        "NOT_PAYABLE_MARKING": "NOT_PAYABLE_MARKING",
        "TAX_EXEMPTION_DECLARED": "TAX_EXEMPTION_DECLARED",
        "SYNTHETIC_DOCUMENT": "SYNTHETIC_DOCUMENT_CLASSIFICATION",
        "ARITHMETIC_MISMATCH": "TOTAL_CALCULATION_DISCREPANCY",
        "ARITHMETIC_UNCHECKABLE": "ARITHMETIC_UNCHECKABLE_FINDING",
        "MISSING_REQUIRED_FIELD": "MISSING_MANDATORY_FIELDS",
        "AMBIGUOUS_FIELD": "AMBIGUOUS_EXTRACTED_FIELD",
        "DUPLICATE_INVOICE_NUMBER": "DUPLICATE_INVOICE_NUMBER",
        "PROFORMA_DOCUMENT": "PROFORMA_DOCUMENT",
        "CREDIT_NOTE": "CREDIT_NOTE",
        "ALREADY_PAID": "ALREADY_PAID",
        "MODEL_REVIEW_REQUIRED": "MODEL_REVIEW_FLAGGED",
    }
    for code in reason_codes or ():
        mapped = legacy_map.get(code)
        if mapped and FINDING_RULES[mapped].recommended_action not in actions:
            actions.append(FINDING_RULES[mapped].recommended_action)
    return actions
