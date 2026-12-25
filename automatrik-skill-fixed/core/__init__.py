"""Automatrik Invoice Validation Engine - Deterministic Decimal-based validation

Works with any AI extraction provider. No Wekoya dependency.
"""

from .financial_normalization import (
    NormalizationError,
    extract_verified_pdf_discount,
    normalize_currency,
    parse_money,
)
from .financial_validation import evaluate_financial_validation
from .finding_registry import make_finding, recommended_actions_from_findings
from .invoice_contract import validate_extraction
from .invoice_policy import decide
from .source_evidence import persist_verified_discount

__all__ = [
    "NormalizationError",
    "decide",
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
