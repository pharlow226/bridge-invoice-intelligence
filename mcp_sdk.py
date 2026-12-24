#!/usr/bin/env python3
"""
Automatrik Invoice Intelligence SDK

High-level Python API for invoice validation.
Used by MCP server, CLI, and direct Python applications.
"""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from core import decide


class InvoiceValidator:
    """
    High-level validator for single and batch invoice processing.

    Usage:
        validator = InvoiceValidator()
        result = validator.validate(invoice_dict)
        print(result["outcome"])  # 03_Processed, 04_Human_Review, or 05_Failed
    """

    def __init__(self, max_workers: int = 5, timeout_seconds: int = 60):
        """Initialize validator"""
        self.max_workers = max_workers
        self.timeout_seconds = timeout_seconds

    def validate(self, invoice: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate single invoice

        Args:
            invoice: Invoice dictionary with 16 required fields

        Returns:
            {
                "outcome": "03_Processed" | "04_Human_Review" | "05_Failed",
                "findings": [...],
                "arithmetic": {...},
                "reasons": [...],
                "processing_time_ms": int
            }
        """
        start = time.time()
        try:
            result = decide(raw=invoice)
            elapsed_ms = int((time.time() - start) * 1000)

            return {
                "outcome": result.get("outcome", "05_Failed"),
                "folder": result.get("folder", "05_Failed"),
                "findings": result.get("findings", []),
                "arithmetic": result.get("arithmetic", {}),
                "reasons": result.get("reasons", []),
                "version": 1,
                "contract_version": 1,
                "processing_time_ms": elapsed_ms,
                "success": True,
            }
        except Exception as e:
            elapsed_ms = int((time.time() - start) * 1000)
            return {
                "outcome": "05_Failed",
                "folder": "05_Failed",
                "findings": ["VALIDATION_ERROR"],
                "error": str(e),
                "success": False,
                "processing_time_ms": elapsed_ms,
            }

    def validate_batch(
        self,
        invoices: List[Dict[str, Any]],
        mode: str = "parallel",
        max_workers: Optional[int] = None,
        timeout_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Validate multiple invoices

        Args:
            invoices: List of invoice dictionaries
            mode: "parallel" or "sequential"
            max_workers: Override default worker count
            timeout_seconds: Override default timeout

        Returns:
            {
                "results": [...],
                "batch_stats": {
                    "total_invoices": int,
                    "passed": int,
                    "review": int,
                    "failed": int,
                    "total_time_ms": int,
                    "avg_time_per_invoice_ms": float,
                    "invoices_per_second": float
                }
            }
        """
        start_time = time.time()
        workers = max_workers or self.max_workers
        results = []
        passed = review = failed = 0

        try:
            if mode == "parallel":
                with ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = {
                        executor.submit(self.validate, inv): i
                        for i, inv in enumerate(invoices)
                    }
                    for future in as_completed(futures):
                        result = future.result()
                        results.append(result)
            else:  # sequential
                for inv in invoices:
                    result = self.validate(inv)
                    results.append(result)

            # Count outcomes
            for r in results:
                outcome = r.get("outcome", "05_Failed")
                if outcome == "03_Processed":
                    passed += 1
                elif outcome == "04_Human_Review":
                    review += 1
                else:
                    failed += 1

        except Exception as e:
            return {
                "error": str(e),
                "results": [],
                "batch_stats": {
                    "total_invoices": len(invoices),
                    "error": str(e),
                    "success": False,
                },
            }

        total_ms = int((time.time() - start_time) * 1000)
        avg_ms = total_ms / len(invoices) if invoices else 0
        inv_per_sec = (len(invoices) / (total_ms / 1000)) if total_ms > 0 else 0

        return {
            "results": results,
            "batch_stats": {
                "total_invoices": len(invoices),
                "passed": passed,
                "review": review,
                "failed": failed,
                "total_time_ms": total_ms,
                "avg_time_per_invoice_ms": round(avg_ms, 2),
                "invoices_per_second": round(inv_per_sec, 2),
                "success": True,
            },
        }

    def explain_outcome(
        self,
        outcome: str,
        findings: List[str],
        invoice: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Get human-readable explanation of outcome

        Args:
            outcome: "03_Processed", "04_Human_Review", or "05_Failed"
            findings: List of finding codes
            invoice: Optional invoice data for context

        Returns:
            {
                "summary": str,
                "details": [{
                    "finding": str,
                    "explanation": str,
                    "action": str
                }],
                "next_action": str
            }
        """
        explanations = {
            "MISSING_TAX_INFORMATION": {
                "explanation": "Tax rate and/or tax amount not found in extracted data",
                "action": "Verify tax calculation from source document",
            },
            "ARITHMETIC_MISMATCH": {
                "explanation": "Invoice totals do not match extracted line items",
                "action": "Verify arithmetic and correct discrepancies",
            },
            "AMBIGUOUS_FIELD": {
                "explanation": "One or more fields could not be interpreted unambiguously",
                "action": "Clarify ambiguous fields with supplier",
            },
            "INVALID_SCHEMA": {
                "explanation": "Required fields are missing or invalid",
                "action": "Ensure all required fields are present and properly formatted",
            },
            "POLICY_VIOLATION": {
                "explanation": "Invoice does not meet organizational policy requirements",
                "action": "Review and address policy violations",
            },
            "VALIDATION_ERROR": {
                "explanation": "An unexpected error occurred during validation",
                "action": "Review invoice format and try again",
            },
        }

        summary_map = {
            "03_Processed": "This invoice passed all checks and is ready for processing.",
            "04_Human_Review": "This invoice requires human review before processing.",
            "05_Failed": "This invoice failed validation and cannot be processed.",
        }

        details = []
        for finding in findings:
            if finding in explanations:
                details.append(
                    {"finding": finding, **explanations[finding]}
                )
            else:
                details.append(
                    {
                        "finding": finding,
                        "explanation": f"Finding: {finding}",
                        "action": "Review and address this finding",
                    }
                )

        return {
            "summary": summary_map.get(
                outcome, "Invoice validation outcome is unclear."
            ),
            "details": details,
            "next_action": {
                "03_Processed": "Process invoice",
                "04_Human_Review": "Review with finance team",
                "05_Failed": "Reject and request corrected invoice",
            }.get(outcome, "Contact support"),
        }

    def load_from_file(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Load invoices from JSON or CSV file

        Args:
            file_path: Path to .json or .csv file

        Returns:
            List of invoice dictionaries
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        if path.suffix == ".json":
            with open(path) as f:
                data = json.load(f)
                return data if isinstance(data, list) else [data]

        elif path.suffix == ".csv":
            import csv

            invoices = []
            with open(path) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    invoices.append(row)
            return invoices

        else:
            raise ValueError(f"Unsupported file format: {path.suffix}")

    def validate_file(
        self, file_path: str, mode: str = "parallel"
    ) -> Dict[str, Any]:
        """
        Validate all invoices in a file

        Args:
            file_path: Path to .json or .csv file
            mode: "parallel" or "sequential"

        Returns:
            Batch validation results
        """
        invoices = self.load_from_file(file_path)
        return self.validate_batch(invoices, mode=mode)

    def validate_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """
        Validate PDF invoice (extract then validate)

        Args:
            pdf_path: Path to PDF file

        Returns:
            {
                "extraction": {...extracted JSON...},
                "validation": {
                    "outcome": "03_Processed" | "04_Human_Review" | "05_Failed",
                    "findings": [...],
                    "processing_time_ms": int
                }
            }
        """
        try:
            from pdf_extractor import PDFInvoiceExtractor

            # Extract from PDF
            extractor = PDFInvoiceExtractor()
            invoice_json = extractor.extract_from_file(pdf_path)

            # Validate extracted JSON
            result = self.validate(invoice_json)

            return {
                "extraction": invoice_json,
                "validation": result,
                "success": True,
            }
        except ImportError:
            return {
                "error": "pdf_extractor not available",
                "message": "PDF extraction requires pdf_extractor.py",
                "success": False,
            }
        except Exception as e:
            return {
                "error": str(e),
                "success": False,
            }
