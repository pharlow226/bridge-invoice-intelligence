# Automatrik Financial Validation Engine

Deterministic Decimal-based invoice validation independent of extraction provider.

## Purpose

The financial validation engine performs deterministic checks on structured invoice data. It is **provider-agnostic**: the customer's AI, your system, or any external extraction service can provide the structured invoice data, and the engine will validate it using Decimal arithmetic and policy rules.

## Core Capabilities

- **Decimal arithmetic validation**: Verify subtotals, taxes, and totals with explicit rounding rules
- **Multi-currency support**: Validate that currency is consistent across the invoice
- **Tax reconciliation**: Check declared tax amounts against declared rates
- **Duplicate detection**: Identify exact and potential business duplicates
- **Policy enforcement**: Route invoices based on configurable validation rules
- **Evidence tracking**: Record why each invoice passed or failed validation
- **PDF-grounded verification**: Optional independent verification from PDF text

## Installation

```bash
pip install automatrik-financial-core
```

## Usage

```python
from financial_core import validate_extraction

# Extracted invoice data (from AI or manual entry)
invoice = {
    "supplier_name": "ABC Industrial Supplies Ltd",
    "supplier_tax_id": "12345678-0001",
    "invoice_number": "INV-2026-001",
    "invoice_date": "04/12/2026",
    "due_date": "18/12/2026",
    "currency": "NGN",
    "line_items": [
        {"description":"Electrical cables","quantity":"10","unit_price":"15000.00","amount":"150000.00"},
        {"description":"Circuit breakers","quantity":"5","unit_price":"20000.00","amount":"100000.00"}
    ],
    "subtotal":"250000.00",
    "tax_rate":"7.5%",
    "tax":"18750.00",
    "total":"268750.00",
    "category":"Materials and Stock",
}

# Validate the invoice
result = validate_extraction(invoice, contract_version=1)
print(result)
# Output: {"findings": [...], "policy_outcome": "03_Processed", ...}
```

## Schema

The engine expects a 16-field extraction contract:

1. `supplier_name`: String
2. `supplier_tax_id`: String or null
3. `invoice_number`: String or null
4. `invoice_date`: Date string (YYYY-MM-DD or locale format)
5. `due_date`: Date string or null
6. `currency`: Currency code (e.g., NGN, USD, EUR)
7. `line_items`: Array of line item objects
8. `subtotal`: Decimal string
9. `tax_rate`: Percentage string
10. `tax`: Decimal string or null
11. `total`: Decimal string
12. `category`: Classification from fixed list
13. `missing_fields`: Array of field names
14. `ambiguous_fields`: Array of field names
15. `review_required`: Boolean (from extraction model)
16. `review_reasons`: Array of reason strings

## Validation Outcomes

The engine returns one of three outcomes:

- `03_Processed`: Invoice passed all checks and is ready for payment authorization
- `04_Human_Review`: Invoice has findings or policy flags that require human review
- `05_Failed`: Invoice has critical failures and cannot proceed

## Policy Configuration

Validation policy is controlled by environment variable and policy objects:

- `INVOICE_SYNTHETIC_POLICY`: "review" (default) or "allow_demo"
- Policy rules determine routing based on findings and business logic

## Determinism Guarantee

The validation engine produces **identical results** given identical inputs:

- No external API calls
- No randomization
- Decimal arithmetic with explicit rounding
- Deterministic duplicate detection
- Policy outcomes based solely on data and configuration

## No I/O

The engine does **not**:

- Access databases
- Call external APIs
- Read files (PDF content is passed as bytes, not files)
- Write to disk
- Authenticate with any provider

## License

Source-Available Evaluation License v1.0

The engine is provided for evaluation and customer use. Commercial use, reselling, and MCP wrapper distribution require separate licensing.
