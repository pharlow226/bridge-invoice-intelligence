import csv
import json
from pathlib import Path

import pytest

from evaluation.score_practice import score_case, score_practice


FIXTURES = Path(__file__).resolve().parents[1] / "evaluation"


def answers(case_id):
    return json.loads((FIXTURES / "practice/expected_answers" / f"{case_id}.json").read_bytes())


def test_preserves_printed_agreement_and_separates_policy():
    expected = answers("invoice-001")
    output = dict(expected, category="Materials and Stock", invoice_date="2026-12-04",
                  subtotal="25,000.0", review_reasons=["NOT PAYABLE"])
    result = score_case(output, expected, "accept")
    assert result["schema_valid"]
    assert "category" not in result["exact"]
    for field in ("invoice_date", "subtotal"):
        assert not result["exact"][field]
        assert result["normalized"][field]
    assert result["route"] == "04_Human_Review"
    assert not result["routing_agreement_with_financial_label"]
    assert "NOT_PAYABLE_MARKING" in result["exception_codes"]
    assert not score_case({}, expected, "accept")["schema_valid"]


def test_practice_capture_requires_exact_case_set_and_keeps_native_scores_separate():
    with (FIXTURES / "manifest.csv").open(newline="", encoding="utf-8") as stream:
        receipts = [
            {"case_id": row["case_id"], "output": dict(answers(row["case_id"]), category="Other"),
             "bridge_native": {"synthetic_test": True}}
            for row in csv.DictReader(stream) if row["split"] == "practice"
        ]
    report = score_practice(receipts, FIXTURES)
    assert report["application_totals"]["cases"] == 13
    assert report["application_totals"]["exact_fields"] == 195
    assert report["application_totals"]["exact_matches"] == 195
    assert report["application_totals"]["routing_agreements"] == 13
    assert report["cases"]["invoice-001"]["bridge_native"] == {"synthetic_test": True}
    assert report["cases"]["invoice-001"]["inference"]["reported_cost_ngn"] is None
    with pytest.raises(ValueError, match="13 distinct"):
        score_practice(receipts[:-1] + receipts[:1], FIXTURES)
