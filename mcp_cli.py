#!/usr/bin/env python3
"""
Automatrik Invoice Intelligence CLI

Command-line interface for Release 2 (MCP server).

Usage:
    automatrik-mcp validate invoice.json
    automatrik-mcp validate-batch invoices.json --mode parallel --max-workers 10
    automatrik-mcp --serve  (MCP stdio server mode)
"""

import argparse
import json
import sys
from pathlib import Path

from mcp_sdk import InvoiceValidator


def cmd_validate(args):
    """Validate single invoice from file"""
    try:
        with open(args.invoice_file) as f:
            invoice = json.load(f)

        validator = InvoiceValidator()
        result = validator.validate(invoice)

        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"Results written to: {args.output}")
        else:
            print(json.dumps(result, indent=2))

        # Exit code
        if result["outcome"] == "03_Processed":
            return 0
        elif result["outcome"] == "04_Human_Review":
            return 1
        else:
            return 2

    except FileNotFoundError:
        print(f"Error: File not found: {args.invoice_file}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def cmd_validate_batch(args):
    """Validate multiple invoices from file"""
    try:
        validator = InvoiceValidator(
            max_workers=args.max_workers, timeout_seconds=args.timeout
        )

        # Load invoices
        invoices = validator.load_from_file(args.batch_file)
        print(f"Loaded {len(invoices)} invoices from {args.batch_file}")

        # Validate
        print(f"Validating in {args.mode} mode...")
        result = validator.validate_batch(invoices, mode=args.mode)

        # Show stats if requested
        if args.metrics:
            stats = result.get("batch_stats", {})
            print("\n=== BATCH METRICS ===")
            print(f"Total invoices: {stats.get('total_invoices')}")
            print(f"Processed: {stats.get('passed')}")
            print(f"Review: {stats.get('review')}")
            print(f"Failed: {stats.get('failed')}")
            print(f"Total time: {stats.get('total_time_ms')}ms")
            print(
                f"Average per invoice: {stats.get('avg_time_per_invoice_ms', 0):.2f}ms"
            )
            print(f"Throughput: {stats.get('invoices_per_second', 0):.1f} invoices/sec")

        # Save output if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"\nResults written to: {args.output}")
        elif not args.metrics:
            # Show full results if not metrics-only
            print(json.dumps(result, indent=2))

        return 0

    except FileNotFoundError:
        print(f"Error: File not found: {args.batch_file}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def cmd_validate_pdf(args):
    """Validate PDF invoice"""
    try:
        validator = InvoiceValidator()

        # Validate PDF
        result = validator.validate_pdf(args.pdf_file)

        if not result.get("success"):
            print(f"Error: {result.get('error')}", file=sys.stderr)
            return 2

        # Show extraction
        print("EXTRACTION:")
        print(json.dumps(result["extraction"], indent=2))
        print()

        # Show validation
        validation = result["validation"]
        print("VALIDATION:")
        print(f"Outcome: {validation['outcome']}")
        print(f"Findings: {validation['findings']}")
        print(f"Time: {validation['processing_time_ms']}ms")
        print()

        # Save output if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"Results saved to: {args.output}")

        # Exit code
        if validation["outcome"] == "03_Processed":
            return 0
        elif validation["outcome"] == "04_Human_Review":
            return 1
        else:
            return 2

    except FileNotFoundError:
        print(f"Error: PDF not found: {args.pdf_file}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def cmd_explain(args):
    """Explain an outcome"""
    try:
        validator = InvoiceValidator()

        findings = args.findings.split(",") if args.findings else []

        explanation = validator.explain_outcome(args.outcome, findings)

        print(json.dumps(explanation, indent=2))
        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def cmd_check_po(args):
    """Validate invoice AND check PO (Bridge v2.1)"""
    try:
        with open(args.invoice_file) as f:
            invoice = json.load(f)

        # Load PO database if provided
        po_database = []
        if args.po_database:
            with open(args.po_database) as f:
                po_database = json.load(f)
                if isinstance(po_database, dict):
                    po_database = po_database.get("pos", [])

        validator = InvoiceValidator()
        result = validator.validate_and_check_po(invoice, po_database)

        print("=== VALIDATION ===")
        print(f"Outcome: {result['invoice_validation']['outcome']}")
        print(f"Findings: {result['invoice_validation']['findings']}")
        print()

        print("=== PO MATCHING ===")
        po_match = result["po_match"]
        print(f"Found: {po_match['found']}")
        if po_match["found"]:
            print(f"PO #: {po_match['po_number']}")
            print(f"PO Amount: {po_match['po_amount']}")
            print(f"Variance: {po_match['variance_percentage']}%")
        print()

        print("=== RECOMMENDATION ===")
        print(f"Action: {result['recommendation']}")
        print(f"Next Step: {result['next_step']}")

        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"\nResults saved to: {args.output}")

        return 0 if result["recommendation"] == "APPROVE" else 1

    except FileNotFoundError as e:
        print(f"Error: File not found: {e}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def cmd_categorize(args):
    """Categorize expense and check policy (Bridge v2.1)"""
    try:
        validator = InvoiceValidator()
        result = validator.categorize_expense(args.description, args.amount)

        print("=== EXPENSE CATEGORIZATION ===")
        print(f"Description: {result['description']}")
        print(f"Amount: ₦{result['amount']:.2f}")
        print()

        print("=== ANALYSIS ===")
        print(f"Category: {result['category']}")
        print(f"Policy Limit: ₦{result['policy_limit']:.2f}")
        print(f"Compliant: {result['compliant']}")
        print(f"Message: {result['message']}")
        print()

        print("=== RECOMMENDATION ===")
        print(f"Action: {result['recommendation']}")

        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
            print(f"\nResults saved to: {args.output}")

        return 0 if result["compliant"] else 1

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def cmd_serve(args):
    """Start MCP stdio server"""
    try:
        from mcp_server import serve_mcp

        serve_mcp()
        return 0
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Automatrik Invoice Intelligence CLI (Release 2 + Bridge v2.1)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Validate single invoice
  automatrik-mcp validate invoice.json

  # Validate batch
  automatrik-mcp validate-batch invoices.json --mode parallel --max-workers 10

  # Show performance metrics
  automatrik-mcp validate-batch invoices.json --metrics

  # Validate invoice AND check PO (Bridge v2.1)
  automatrik-mcp check-po invoice.json --po-database pos.json

  # Categorize expense and check policy (Bridge v2.1)
  automatrik-mcp categorize "Team lunch at XYZ" 45000

  # Explain outcome
  automatrik-mcp explain "04_Human_Review" "MISSING_TAX_INFORMATION,AMBIGUOUS_FIELD"

  # Start MCP server (Claude Desktop)
  automatrik-mcp --serve
        """,
    )

    parser.add_argument(
        "--version", action="version", version="%(prog)s 2.1.0 (Release 2 + Bridge Intelligence)"
    )

    # Subcommands
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # validate
    validate_parser = subparsers.add_parser(
        "validate", help="Validate single invoice"
    )
    validate_parser.add_argument("invoice_file", help="Path to invoice.json")
    validate_parser.add_argument(
        "-o", "--output", help="Save results to file", metavar="FILE"
    )
    validate_parser.set_defaults(func=cmd_validate)

    # validate-batch
    batch_parser = subparsers.add_parser(
        "validate-batch", help="Validate multiple invoices"
    )
    batch_parser.add_argument("batch_file", help="Path to invoices.json or invoices.csv")
    batch_parser.add_argument(
        "--mode",
        choices=["parallel", "sequential"],
        default="parallel",
        help="Processing mode (default: parallel)",
    )
    batch_parser.add_argument(
        "--max-workers",
        type=int,
        default=5,
        help="Parallel workers (default: 5)",
    )
    batch_parser.add_argument(
        "--timeout", type=int, default=60, help="Timeout seconds (default: 60)"
    )
    batch_parser.add_argument(
        "-o", "--output", help="Save results to file", metavar="FILE"
    )
    batch_parser.add_argument(
        "--metrics",
        action="store_true",
        help="Show performance metrics only",
    )
    batch_parser.set_defaults(func=cmd_validate_batch)

    # validate-pdf
    pdf_parser = subparsers.add_parser(
        "validate-pdf", help="Validate PDF invoice"
    )
    pdf_parser.add_argument("pdf_file", help="Path to PDF invoice file")
    pdf_parser.add_argument(
        "-o", "--output", help="Save results to file", metavar="FILE"
    )
    pdf_parser.set_defaults(func=cmd_validate_pdf)

    # explain
    explain_parser = subparsers.add_parser(
        "explain", help="Explain an outcome"
    )
    explain_parser.add_argument(
        "outcome",
        choices=["03_Processed", "04_Human_Review", "05_Failed"],
        help="Outcome to explain",
    )
    explain_parser.add_argument(
        "findings",
        nargs="?",
        help="Comma-separated findings (e.g., 'MISSING_TAX_INFORMATION,ARITHMETIC_MISMATCH')",
    )
    explain_parser.set_defaults(func=cmd_explain)

    # check-po (Bridge v2.1)
    po_parser = subparsers.add_parser(
        "check-po", help="Validate invoice AND check PO (Bridge v2.1)"
    )
    po_parser.add_argument("invoice_file", help="Path to invoice.json")
    po_parser.add_argument(
        "--po-database", help="Path to PO database JSON", metavar="FILE"
    )
    po_parser.add_argument(
        "-o", "--output", help="Save results to file", metavar="FILE"
    )
    po_parser.set_defaults(func=cmd_check_po)

    # categorize (Bridge v2.1)
    cat_parser = subparsers.add_parser(
        "categorize", help="Categorize expense and check policy (Bridge v2.1)"
    )
    cat_parser.add_argument("description", help="Expense description")
    cat_parser.add_argument("amount", type=float, help="Expense amount")
    cat_parser.add_argument(
        "-o", "--output", help="Save results to file", metavar="FILE"
    )
    cat_parser.set_defaults(func=cmd_categorize)

    # serve
    serve_parser = subparsers.add_parser("--serve", help="Start MCP server")
    serve_parser.set_defaults(func=cmd_serve)

    # Parse args
    args = parser.parse_args()

    # Route to command
    if args.command == "--serve":
        return cmd_serve(args)
    elif hasattr(args, "func"):
        return args.func(args)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
