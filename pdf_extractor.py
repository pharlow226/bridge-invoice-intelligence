#!/usr/bin/env python3
"""
PDF Invoice Extractor - Convert PDF files to 16-field JSON

This module extracts invoice data from PDF files using Claude Vision API.
Works with:
- Claude 3.5 Sonnet (vision capability)
- Local PDF files
- Uploaded PDF streams

Output: 16-field JSON for validation engine
"""

import json
import base64
from pathlib import Path
from typing import Dict, Any, Optional


class PDFInvoiceExtractor:
    """
    Extract invoice data from PDF files using Claude Vision API

    Usage:
        extractor = PDFInvoiceExtractor(api_key="sk-...")
        invoice_json = extractor.extract_from_file("invoice.pdf")

        # Then validate
        validator = InvoiceValidator()
        result = validator.validate(invoice_json)
    """

    def __init__(self, api_key: Optional[str] = None):
        """Initialize extractor with Anthropic API key"""
        self.api_key = api_key or self._get_api_key()
        self.client = None
        self._init_client()

    def _get_api_key(self) -> str:
        """Get API key from environment"""
        import os
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise ValueError("ANTHROPIC_API_KEY environment variable not set")
        return key

    def _init_client(self):
        """Initialize Anthropic client"""
        try:
            from anthropic import Anthropic
            self.client = Anthropic(api_key=self.api_key)
        except ImportError:
            print("WARNING: anthropic library not installed")
            print("Install with: pip install anthropic")

    def extract_from_file(self, pdf_path: str) -> Dict[str, Any]:
        """
        Extract invoice data from PDF file

        Args:
            pdf_path: Path to PDF file

        Returns:
            16-field invoice JSON
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        if not pdf_path.suffix.lower() == ".pdf":
            raise ValueError(f"Not a PDF file: {pdf_path}")

        # Read PDF and encode as base64
        with open(pdf_path, "rb") as f:
            pdf_data = base64.standard_b64encode(f.read()).decode("utf-8")

        return self.extract_from_base64(pdf_data)

    def extract_from_base64(self, pdf_base64: str) -> Dict[str, Any]:
        """
        Extract invoice data from base64-encoded PDF

        Args:
            pdf_base64: Base64-encoded PDF data

        Returns:
            16-field invoice JSON
        """
        if not self.client:
            raise RuntimeError("Anthropic client not initialized")

        # Prompt for Claude to extract 16-field invoice data
        extraction_prompt = """
Extract invoice data from this PDF and return a JSON object with these exact 16 fields:

{
  "supplier_name": "string",
  "supplier_tax_id": "string or null",
  "invoice_number": "string",
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD or null",
  "currency": "ISO code (NGN, USD, GBP, EUR, etc.)",
  "line_items": [{"description": "string", "quantity": number, "unit_price": "decimal", "amount": "decimal"}],
  "subtotal": "decimal string",
  "tax_rate": "percentage string (e.g. '7.5%') or null",
  "tax": "decimal string or null",
  "total": "decimal string",
  "category": "Materials and Stock | Office Supplies | IT and Software | Professional Services | Utilities | Transport and Logistics | Equipment and Machinery | Maintenance and Repairs | Rent and Facilities | Marketing and Advertising | Other | Unclassified",
  "missing_fields": ["list of fields that are null or empty"],
  "ambiguous_fields": ["list of fields that are unclear"],
  "review_required": true/false,
  "review_reasons": ["list of reasons why human review needed"]
}

IMPORTANT:
- Extract EXACT values from PDF (do not estimate or assume)
- If a field is not in the PDF, set to null and add to missing_fields
- If a field is unclear, add to ambiguous_fields
- Use currency code from PDF (e.g., NGN, USD, GBP)
- Format dates as YYYY-MM-DD
- Format amounts as decimal strings (e.g., "1000.00")
- Only return valid JSON, no markdown or explanation
"""

        # Call Claude with vision
        message = self.client.messages.create(
            model="claude-3-5-sonnet-20241022",  # Use Claude 3.5 Sonnet (has vision)
            max_tokens=2000,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "application/pdf",
                                "data": pdf_base64,
                            },
                        },
                        {
                            "type": "text",
                            "text": extraction_prompt,
                        }
                    ],
                }
            ],
        )

        # Parse response
        response_text = message.content[0].text

        # Extract JSON from response
        try:
            # Try direct JSON parsing
            invoice_json = json.loads(response_text)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code block
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                json_str = response_text[start:end].strip()
                invoice_json = json.loads(json_str)
            elif "```" in response_text:
                start = response_text.find("```") + 3
                end = response_text.find("```", start)
                json_str = response_text[start:end].strip()
                invoice_json = json.loads(json_str)
            else:
                raise ValueError(f"Could not parse response as JSON: {response_text}")

        return invoice_json

    def validate_extraction(self, invoice_json: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate that extracted JSON has all 16 required fields

        Args:
            invoice_json: Extracted invoice data

        Returns:
            Validation result
        """
        required_fields = [
            "supplier_name",
            "supplier_tax_id",
            "invoice_number",
            "invoice_date",
            "due_date",
            "currency",
            "line_items",
            "subtotal",
            "tax_rate",
            "tax",
            "total",
            "category",
            "missing_fields",
            "ambiguous_fields",
            "review_required",
            "review_reasons",
        ]

        missing = [f for f in required_fields if f not in invoice_json]
        if missing:
            return {
                "valid": False,
                "error": f"Missing fields: {missing}",
                "data": invoice_json,
            }

        return {"valid": True, "data": invoice_json}


# Usage example
if __name__ == "__main__":
    import sys
    from mcp_sdk import InvoiceValidator

    if len(sys.argv) < 2:
        print("Usage: python pdf_extractor.py <pdf_file>")
        print("\nExample:")
        print("  python pdf_extractor.py invoice.pdf")
        sys.exit(1)

    pdf_file = sys.argv[1]

    # Extract from PDF
    print(f"Extracting from {pdf_file}...")
    extractor = PDFInvoiceExtractor()
    invoice_json = extractor.extract_from_file(pdf_file)

    # Validate extraction
    validation = extractor.validate_extraction(invoice_json)
    if not validation["valid"]:
        print(f"ERROR: {validation['error']}")
        sys.exit(1)

    print("✓ Extracted successfully")
    print(json.dumps(invoice_json, indent=2))

    # Validate with Automatrik
    print("\n" + "=" * 60)
    print("VALIDATING WITH AUTOMATRIK...")
    print("=" * 60)
    validator = InvoiceValidator()
    result = validator.validate(invoice_json)

    print(f"\nOutcome: {result['outcome']}")
    print(f"Findings: {result['findings']}")
    print(f"Time: {result['processing_time_ms']}ms")

    if result["findings"]:
        print("\nExplanation:")
        explanation = validator.explain_outcome(
            result["outcome"], result["findings"], invoice_json
        )
        print(json.dumps(explanation, indent=2))
