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
