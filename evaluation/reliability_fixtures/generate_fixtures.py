"""Generate sanitized synthetic development fixtures for financial reliability regression tests.

Strictly separate from the frozen 20-case evaluation benchmark (evaluation/manifest.csv:
13 practice + 7 private held-out cases remain untouched).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_simple_pdf(lines: list[str]) -> bytes:
    """Create a minimal, standards-compliant single-page PDF 1.4 with Helvetica text."""
    stream_parts = ["BT", "/F1 11 Tf", "50 780 Td", "16 TL"]
    for idx, line in enumerate(lines):
        escaped = _escape_pdf_text(line)
        stream_parts.append(f"({escaped}) Tj" if idx == 0 else f"T* ({escaped}) Tj")
    stream_parts.append("ET")
    stream = "\n".join(stream_parts).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


FIXTURES = {
    "orvellan-wrong-total": {
        "pdf_lines": [
            "Supplier Invoice",
            "Synthetic development fixture",
            "Supplier: Orvellan Logistics Ltd",
            "Supplier Tax ID: DEV-TIN-ORV-044",
            "Invoice Number: ORV-2026-044",
            "Invoice Date: 10 December 2026",
            "Due Date: 24 December 2026",
            "Currency: NGN",
            "Description Qty Unit Price Amount",
            "Regional courier dispatch 3 18,000.00 54,000.00",
            "Subtotal: 54,000.00",
            "VAT (7.5%): 4,050.00",
            "Total: 60,050.00",
        ],
        "extraction": {
            "contract_version": 2,
            "supplier_name": "Orvellan Logistics Ltd",
            "supplier_tax_id": "DEV-TIN-ORV-044",
            "invoice_number": "ORV-2026-044",
            "invoice_date": "10 December 2026",
            "due_date": "24 December 2026",
            "currency": "NGN",
            "line_items": [
                {"description": "Regional courier dispatch", "quantity": "3", "unit_price": "18,000.00", "amount": "54,000.00"},
            ],
            "subtotal": "54,000.00",
            "discounts": [],
            "discount_total": None,
            "taxable_amount": None,
            "tax_rate": "7.5%",
            "tax": "4,050.00",
            "total": "60,050.00",
            "category": "Transport and Logistics",
            "missing_fields": [],
            "ambiguous_fields": [],
            "review_required": False,
            "review_reasons": [],
        },
        "expected_folder": "04_Human_Review",
        "expected_reason_codes": ["ARITHMETIC_MISMATCH"],
        "expected_total_difference": "2000.00",
    },
    "cendrix-multi-item": {
        "pdf_lines": [
            "Supplier Invoice",
            "Synthetic development fixture",
            "Supplier: Cendrix Hardware Supply",
            "Supplier Tax ID: DEV-TIN-CNX-109",
            "Invoice Number: CNX-2026-109",
            "Invoice Date: 10 December 2026",
            "Due Date: 24 December 2026",
            "Currency: NGN",
            "Description Qty Unit Price Amount",
            "Cable trunking 10 2,500.00 25,000.00",
            "Mounting brackets 20 1,250.00 25,000.00",
            "Distribution board 1 30,000.00 30,000.00",
            "Subtotal: 80,000.00",
            "VAT (7.5%): 6,000.00",
            "Total: 86,000.00",
        ],
        "extraction": {
            "contract_version": 2,
            "supplier_name": "Cendrix Hardware Supply",
            "supplier_tax_id": "DEV-TIN-CNX-109",
            "invoice_number": "CNX-2026-109",
            "invoice_date": "10 December 2026",
            "due_date": "24 December 2026",
            "currency": "NGN",
            "line_items": [
                {"description": "Cable trunking", "quantity": "10", "unit_price": "2,500.00", "amount": "25,000.00"},
                {"description": "Mounting brackets", "quantity": "20", "unit_price": "1,250.00", "amount": "25,000.00"},
                {"description": "Distribution board", "quantity": "1", "unit_price": "30,000.00", "amount": "30,000.00"},
            ],
            "subtotal": "80,000.00",
            "discounts": [],
            "discount_total": None,
            "taxable_amount": None,
            "tax_rate": "7.5%",
            "tax": "6,000.00",
            "total": "86,000.00",
            "category": "Materials and Stock",
            "missing_fields": [],
            "ambiguous_fields": [],
            "review_required": False,
            "review_reasons": [],
        },
        "expected_folder": "03_Processed",
        "expected_reason_codes": [],
    },
    "velmora-standard": {
        "pdf_lines": [
            "Supplier Invoice",
            "Synthetic development fixture",
            "Supplier: Velmora Tech Services",
            "Supplier Tax ID: DEV-TIN-VLM-205",
            "Invoice Number: VLM-2026-205",
            "Invoice Date: 10 December 2026",
            "Due Date: 24 December 2026",
            "Currency: NGN",
            "Description Qty Unit Price Amount",
            "Managed firewall monitoring 1 NGN 40,000.00 NGN 40,000.00",
            "Subtotal: NGN 40,000.00",
            "VAT (7.5%): NGN 3,000.00",
            "Total: NGN 43,000.00",
        ],
        "extraction": {
            "contract_version": 2,
            "supplier_name": "Velmora Tech Services",
            "supplier_tax_id": "DEV-TIN-VLM-205",
            "invoice_number": "VLM-2026-205",
            "invoice_date": "10 December 2026",
            "due_date": "24 December 2026",
            "currency": "NGN",
            "line_items": [
                {"description": "Managed firewall monitoring", "quantity": "1", "unit_price": "₦40,000.00", "amount": "₦40,000.00"},
            ],
            "subtotal": "₦40,000.00",
            "discounts": [],
            "discount_total": None,
            "taxable_amount": None,
            "tax_rate": "7.5%",
            "tax": "₦3,000.00",
            "total": "₦43,000.00",
            "category": "IT and Software",
            "missing_fields": [],
            "ambiguous_fields": [],
            "review_required": False,
            "review_reasons": [],
        },
        "expected_folder": "03_Processed",
        "expected_reason_codes": [],
    },
    "percentage-discount-pretax": {
        "pdf_lines": [
            "Supplier Invoice",
            "Synthetic development fixture",
            "Supplier: Kestrel Paper Merchants",
            "Supplier Tax ID: DEV-TIN-KPM-301",
            "Invoice Number: KPM-2026-301",
            "Invoice Date: 10 December 2026",
            "Due Date: 24 December 2026",
            "Currency: NGN",
            "Description Qty Unit Price Amount",
            "Archival paper cartons 20 5,000.00 100,000.00",
            "Subtotal: 100,000.00",
            "Trade Discount (10%): 10,000.00",
            "Taxable Amount: 90,000.00",
            "VAT (7.5%): 6,750.00",
            "Total: 96,750.00",
        ],
        "extraction": {
            "contract_version": 2,
            "supplier_name": "Kestrel Paper Merchants",
            "supplier_tax_id": "DEV-TIN-KPM-301",
            "invoice_number": "KPM-2026-301",
            "invoice_date": "10 December 2026",
            "due_date": "24 December 2026",
            "currency": "NGN",
            "line_items": [
                {"description": "Archival paper cartons", "quantity": "20", "unit_price": "5,000.00", "amount": "100,000.00"},
            ],
            "subtotal": "100,000.00",
            "discounts": [
                {"description": "Trade Discount", "kind": "percentage", "rate": "10%", "amount": "10,000.00", "application": "pre_tax"},
            ],
            "discount_total": "10,000.00",
            "taxable_amount": "90,000.00",
            "tax_rate": "7.5%",
            "tax": "6,750.00",
            "total": "96,750.00",
            "category": "Office Supplies",
            "missing_fields": [],
            "ambiguous_fields": [],
            "review_required": False,
            "review_reasons": [],
        },
        "expected_folder": "03_Processed",
        "expected_reason_codes": [],
    },
    "post-tax-discount": {
        "pdf_lines": [
            "Supplier Invoice",
            "Synthetic development fixture",
            "Supplier: Solberg Office Cleaning",
            "Supplier Tax ID: DEV-TIN-SOC-402",
            "Invoice Number: SOC-2026-402",
            "Invoice Date: 10 December 2026",
            "Due Date: 24 December 2026",
            "Currency: NGN",
            "Description Qty Unit Price Amount",
            "Monthly office sanitation 2 20,000.00 40,000.00",
            "Subtotal: 40,000.00",
            "VAT (7.5%): 3,000.00",
            "Loyalty Discount: 2,000.00",
            "Total: 41,000.00",
        ],
        "extraction": {
            "contract_version": 2,
            "supplier_name": "Solberg Office Cleaning",
            "supplier_tax_id": "DEV-TIN-SOC-402",
            "invoice_number": "SOC-2026-402",
            "invoice_date": "10 December 2026",
            "due_date": "24 December 2026",
            "currency": "NGN",
            "line_items": [
                {"description": "Monthly office sanitation", "quantity": "2", "unit_price": "20,000.00", "amount": "40,000.00"},
            ],
            "subtotal": "40,000.00",
            "discounts": [
                {"description": "Loyalty Discount", "kind": "fixed", "rate": None, "amount": "2,000.00", "application": "post_tax"},
            ],
            "discount_total": "2,000.00",
            "taxable_amount": None,
            "tax_rate": "7.5%",
            "tax": "3,000.00",
            "total": "41,000.00",
            "category": "Maintenance and Repairs",
            "missing_fields": [],
            "ambiguous_fields": [],
            "review_required": False,
            "review_reasons": [],
        },
        "expected_folder": "03_Processed",
        "expected_reason_codes": [],
    },
    "not-payable-synthetic": {
        "pdf_lines": [
            "Synthetic test document | Not payable",
            "Supplier: Halcyon Demo Printing",
            "Supplier Tax ID: DEV-TIN-HDP-505",
            "Invoice Number: HDP-2026-505",
            "Invoice Date: 10 December 2026",
            "Due Date: 24 December 2026",
            "Currency: NGN",
            "Description Qty Unit Price Amount",
            "Sample banners 5 10,000.00 50,000.00",
            "Subtotal: 50,000.00",
            "VAT (7.5%): 3,750.00",
            "Total: 53,750.00",
            "All parties and transaction details are fictional. No payment should be made.",
        ],
        "extraction": {
            "contract_version": 2,
            "supplier_name": "Halcyon Demo Printing",
            "supplier_tax_id": "DEV-TIN-HDP-505",
            "invoice_number": "HDP-2026-505",
            "invoice_date": "10 December 2026",
            "due_date": "24 December 2026",
            "currency": "NGN",
            "line_items": [
                {"description": "Sample banners", "quantity": "5", "unit_price": "10,000.00", "amount": "50,000.00"},
            ],
            "subtotal": "50,000.00",
            "discounts": [],
            "discount_total": None,
            "taxable_amount": None,
            "tax_rate": "7.5%",
            "tax": "3,750.00",
            "total": "53,750.00",
            "category": "Marketing and Advertising",
            "missing_fields": [],
            "ambiguous_fields": [],
            "review_required": False,
            "review_reasons": [],
        },
        "expected_folder": "04_Human_Review",
        "expected_reason_codes": ["NOT_PAYABLE_MARKING"],
    },
}


def main() -> None:
    manifest = {}
    for name, spec in FIXTURES.items():
        pdf_bytes = build_simple_pdf(spec["pdf_lines"])
        pdf_path = OUT_DIR / f"{name}.pdf"
        json_path = OUT_DIR / f"{name}.json"
        pdf_path.write_bytes(pdf_bytes)
        record = {k: v for k, v in spec.items() if k != "pdf_lines"}
        record["sha256"] = hashlib.sha256(pdf_bytes).hexdigest()
        json_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        manifest[name] = {
            "pdf": pdf_path.name,
            "json": json_path.name,
            "sha256": record["sha256"],
            "expected_folder": spec["expected_folder"],
            "expected_reason_codes": spec["expected_reason_codes"],
        }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(FIXTURES)} reliability fixtures in {OUT_DIR}")


if __name__ == "__main__":
    main()
