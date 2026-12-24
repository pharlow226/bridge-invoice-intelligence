"""Test that financial-core package imports correctly as a standalone module."""

import pytest


def test_financial_core_imports():
    """Verify all core functions are importable."""
    from financial_core import (
        InvalidInvoiceError,
        NormalizationError,
        evaluate_financial_validation,
        extract_verified_pdf_discount,
        make_finding,
        normalize_currency,
        parse_money,
        persist_verified_discount,
        recommended_actions_from_findings,
        validate_extraction,
    )

    assert callable(validate_extraction)
    assert callable(evaluate_financial_validation)
    assert callable(make_finding)
    assert issubclass(InvalidInvoiceError, Exception)
    assert issubclass(NormalizationError, Exception)


def test_validate_extraction_basic():
    """Basic smoke test of validate_extraction with minimal valid invoice."""
    from financial_core import validate_extraction

    invoice = {
        "supplier_name": "Test Supplier",
        "supplier_tax_id": "12345678",
        "invoice_number": "INV-001",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "currency": "NGN",
        "line_items": [
            {"description": "Item", "quantity": "1", "unit_price": "100.00", "amount": "100.00"}
        ],
        "subtotal": "100.00",
        "tax_rate": "7.5%",
        "tax": "7.50",
        "total": "107.50",
        "category": "Materials and Stock",
        "missing_fields": [],
        "ambiguous_fields": [],
        "review_required": False,
        "review_reasons": [],
    }

    result = validate_extraction(invoice, contract_version=1)
    assert result is not None
    assert "findings" in result
    assert "policy_outcome" in result
