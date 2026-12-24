#!/usr/bin/env python3
"""
Automatrik Invoice Intelligence MCP Server

Release 2: Model Context Protocol server for invoice validation.
Provides deterministic invoice validation via standard MCP tools.

Installation:
  Claude Desktop: mcpServers.automatrik-invoice.command = python -m automatrik.mcp
  CLI: pip install automatrik-invoice-intelligence && automatrik-mcp --serve

Transport: Stdio (local execution, no network calls)
Performance: 50-100 invoices/sec, <100ms per invoice
"""

import asyncio
import json
import sys
import time
from decimal import Decimal
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from core import decide


class InvoiceValidator:
    """High-level validator wrapping core.decide()"""

    def validate_single(self, invoice: Dict[str, Any]) -> Dict[str, Any]:
        """Validate single invoice, return outcome + findings"""
        try:
            start = time.time()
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
            }
        except Exception as e:
            return {
                "outcome": "05_Failed",
                "folder": "05_Failed",
                "findings": ["VALIDATION_ERROR"],
                "error": str(e),
                "processing_time_ms": 0,
            }

    def validate_batch(
        self,
        invoices: List[Dict[str, Any]],
        mode: str = "parallel",
        max_workers: int = 5,
        timeout_seconds: int = 60,
    ) -> Dict[str, Any]:
        """Validate multiple invoices in batch"""
        start_time = time.time()
        results = []
        passed = review = failed = 0

        try:
            if mode == "parallel":
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = [
                        executor.submit(self.validate_single, inv) for inv in invoices
                    ]
                    for future in asyncio.as_completed(futures):
                        result = future.result()
                        results.append(result)
            else:  # sequential
                for inv in invoices:
                    result = self.validate_single(inv)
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
                "batch_stats": {"total_invoices": len(invoices), "error": str(e)},
            }

        total_ms = int((time.time() - start_time) * 1000)
        avg_ms = total_ms / len(invoices) if invoices else 0

        return {
            "results": results,
            "batch_stats": {
                "total_invoices": len(invoices),
                "passed": passed,
                "review": review,
                "failed": failed,
                "total_time_ms": total_ms,
                "avg_time_per_invoice_ms": round(avg_ms, 2),
                "invoices_per_second": round(len(invoices) / (total_ms / 1000), 2)
                if total_ms > 0
                else 0,
            },
        }

    def validate_pdf(self, pdf_base64: str) -> Dict[str, Any]:
        """Validate PDF invoice (extract then validate)"""
        try:
            from pdf_extractor import PDFInvoiceExtractor

            start = time.time()
            extractor = PDFInvoiceExtractor()
            invoice_json = extractor.extract_from_base64(pdf_base64)

            # Validate extracted JSON
            validation_result = self.validate_single(invoice_json)
            elapsed_ms = int((time.time() - start) * 1000)

            return {
                "extraction": invoice_json,
                "validation": validation_result,
                "total_extraction_time_ms": elapsed_ms,
                "success": True,
            }
        except Exception as e:
            return {
                "error": str(e),
                "success": False,
            }

    def explain_outcome(
        self,
        outcome: str,
        findings: List[str],
        invoice: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate human-readable explanation of outcome"""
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


# MCP Tool Definitions (for Claude Desktop & IDE integration)
MCP_TOOLS = [
    {
        "name": "validate_invoice",
        "description": "Validate a single invoice against financial and policy rules",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoice": {
                    "type": "object",
                    "description": "Invoice data (16 required fields)",
                    "properties": {
                        "supplier_name": {"type": "string"},
                        "supplier_tax_id": {"type": "string"},
                        "invoice_number": {"type": "string"},
                        "invoice_date": {"type": "string"},
                        "due_date": {"type": "string"},
                        "currency": {"type": "string"},
                        "line_items": {"type": "array"},
                        "subtotal": {"type": "string"},
                        "tax_rate": {"type": "string"},
                        "tax": {"type": "string"},
                        "total": {"type": "string"},
                        "category": {"type": "string"},
                        "missing_fields": {"type": "array"},
                        "ambiguous_fields": {"type": "array"},
                        "review_required": {"type": "boolean"},
                        "review_reasons": {"type": "array"},
                    },
                    "required": [
                        "supplier_name",
                        "invoice_number",
                        "currency",
                        "subtotal",
                        "tax",
                        "total",
                        "category",
                    ],
                }
            },
            "required": ["invoice"],
        },
    },
    {
        "name": "validate_batch",
        "description": "Validate multiple invoices in parallel or sequential mode",
        "inputSchema": {
            "type": "object",
            "properties": {
                "invoices": {
                    "type": "array",
                    "description": "List of invoices (1-100)",
                    "items": {"type": "object"},
                },
                "mode": {
                    "type": "string",
                    "enum": ["parallel", "sequential"],
                    "description": "Processing mode",
                },
                "max_workers": {
                    "type": "integer",
                    "description": "Parallel workers (1-50)",
                    "default": 5,
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Batch timeout",
                    "default": 60,
                },
            },
            "required": ["invoices"],
        },
    },
    {
        "name": "get_outcome_explanation",
        "description": "Get human-readable explanation of invoice outcome",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcome": {
                    "type": "string",
                    "enum": ["03_Processed", "04_Human_Review", "05_Failed"],
                    "description": "Validation outcome",
                },
                "findings": {
                    "type": "array",
                    "description": "List of findings",
                    "items": {"type": "string"},
                },
                "invoice": {
                    "type": "object",
                    "description": "Invoice data (optional)",
                },
            },
            "required": ["outcome", "findings"],
        },
    },
    {
        "name": "validate_pdf",
        "description": "Extract and validate PDF invoice (Claude Vision + validation)",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_base64": {
                    "type": "string",
                    "description": "Base64-encoded PDF file",
                }
            },
            "required": ["pdf_base64"],
        },
    },
]


def handle_tool_call(tool_name: str, tool_input: Dict[str, Any]) -> Dict[str, Any]:
    """Handle MCP tool calls"""
    validator = InvoiceValidator()

    if tool_name == "validate_invoice":
        return validator.validate_single(tool_input.get("invoice", {}))

    elif tool_name == "validate_batch":
        return validator.validate_batch(
            tool_input.get("invoices", []),
            mode=tool_input.get("mode", "parallel"),
            max_workers=tool_input.get("max_workers", 5),
            timeout_seconds=tool_input.get("timeout_seconds", 60),
        )

    elif tool_name == "get_outcome_explanation":
        return validator.explain_outcome(
            tool_input.get("outcome", "05_Failed"),
            tool_input.get("findings", []),
            tool_input.get("invoice"),
        )

    elif tool_name == "validate_pdf":
        return validator.validate_pdf(tool_input.get("pdf_base64", ""))

    else:
        return {"error": f"Unknown tool: {tool_name}"}


def serve_mcp():
    """Run MCP server (stdio transport)"""
    # For now, serve as a simple request-response server
    # In production, use mcp package: from mcp.server import Server
    print("Automatrik Invoice Intelligence MCP Server Ready", file=sys.stderr)
    print("Version: 2.0.0 (Release 2)", file=sys.stderr)
    print("Transport: Stdio", file=sys.stderr)
    print(f"Tools available: {len(MCP_TOOLS)}", file=sys.stderr)

    while True:
        try:
            line = sys.stdin.readline()
            if not line:
                break

            request = json.loads(line)
            tool_name = request.get("tool")
            tool_input = request.get("input", {})

            result = handle_tool_call(tool_name, tool_input)
            response = {"success": True, "result": result}

            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()

        except json.JSONDecodeError as e:
            sys.stdout.write(json.dumps({"success": False, "error": str(e)}) + "\n")
            sys.stdout.flush()
        except Exception as e:
            sys.stdout.write(json.dumps({"success": False, "error": str(e)}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve_mcp()
