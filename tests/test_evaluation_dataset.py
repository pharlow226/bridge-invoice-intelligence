import csv
import hashlib
import json
import re
from collections import Counter
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evaluation"
with (ROOT / "manifest.csv").open(newline="", encoding="utf-8") as manifest:
    CASES = list(csv.DictReader(manifest))
METADATA = json.loads((ROOT / "metadata" / "cases.json").read_text(encoding="utf-8"))
PRIVATE_METADATA = ROOT / "held_out" / "cases.json"
if PRIVATE_METADATA.exists():
    METADATA.update(json.loads(PRIVATE_METADATA.read_text(encoding="utf-8")))
AVAILABLE = [case for case in CASES if case["split"] == "practice" or PRIVATE_METADATA.exists()]
SCALARS = {
    "supplier_name", "supplier_tax_id", "invoice_number", "invoice_date", "due_date",
    "currency", "subtotal", "tax_rate", "tax", "total", "category",
}


def read_answer(case):
    path = ROOT / case["split"] / "expected_answers" / (case["case_id"] + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifest_namespaces_and_partitions():
    ids = [case["case_id"] for case in CASES]
    assert len(ids) == len(set(ids)) == 20
    assert {case["case_id"] for case in AVAILABLE} == set(METADATA)
    assert Counter(case["split"] for case in CASES) == {"practice": 13, "held_out": 7}
    assert Counter(case["slice"] for case in CASES) == {
        "digital_pdf": 5, "simulated_scan": 5, "simulated_photo": 4,
        "complex": 3, "missing_information": 3,
    }
    assert len({entry["sha256"] for entry in METADATA.values()}) == len(AVAILABLE)
    assert len({read_answer(case)["supplier_name"] for case in AVAILABLE}) == len(AVAILABLE)
    assert len({read_answer(case)["invoice_number"] for case in AVAILABLE}) == len(AVAILABLE)
    for split in {case["split"] for case in AVAILABLE}:
        cases = [case for case in AVAILABLE if case["split"] == split]
        expected_files = {f"{case['case_id']}.{case['format']}" for case in cases}
        assert {path.name for path in (ROOT / split / "documents").iterdir()} == expected_files
        assert {path.stem for path in (ROOT / split / "expected_answers").glob("*.json")} == {
            case["case_id"] for case in cases
        }


@pytest.mark.parametrize("case", AVAILABLE, ids=[case["case_id"] for case in AVAILABLE])
def test_document_and_ground_truth(case):
    case_id = case["case_id"]
    evidence = METADATA[case_id]
    suffix = case["format"]
    relative = Path(case["split"], "documents", f"{case_id}.{suffix}")
    assert evidence["document"] == relative.as_posix()
    path = ROOT / relative
    assert hashlib.sha256(path.read_bytes()).hexdigest() == evidence["sha256"]

    answer = read_answer(case)
    assert set(answer) == SCALARS | {
        "line_items", "missing_fields", "ambiguous_fields", "review_required", "review_reasons"
    }
    assert all(answer[field] is None or isinstance(answer[field], str) for field in SCALARS)
    assert answer["category"] is None
    assert answer["currency"] in {"NGN", None}
    assert all(answer[field] is None for field in answer["missing_fields"])
    assert isinstance(answer["review_required"], bool)
    assert answer["review_required"] == bool(answer["missing_fields"] or answer["ambiguous_fields"])
    assert all(set(entry) == {"field", "reason"} for entry in answer["ambiguous_fields"])

    expected_lines = []
    running_sum = Decimal("0")
    for line in answer["line_items"]:
        assert set(line) == {"description", "quantity", "unit_price", "amount"}
        assert all(isinstance(value, str) for value in line.values())
        quantity, price, amount = (Decimal(line[key]) for key in ("quantity", "unit_price", "amount"))
        assert quantity * price == amount
        running_sum += amount
        expected_lines.append(" ".join(line[key] for key in ("description", "quantity", "unit_price", "amount")))
    assert running_sum == Decimal(answer["subtotal"]) == Decimal(evidence["expected_line_sum"])

    if suffix == "jpg":
        assert evidence["pages"] == 1
        with Image.open(path) as image:
            assert image.format == "JPEG"
            image.load()
            assert image.width > 1000 and image.height > 1500
        return

    texts = []
    with pdfium.PdfDocument(path) as document:
        assert len(document) == evidence["pages"] == (2 if case_id == "invoice-004" else 1)
        for page in document:
            with closing(page), closing(page.get_textpage()) as text_page:
                texts.append(text_page.get_text_range())
                with closing(page.render(scale=0.5)) as bitmap:
                    assert bitmap.to_pil().convert("L").getextrema()[0] < 220
    printed = " ".join(" ".join(texts).split())
    if case["slice"] == "simulated_scan":
        assert not printed
        return
    cursor = 0
    for line in expected_lines:
        cursor = printed.index(line, cursor) + len(line)
    assert "SYNTHETIC FIXTURE - NOT PAYABLE" in printed
    for field, label in (
        ("supplier_tax_id", "Tax ID:"), ("invoice_date", "Issued:"), ("due_date", "Due:"),
        ("currency", "Currency:"), ("tax_rate", "Tax rate"), ("tax", "Tax"),
        ("subtotal", "Subtotal"), ("total", "Total"),
    ):
        if answer[field] is not None:
            if field == "tax" and case_id == "invoice-016":
                label = "Tax total"
            assert f"{label} {answer[field]}" in printed
        elif field == "tax":
            assert re.search(r"\bTax \d", printed) is None
        else:
            assert label not in printed
    assert answer["supplier_name"] in printed
    assert f"Invoice {answer['invoice_number']}" in printed
    for text in {
        "invoice-015": ("Discount 6000.00",),
        "invoice-016": ("VAT 7.5% 8025.00", "Levy 2% 2140.00"),
        "invoice-017": ("Rounding adjustment",),
    }.get(case_id, ()):
        assert text in printed


def test_intentional_financial_and_missing_value_cases():
    answers = {case["case_id"]: read_answer(case) for case in AVAILABLE}
    if PRIVATE_METADATA.exists():
        wrong = answers["invoice-005"]
        assert Decimal(wrong["total"]) != Decimal(wrong["subtotal"]) + Decimal(wrong["tax"])
        assert wrong["review_required"] is False
        assert METADATA["invoice-005"]["expected_financial_decision"] == "review"
        assert answers["invoice-020"]["ambiguous_fields"][0]["field"] == "invoice_date"
    assert answers["invoice-003"]["tax"] == "0.00"
    assert answers["invoice-018"]["tax"] is None
    assert answers["invoice-019"]["missing_fields"] == ["currency"]
    assert METADATA["invoice-001"]["expected_financial_decision"] == "accept"
