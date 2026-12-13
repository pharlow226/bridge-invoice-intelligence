from app.invoice_interpretation import interpret_invoice


def test_interpretation_preserves_multiple_tax_discrepancy():
    outcome = {
        "receipt": {"extraction": {"currency": "NGN", "subtotal": "107000.00",
                                   "tax": "8025.00", "tax_rate": "7.5%", "total": "117165.00"}},
        "decision": {"folder": "04_Human_Review", "arithmetic": {"total_matches": False},
                     "reason_codes": ["ARITHMETIC_MISMATCH"]},
    }
    result = interpret_invoice(outcome, "routed", "direct")
    assert result["status"] == "Needs review"
    assert result["destination"] == "04_Human_Review"
    assert result["comparisons"] == [{"field": "total", "extracted": "117165.00",
                                      "calculated": "115025.00", "difference": "2140.00"}]
    assert "original PDF" in result["next_actions"][0]
    assert result["reported_minor"] is None


def test_honors_saved_outcomes_and_does_not_invent_findings():
    assert interpret_invoice(None, "uncertain", "direct")["status"] == "Submission needs verification"
    assert interpret_invoice(None, "queued", "batch")["comparisons"] == []
    for destination, status in [("03_Processed", "Processed"), ("05_Failed", "Processing failed")]:
        result = interpret_invoice({"decision": {"folder": destination}}, "routed", "direct")
        assert result["status"] == status
    review = interpret_invoice({"decision": {"folder": "04_Human_Review",
                                            "reason_codes": ["DUPLICATE_INVOICE_NUMBER"]}},
                               "routed", "direct")
    assert "correction" in review["next_actions"][0]
    assert interpret_invoice({"decision": {"folder": "03_Processed"}}, "extracted", "direct")["destination"] is None

def test_zaveli_tax_mismatch_does_not_fail_total_reconciliation():
    extraction = {"currency": "NGN", "subtotal": "107000.00", "tax": "10165.00",
                  "tax_rate": "7.5%", "total": "117165.00"}
    outcome = {"receipt": {"extraction": extraction},
               "decision": {"folder": "04_Human_Review",
                            "arithmetic": {"tax_matches": False, "total_matches": True},
                            "reason_codes": ["ARITHMETIC_MISMATCH"]}}
    view = interpret_invoice(outcome, "routed", "direct")
    assert view["financial_checks"] == {"tax_matches": False, "total_matches": True}
    comparisons = {entry["field"]: entry for entry in view["comparisons"]}
    assert comparisons["tax"]["extracted"] == "10165.00"
    assert comparisons["tax"]["calculated"] == "8025.00"
    assert comparisons["tax"]["difference"] == "2140.00"
    assert comparisons["total"]["difference"] == "0.00"
    assert view["next_actions"] == ["Compare the tax breakdown with the original invoice before proceeding."]


def test_synthetic_policy_review_is_separate_from_financial_validation():
    outcome = {
        "receipt": {"extraction": {"currency": "NGN", "subtotal": "100.00", "tax": "7.50",
                                   "tax_rate": "7.5%", "total": "107.50"}},
        "decision": {"folder": "04_Human_Review", "document_classification": "SYNTHETIC",
                     "reason_codes": ["SYNTHETIC_DOCUMENT"],
                     "arithmetic": {"lines_match": True, "subtotal_matches": True,
                                    "discount_matches": True, "tax_matches": True,
                                    "total_matches": True},
                     "check_states": {"lines_match": "passed", "subtotal_matches": "passed",
                                      "discount_matches": "not_applicable", "tax_matches": "passed",
                                      "total_matches": "passed"}},
    }
    result = interpret_invoice(outcome, "routed", "direct")
    assert result["status"] == "Needs review"
    assert result["document_classification"] == "SYNTHETIC"
    assert result["check_states"]["total_matches"] == "passed"
    assert result["financial_validation"] == "Passed"
    assert result["document_classification_label"] == "Synthetic"
    assert "synthetic" in result["reason_for_review"].lower()
    portal_source = (__import__("pathlib").Path(__file__).resolve().parents[1] / "app/portal.html").read_text()
    assert 'element("h4","Reason for review")' in portal_source
    assert "No financial discrepancy was detected. Human Review is required by the active synthetic document safety policy." in portal_source
    assert "This synthetic invoice is not approved for payment" in portal_source


def test_synthetic_review_keeps_other_review_reasons_and_financial_failure_separate():
    outcome = {
        "receipt": {"extraction": {"currency": "NGN", "subtotal": "40000", "tax": "3000",
                                   "tax_rate": "7.5%", "total": "45000"}},
        "decision": {"folder": "04_Human_Review", "document_classification": "SYNTHETIC",
                     "reason_codes": ["SYNTHETIC_DOCUMENT", "NOT_PAYABLE_MARKING", "ARITHMETIC_MISMATCH"],
                     "check_states": {"subtotal_matches": "passed", "tax_matches": "passed",
                                      "total_matches": "failed"},
                     "findings": [{"code": "SYNTHETIC_DOCUMENT_CLASSIFICATION", "label": "Synthetic document"},
                                  {"code": "NOT_PAYABLE_MARKING", "label": "Explicit Not Payable restriction"},
                                  {"code": "TOTAL_CALCULATION_DISCREPANCY", "label": "Total calculation discrepancy"}]}}
    result = interpret_invoice(outcome, "routed", "direct")
    assert result["financial_validation"] == "Failed"
    assert result["document_classification_label"] == "Synthetic"
    assert result["review_reasons"] == ["The active synthetic document safety policy requires Human Review.",
                                        "Synthetic document", "Explicit Not Payable restriction",
                                        "Total calculation discrepancy"]


def test_legacy_review_and_uncheckable_validation_have_specific_safe_projection():
    result = interpret_invoice({"receipt": {"extraction": {}},
                                "decision": {"folder": "04_Human_Review", "reason_codes": ["SYNTHETIC_DOCUMENT"],
                                             "check_states": {"tax_matches": "uncheckable"}}},
                               "routed", "direct")
    assert result["financial_validation"] == "Uncheckable"
    assert result["document_classification_label"] == "Unknown"
    assert result["review_reasons"]
    assert "synthetic" in result["review_reasons"][0].lower()
