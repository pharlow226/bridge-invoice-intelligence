#!/usr/bin/env python3
"""
Tests for Release 2: MCP Server and SDK

Verifies:
- Single invoice validation
- Batch processing (parallel and sequential)
- Performance metrics
- Error handling
- Idempotency across runs
"""

import sys
import hashlib
import json
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from mcp_sdk import InvoiceValidator


# Test data
VALID_INVOICE = {
    "supplier_name": "Automatrik Solutions",
    "supplier_tax_id": "AUTOMATRIK-2026-001",
    "invoice_number": "INV-2026-001",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "NGN",
    "line_items": [
        {"description": "Service 1", "quantity": 1, "unit_price": "1000.00"}
    ],
    "subtotal": "1000.00",
    "tax_rate": "7.5%",
    "tax": "75.00",
    "total": "1075.00",
    "category": "Professional Services",
    "missing_fields": [],
    "ambiguous_fields": [],
    "review_required": False,
    "review_reasons": [],
}

INVOICE_MISSING_TAX = {
    "supplier_name": "Test Corp",
    "supplier_tax_id": "TEST-2026-001",
    "invoice_number": "INV-2026-002",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "USD",
    "line_items": [
        {"description": "Product", "quantity": 2, "unit_price": "500.00"}
    ],
    "subtotal": "1000.00",
    "tax_rate": None,
    "tax": None,
    "total": "1000.00",
    "category": "Materials and Stock",
    "missing_fields": ["tax_rate", "tax"],
    "ambiguous_fields": [],
    "review_required": True,
    "review_reasons": ["Missing tax information"],
}


def test_single_validation():
    """Test single invoice validation"""
    print("[TEST] Single invoice validation")
    validator = InvoiceValidator()

    # Valid invoice
    result = validator.validate(VALID_INVOICE)
    assert result["success"] is True, "Validation should succeed"
    assert result["outcome"] in [
        "03_Processed",
        "04_Human_Review",
        "05_Failed",
    ], f"Invalid outcome: {result['outcome']}"
    assert "processing_time_ms" in result, "Should include processing time"
    assert result["processing_time_ms"] >= 0, "Processing time should be non-negative"
    assert result["processing_time_ms"] < 1000, "Should complete in <1 second"

    print(f"  [OK] Valid invoice: {result['outcome']}")
    print(f"    Processing time: {result['processing_time_ms']}ms")
    return True


def test_idempotency():
    """Test that same invoice produces identical results"""
    print("[TEST] Idempotency verification")
    validator = InvoiceValidator()

    # Run same invoice 3 times
    results = []
    for i in range(3):
        result = validator.validate(VALID_INVOICE)
        # Exclude timing from comparison
        result_copy = {k: v for k, v in result.items() if k != "processing_time_ms"}
        results.append(result_copy)

    # Hash each result
    hashes = []
    for result in results:
        result_json = json.dumps(result, sort_keys=True)
        h = hashlib.md5(result_json.encode()).hexdigest()
        hashes.append(h)

    # All hashes should be identical
    assert (
        len(set(hashes)) == 1
    ), f"Results not idempotent: {hashes}"

    print(f"  [OK] All 3 runs produced identical results")
    print(f"    Hash: {hashes[0]}")
    return True


def test_batch_parallel():
    """Test batch processing with parallel mode"""
    print("[TEST] Batch processing (parallel)")
    validator = InvoiceValidator(max_workers=2)

    invoices = [VALID_INVOICE, INVOICE_MISSING_TAX, VALID_INVOICE]
    result = validator.validate_batch(invoices, mode="parallel", max_workers=2)

    assert result["batch_stats"]["success"] is True, "Batch should succeed"
    assert len(result["results"]) == 3, f"Should have 3 results, got {len(result['results'])}"
    assert (
        result["batch_stats"]["total_invoices"] == 3
    ), "Should report 3 invoices processed"
    assert (
        result["batch_stats"]["passed"]
        + result["batch_stats"]["review"]
        + result["batch_stats"]["failed"]
        == 3
    ), "Should account for all invoices"
    assert (
        result["batch_stats"]["invoices_per_second"] > 0
    ), "Should have positive throughput"

    print(f"  [OK] Processed {result['batch_stats']['total_invoices']} invoices")
    print(
        f"    Passed: {result['batch_stats']['passed']}, "
        f"Review: {result['batch_stats']['review']}, "
        f"Failed: {result['batch_stats']['failed']}"
    )
    print(f"    Throughput: {result['batch_stats']['invoices_per_second']:.1f} inv/sec")
    print(f"    Total time: {result['batch_stats']['total_time_ms']}ms")
    return True


def test_batch_sequential():
    """Test batch processing with sequential mode"""
    print("[TEST] Batch processing (sequential)")
    validator = InvoiceValidator()

    invoices = [VALID_INVOICE, INVOICE_MISSING_TAX]
    result = validator.validate_batch(invoices, mode="sequential")

    assert result["batch_stats"]["success"] is True, "Batch should succeed"
    assert len(result["results"]) == 2, f"Should have 2 results, got {len(result['results'])}"
    # Total time should be >= individual times (allowing for rounding)
    assert (
        result["batch_stats"]["total_time_ms"]
        >= result["results"][0]["processing_time_ms"]
    ), "Total time should be >= first result time"

    print(f"  [OK] Sequential processing completed")
    print(f"    Total time: {result['batch_stats']['total_time_ms']}ms")
    return True


def test_explain_outcome():
    """Test outcome explanation"""
    print("[TEST] Outcome explanation")
    validator = InvoiceValidator()

    # Processed outcome
    explanation = validator.explain_outcome(
        "03_Processed", [], VALID_INVOICE
    )
    assert "summary" in explanation, "Should include summary"
    assert "ready for processing" in explanation["summary"].lower(), "Should mention processing"
    assert explanation["next_action"] == "Process invoice", "Should suggest processing"

    # Review outcome
    explanation = validator.explain_outcome(
        "04_Human_Review",
        ["MISSING_TAX_INFORMATION", "ARITHMETIC_MISMATCH"],
    )
    assert len(explanation["details"]) == 2, "Should explain both findings"
    assert any(
        d["finding"] == "MISSING_TAX_INFORMATION" for d in explanation["details"]
    ), "Should explain tax finding"

    # Failed outcome
    explanation = validator.explain_outcome(
        "05_Failed", ["INVALID_SCHEMA"]
    )
    assert "failed" in explanation["summary"].lower(), "Should mention failed"
    assert explanation["next_action"] == "Reject and request corrected invoice"

    print(f"  [OK] All outcome explanations working")
    return True


def test_error_handling():
    """Test error handling"""
    print("[TEST] Error handling")
    validator = InvoiceValidator()

    # Invalid invoice (missing required fields)
    invalid = {"supplier_name": "Test"}
    result = validator.validate(invalid)
    # Should handle gracefully (either fail or mark as failed outcome)
    assert result["outcome"] in ["05_Failed", "04_Human_Review"], "Should handle invalid data"
    assert "success" in result, "Should include success flag"

    print(f"  [OK] Error handling working")
    return True


def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("MCP SERVER TEST SUITE")
    print("=" * 60)

    tests = [
        test_single_validation,
        test_idempotency,
        test_batch_parallel,
        test_batch_sequential,
        test_explain_outcome,
        test_error_handling,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            if test():
                passed += 1
            else:
                failed += 1
        except AssertionError as e:
            print(f"  [FAILED] {e}")
            failed += 1
        except Exception as e:
            print(f"  [ERROR] {e}")
            failed += 1

        print()

    print("=" * 60)
    print(f"RESULTS: {passed}/{len(tests)} tests PASSED")
    print("=" * 60)

    if failed == 0:
        print("\n[PASSED] All tests passed! Release 2 (MCP) is ready.")
        return 0
    else:
        print(f"\n[FAILED] {failed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_tests())
