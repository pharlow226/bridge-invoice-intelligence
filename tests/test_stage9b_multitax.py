"""Stage 9B.1: InvoiceExtractionV3 contract and independent multi-tax validation."""

import pytest
from pydantic import ValidationError

from app.financial_validation import evaluate_financial_validation
from app.invoice_contract import (
    InvoiceExtraction, InvoiceExtractionV2, InvoiceExtractionV3, PROMPT_V3, bridge_schema_v3, validate_extraction,
)
from app.invoice_policy import PROCESSED, REVIEW, decide


def base(**over):
    raw = {
        "contract_version": 3, "supplier_name": "Zaveli Web Studio", "supplier_tax_id": "TEST-TIN-016",
        "invoice_number": "ZWS-26-81", "invoice_date": "2026-12-04", "due_date": "2026-12-18",
        "currency": "NGN",
        "line_items": [
            {"description": "Website maintenance", "quantity": "2", "unit_price": "44000.00", "amount": "88000.00"},
            {"description": "Domain renewal", "quantity": "1", "unit_price": "19000.00", "amount": "19000.00"},
        ],
        "subtotal": "107000.00", "discounts": [], "discount_total": None, "taxable_amount": None,
        "tax_rate": None, "tax": "10165.00", "total": "117165.00", "category": "IT and Software",
        "missing_fields": [], "ambiguous_fields": [], "review_required": False, "review_reasons": [],
        "tax_components": [
            {"name": "VAT", "rate": "7.5%", "taxable_base": "107000.00", "amount": "8025.00"},
            {"name": "Levy", "rate": "2%", "taxable_base": "107000.00", "amount": "2140.00"},
        ],
        "tax_status": "explicit", "purchase_order_number": None, "payment_reference": None,
        "document_classification_evidence": [],
    }
    raw.update(over)
    return raw


def test_zaveli_multi_tax_passes_with_zero_discrepancy():
    result = evaluate_financial_validation(base(), contract_version=3)
    assert result["check_states"]["tax_components_match"] == "passed"
    assert result["check_states"]["tax_matches"] == "passed"
    assert result["check_states"]["total_matches"] == "passed"
    assert result["tax_status"] == "multi_component"
    assert all(c["difference"] == "0.00" for c in result["tax_component_comparisons"])
    assert decide(base())["folder"] == PROCESSED


def test_tavren_single_vat_overcharge_still_fails_while_total_passes():
    raw = base(subtotal="80000.00", tax="7500.00", total="87500.00", tax_components=[],
               tax_rate="7.5%", line_items=[{"description": "Facility maintenance", "quantity": "2",
                                             "unit_price": "40000.00", "amount": "80000.00"}])
    result = evaluate_financial_validation(raw, contract_version=3)
    assert result["check_states"]["tax_matches"] == "failed"
    assert result["check_states"]["total_matches"] == "passed"
    assert decide(raw)["folder"] == REVIEW


def test_component_amount_wrong_fails_component_and_aggregate():
    comps = base()["tax_components"]
    comps[1]["amount"] = "2000.00"
    result = evaluate_financial_validation(base(tax_components=comps, tax="10025.00", total="117025.00"), contract_version=3)
    assert result["check_states"]["tax_components_match"] == "failed"
    assert result["check_states"]["tax_matches"] == "failed"


def test_aggregate_tax_not_equal_to_component_sum_fails():
    result = evaluate_financial_validation(base(tax="10000.00", total="117000.00"), contract_version=3)
    assert result["check_states"]["tax_components_match"] == "passed"
    assert result["check_states"]["tax_matches"] == "failed"


def test_wrong_total_fails_independently():
    result = evaluate_financial_validation(base(total="117000.00"), contract_version=3)
    assert result["check_states"]["tax_matches"] == "passed"
    assert result["check_states"]["total_matches"] == "failed"


def test_missing_secondary_levy_is_never_inferred_from_balance():
    comps = base()["tax_components"][:1]
    result = evaluate_financial_validation(base(tax_components=comps), contract_version=3)
    assert result["check_states"]["tax_components_match"] == "passed"
    assert result["check_states"]["tax_matches"] == "failed"
    assert decide(base(tax_components=comps))["folder"] == REVIEW


@pytest.mark.parametrize("treatment", ["inclusive", "compound", "withholding", "fixed", "unknown"])
def test_unsupported_treatments_are_uncheckable_and_reviewed(treatment):
    comps = base()["tax_components"]
    comps[1]["treatment"] = treatment
    result = evaluate_financial_validation(base(tax_components=comps), contract_version=3)
    assert result["check_states"]["tax_components_match"] == "uncheckable"
    assert result["check_states"]["tax_matches"] == "uncheckable"
    assert decide(base(tax_components=comps))["folder"] == REVIEW


def test_different_tax_bases_and_pre_tax_discount():
    raw = base(subtotal="100000.00", tax="6100.00", total="101100.00", taxable_amount="90000.00",
               discounts=[{"description": "Discount", "kind": "fixed", "rate": None, "amount": "10000.00",
                           "application": "pre_tax"}], discount_total="10000.00",
               line_items=[{"description": "Item", "quantity": "1", "unit_price": "100000.00", "amount": "100000.00"}],
               tax_components=[
                   {"name": "VAT", "rate": "7.5%", "taxable_base": "90000.00", "amount": "6750.00"},
               ])
    raw["tax"], raw["total"] = "6750.00", "96750.00"
    result = evaluate_financial_validation(raw, contract_version=3)
    assert result["check_states"]["discount_matches"] == "passed"
    assert result["check_states"]["tax_components_match"] == "passed"
    assert result["check_states"]["total_matches"] == "passed"


def test_missing_tax_is_absent_not_zero_and_subtotal_equals_total_reported():
    raw = base(tax=None, tax_rate=None, tax_components=[], tax_status="absent", total="107000.00")
    result = evaluate_financial_validation(raw, contract_version=3)
    assert result["tax_status"] == "absent"
    assert result["subtotal_equals_total"] is True
    assert result["check_states"]["tax_matches"] == "uncheckable"
    assert result["check_states"]["total_matches"] == "uncheckable"


def test_v1_v2_v3_dispatch_and_strictness():
    v1 = {k: v for k, v in base().items() if k in InvoiceExtraction.model_fields}
    v1["tax_rate"] = "7.5%"
    assert validate_extraction(v1)[1] == 1
    v2 = {k: v for k, v in base().items() if k in InvoiceExtractionV2.model_fields}
    v2["contract_version"] = 2
    assert validate_extraction(v2)[1] == 2
    assert validate_extraction(base())[1] == 3
    with pytest.raises(ValidationError):
        InvoiceExtractionV3.model_validate(base(unexpected="x"))
    with pytest.raises(ValidationError):
        InvoiceExtractionV3.model_validate(base(tax_components=[{"name": "VAT", "amount": 8025}]))


def test_identifiers_preserved_exactly_and_schema_exports():
    parsed = InvoiceExtractionV3.model_validate(base(purchase_order_number="PO-0042", payment_reference="0012-AB"))
    assert parsed.purchase_order_number == "PO-0042" and parsed.payment_reference == "0012-AB"
    schema = bridge_schema_v3()
    assert "tax_components" in schema["properties"] and "$ref" not in str(schema)
    assert "contract_version (integer 3)" in PROMPT_V3 and "tax_components" in PROMPT_V3
