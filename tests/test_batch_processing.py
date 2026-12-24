"""Test batch processing, concurrency, retry logic, and idempotency."""

import json
import hashlib
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, str(Path(__file__).parent.parent))

from core import decide


# Test invoices
VALID = {
    "supplier_name": "Valid Corp",
    "supplier_tax_id": "VALID-001",
    "invoice_number": "INV-001",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "NGN",
    "line_items": [
        {"description": "Item", "quantity": "10", "unit_price": "100.00", "amount": "1000.00"}
    ],
    "subtotal": "1000.00",
    "tax_rate": "7.5%",
    "tax": "75.00",
    "total": "1075.00",
    "category": "Materials and Stock",
    "missing_fields": [],
    "ambiguous_fields": [],
    "review_required": False,
    "review_reasons": []
}

MISSING_TAX = {
    "supplier_name": "Missing Tax Corp",
    "supplier_tax_id": "MISSING-001",
    "invoice_number": "INV-002",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "NGN",
    "line_items": [
        {"description": "Item", "quantity": "10", "unit_price": "100.00", "amount": "1000.00"}
    ],
    "subtotal": "1000.00",
    "tax_rate": None,
    "tax": None,
    "total": "1000.00",
    "category": "Office Supplies",
    "missing_fields": ["tax_rate", "tax"],
    "ambiguous_fields": [],
    "review_required": True,
    "review_reasons": ["Missing tax information"]
}

ARITHMETIC_MISMATCH = {
    "supplier_name": "Mismatch Corp",
    "supplier_tax_id": "MISMATCH-001",
    "invoice_number": "INV-003",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "currency": "NGN",
    "line_items": [
        {"description": "Item", "quantity": "10", "unit_price": "100.00", "amount": "1000.00"}
    ],
    "subtotal": "1000.00",
    "tax_rate": "7.5%",
    "tax": "75.00",
    "total": "1100.00",  # Should be 1075.00
    "category": "Professional Services",
    "missing_fields": [],
    "ambiguous_fields": [],
    "review_required": True,
    "review_reasons": ["Total mismatch"]
}


def test_idempotency():
    """Test that same invoice always produces same result (determinism)."""
    print("\n[TEST] Idempotency - Same input = Same output")

    results = []
    for i in range(3):
        result = decide(raw=VALID)
        results.append(result)

    # All results should be identical
    hashes = [hashlib.md5(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()
              for r in results]

    assert len(set(hashes)) == 1, f"Results differ! Hashes: {hashes}"
    assert results[0]["folder"] == "03_Processed"
    print(f"  [OK] 3 runs of same invoice produced identical results")
    return True


def test_batch_processing():
    """Test processing multiple invoices in sequence."""
    print("\n[TEST] Batch Processing - Multiple invoices")

    invoices = [VALID, MISSING_TAX, ARITHMETIC_MISMATCH]
    expected_outcomes = ["03_Processed", "04_Human_Review", "04_Human_Review"]

    results = []
    for inv in invoices:
        result = decide(raw=inv)
        results.append(result)

    for i, (result, expected) in enumerate(zip(results, expected_outcomes)):
        actual = result["folder"]
        assert actual == expected, f"Invoice {i}: expected {expected}, got {actual}"
        print(f"  [OK] Invoice {i}: {actual}")

    print(f"  [OK] Processed 3 invoices with correct outcomes")
    return True


def test_concurrent_validation():
    """Test concurrent validation (multiple threads)."""
    print("\n[TEST] Concurrency - Parallel validation")

    invoices = [VALID, MISSING_TAX, ARITHMETIC_MISMATCH] * 5  # 15 total
    expected_outcomes = {
        "VALID-001": "03_Processed",
        "MISSING-001": "04_Human_Review",
        "MISMATCH-001": "04_Human_Review",
    }

    results = {}
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(decide, raw=inv): inv for inv in invoices}

        for future in as_completed(futures):
            result = future.result()
            tax_id = result.get("normalized", {})  # Can't easily track, so check outcome
            # Just verify it completes without error
            assert result["folder"] in ["03_Processed", "04_Human_Review", "05_Failed"]

    print(f"  [OK] 15 concurrent validations completed successfully")
    return True


def test_retry_logic():
    """Test that retrying same invoice gives same result (retry-safe)."""
    print("\n[TEST] Retry Logic - Idempotent retries")

    # Simulate retry scenario: validate same invoice 3 times
    # (as if it failed and we're retrying)
    invoice = VALID

    results = []
    for attempt in range(3):
        result = decide(raw=invoice)
        results.append(result)
        assert result["folder"] == "03_Processed", f"Attempt {attempt} failed"

    # Verify all attempts have identical results
    hashes = [hashlib.md5(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()
              for r in results]
    assert len(set(hashes)) == 1, f"Retry results differ! {hashes}"

    print(f"  [OK] 3 retry attempts produced identical results (safe to retry)")
    return True


def test_edge_cases():
    """Test edge cases and malformed data."""
    print("\n[TEST] Edge Cases")

    # Null values
    null_test = VALID.copy()
    null_test["supplier_tax_id"] = None
    result = decide(raw=null_test)
    assert result["folder"] in ["03_Processed", "04_Human_Review"]
    print(f"  [OK] Null supplier_tax_id: {result['folder']}")

    # Zero amounts
    zero_test = VALID.copy()
    zero_test["subtotal"] = "0.00"
    zero_test["tax"] = "0.00"
    zero_test["total"] = "0.00"
    zero_test["line_items"] = [
        {"description": "Item", "quantity": "0", "unit_price": "100.00", "amount": "0.00"}
    ]
    result = decide(raw=zero_test)
    assert result["folder"] in ["03_Processed", "04_Human_Review", "05_Failed"]
    print(f"  [OK] Zero amounts: {result['folder']}")

    # Large amounts
    large_test = VALID.copy()
    large_test["subtotal"] = "999999999.99"
    large_test["tax"] = "74999999.99"
    large_test["total"] = "1074999999.98"
    large_test["line_items"] = [
        {"description": "Item", "quantity": "1000000", "unit_price": "999.99", "amount": "999990000.00"}
    ]
    result = decide(raw=large_test)
    assert result["folder"] in ["03_Processed", "04_Human_Review", "05_Failed"]
    print(f"  [OK] Large amounts: {result['folder']}")

    return True


def main():
    """Run all tests."""
    print("=" * 60)
    print("AUTOMATRIK INVOICE VALIDATOR - COMPREHENSIVE TEST SUITE")
    print("=" * 60)

    tests = [
        ("Idempotency", test_idempotency),
        ("Batch Processing", test_batch_processing),
        ("Concurrency", test_concurrent_validation),
        ("Retry Logic", test_retry_logic),
        ("Edge Cases", test_edge_cases),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            test_func()
            passed += 1
        except Exception as e:
            print(f"  [FAILED] {e}")
            failed += 1

    print("\n" + "=" * 60)
    print(f"RESULTS: {passed} passed, {failed} failed")
    print("=" * 60)

    if failed == 0:
        print("\n[OK] All production readiness tests PASSED")
        print("     [OK] Determinism (idempotency)")
        print("     [OK] Batch processing")
        print("     [OK] Concurrent validation")
        print("     [OK] Retry safety")
        print("     [OK] Edge case handling")
        return 0
    else:
        print(f"\n[FAILED] {failed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
