"""Score a saved Bridge practice result offline against frozen fixture answers."""

import argparse
from collections import Counter
import csv
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re

from pydantic import ValidationError

from app.financial_validation import check_printed_arithmetic
from app.invoice_contract import InvoiceExtraction
from app.invoice_policy import PROCESSED, REVIEW, decide, normalize


NUMERIC = {"quantity", "unit_price", "amount", "subtotal", "tax_rate", "tax", "total"}
FINANCIAL = {"currency", "line_items", "subtotal", "tax_rate", "tax", "total"}
NUMERIC_PATTERN = re.compile(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?")


def normalized(field, value):
    if isinstance(value, str):
        text = normalize(value)
        if field in NUMERIC:
            number = text.removesuffix("%") if field == "tax_rate" else text
            if NUMERIC_PATTERN.fullmatch(number):
                return Decimal(number.replace(",", ""))
        if field in {"invoice_date", "due_date"}:
            for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    return datetime.strptime(text, fmt).date()
                except ValueError:
                    continue
        return text
    if isinstance(value, list):
        if field == "line_items":
            return [
                {key: normalized(key, part) for key, part in line.items()}
                for line in value
            ]
        if field == "ambiguous_fields":
            return frozenset(normalize(item["field"]) for item in value)
        return frozenset(normalize(item) for item in value)
    return value


def score_case(output, expected, expected_financial_decision):
    fields = [field for field in expected if field != "category" or expected[field] is not None]
    try:
        extraction = InvoiceExtraction.model_validate(output)
    except ValidationError as exc:
        return {
            "schema_valid": False,
            "schema_errors": [
                {"path": list(error["loc"]), "type": error["type"]}
                for error in exc.errors(include_input=False, include_context=False, include_url=False)
            ],
            "exact": dict.fromkeys(fields, False),
            "normalized": dict.fromkeys(fields, False),
            "routing_agreement_with_financial_label": False,
        }

    raw = extraction.model_dump()
    policy = decide(raw)
    expected_folder = PROCESSED if expected_financial_decision == "accept" else REVIEW
    return {
        "schema_valid": True,
        "exact": {field: raw[field] == expected[field] for field in fields},
        "normalized": {
            field: normalized(field, raw[field]) == normalized(field, expected[field])
            for field in fields
        },
        "arithmetic": check_printed_arithmetic(raw),
        "route": policy["folder"],
        "exception_codes": policy["reason_codes"],
        "routing_agreement_with_financial_label": policy["folder"] == expected_folder,
    }


def score_practice(receipts, fixture_root):
    manifest = fixture_root / "manifest.csv"
    with manifest.open(newline="", encoding="utf-8") as stream:
        practice = {
            row["case_id"]: row["slice"] for row in csv.DictReader(stream)
            if row["split"] == "practice"
        }
    by_id = {receipt["case_id"]: receipt for receipt in receipts}
    if len(by_id) != len(receipts) or by_id.keys() != practice.keys() or len(practice) != 13:
        raise ValueError("Expected 13 distinct results for exactly the practice case IDs.")
    metadata = json.loads((fixture_root / "metadata/cases.json").read_bytes())
    case_results = {}
    totals = Counter()
    slice_totals = {name: Counter() for name in sorted(set(practice.values()))}
    for case_id, slice_name in practice.items():
        expected_file = fixture_root / "practice/expected_answers" / f"{case_id}.json"
        expected = json.loads(expected_file.read_bytes())
        receipt = by_id[case_id]
        local = score_case(receipt["output"], expected, metadata[case_id]["expected_financial_decision"])
        case_results[case_id] = {
            "slice": slice_name,
            "application": local,
            "bridge_native": receipt.get("bridge_native"),
            "inference": {
                k: receipt.get(k) for k in ("latency_ms", "usage", "reported_cost_ngn", "request_id")
            },
        }
        counts = Counter(
            cases=1,
            schema_valid_cases=int(local["schema_valid"]),
            routing_agreements=int(local["routing_agreement_with_financial_label"]),
        )
        for metric in ("exact", "normalized"):
            for field, matched in local[metric].items():
                counts[f"{metric}_fields"] += 1
                counts[f"{metric}_matches"] += matched
                if field in FINANCIAL:
                    counts[f"{metric}_financial_fields"] += 1
                    counts[f"{metric}_financial_matches"] += matched
        totals.update(counts)
        slice_totals[slice_name].update(counts)
    return {
        "application_totals": totals,
        "application_by_slice": slice_totals,
        "cases": case_results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    fixture_root = Path(__file__).resolve().parent
    receipts = json.loads(args.receipts.read_bytes())
    report = score_practice(receipts, fixture_root)
    with args.report.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
