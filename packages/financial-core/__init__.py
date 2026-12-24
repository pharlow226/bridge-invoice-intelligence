"""Automatrik Financial Validation Engine

Deterministic Decimal-based invoice validation independent of extraction provider.

Core exports:
- validate_extraction: Validate structured invoice data
- check_duplicate_invoice: Detect duplicate invoices by business identity
- InvalidInvoiceError: Exception for validation failures
"""

from .financial_normalization import (
    NormalizationError,
    extract_verified_pdf_discount,
    normalize_currency,
    parse_money,
)
from .financial_validation import evaluate_financial_validation
from .finding_registry import make_finding, recommended_actions_from_findings
from .invoice_contract import InvalidInvoiceError, validate_extraction
from .source_evidence import persist_verified_discount

__all__ = [
    "InvalidInvoiceError",
    "NormalizationError",
    "evaluate_financial_validation",
    "extract_verified_pdf_discount",
    "make_finding",
    "normalize_currency",
    "parse_money",
    "persist_verified_discount",
    "recommended_actions_from_findings",
    "validate_extraction",
]

__version__ = "0.1.0"
