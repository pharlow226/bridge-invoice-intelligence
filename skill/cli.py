#!/usr/bin/env python3
"""Automatrik Invoice Validator CLI - Deterministic financial validation

Usage:
    invoice-validate invoice.json              # Validate single invoice
    invoice-validate *.json --batch            # Validate batch
    invoice-validate invoice.json --output csv # Export CSV results
"""

import argparse
import json
import sys
from pathlib import Path

# Try to import from local lib directory (for skill ZIP) or fallback to core (for development)
try:
    from lib import decide, validate_extraction, NormalizationError
except ImportError:
    from core import decide, validate_extraction, NormalizationError


def load_invoice(file_path):
    """Load invoice JSON from file."""
    try:
        with open(file_path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        raise ValueError(f"Cannot read {file_path}: {e}")


def validate_invoice(invoice_data):
    """Validate single invoice using core engine."""
    try:
        # Pass raw invoice dict to decide() - it handles validation internally
        result = decide(
            raw=invoice_data,
            document_bytes=None,  # No PDF available from CLI
            require_document_evidence=False,
        )

        return {
            "outcome": result.get("folder"),  # e.g. "03_Processed", "04_Human_Review", "05_Failed"
            "findings": result.get("findings", []),
            "arithmetic": result.get("arithmetic", {}),
            "reasons": result.get("reasons", []),
            "valid": True,
        }
    except NormalizationError as e:
        return {
            "outcome": "05_Failed",
            "error": str(e),
            "valid": False,
        }
    except Exception as e:
        return {
            "outcome": "05_Failed",
            "error": f"Validation error: {e}",
            "valid": False,
        }


def main():
    parser = argparse.ArgumentParser(
        description="Validate invoices using deterministic financial rules",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exit codes:
  0  = All checks passed and routed
  1  = One or more checks failed or needs review
  2  = Invalid input or execution error
  3  = Schema validation failed

Examples:
  invoice-validate invoice.json
  invoice-validate invoice.json --format json
  invoice-validate *.json --batch --format csv
        """
    )

    parser.add_argument("files", nargs="+", help="Invoice JSON file(s)")
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Process multiple files as batch"
    )
    parser.add_argument(
        "--format",
        choices=["json", "csv"],
        default="json",
        help="Output format (default: json)"
    )
    parser.add_argument(
        "--output",
        help="Write results to file instead of stdout"
    )

    args = parser.parse_args()

    # Collect all files
    files_to_process = []
    for pattern in args.files:
        path = Path(pattern)
        if "*" in pattern:
            files_to_process.extend(path.parent.glob(path.name))
        else:
            files_to_process.append(path)

    if not files_to_process:
        print("Error: No files found", file=sys.stderr)
        return 2

    # Process files
    results = []
    exit_code = 0

    for file_path in files_to_process:
        try:
            invoice = load_invoice(file_path)
            result = validate_invoice(invoice)
            result["file"] = str(file_path)
            results.append(result)

            # Determine exit code
            if not result.get("valid"):
                exit_code = max(exit_code, 2)
            elif result["outcome"] != "03_Processed":
                exit_code = max(exit_code, 1)

        except ValueError as e:
            results.append({
                "file": str(file_path),
                "outcome": "05_Failed",
                "error": str(e),
                "valid": False
            })
            exit_code = max(exit_code, 2)

    # Format output
    if args.format == "json":
        output = json.dumps(results, indent=2)
    else:  # csv
        import csv
        import io

        output_buffer = io.StringIO()
        if results:
            writer = csv.DictWriter(
                output_buffer,
                fieldnames=["file", "outcome", "valid", "version", "error"]
            )
            writer.writeheader()
            for result in results:
                writer.writerow({
                    "file": result.get("file", ""),
                    "outcome": result.get("outcome", ""),
                    "valid": result.get("valid", ""),
                    "version": result.get("version", ""),
                    "error": result.get("error", ""),
                })
        output = output_buffer.getvalue()

    # Write output
    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Results written to {args.output}")
    else:
        print(output)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
