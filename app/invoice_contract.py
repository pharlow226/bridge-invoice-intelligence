"""Canonical Stage 5A extraction shape used by the direct smoke test."""

import json
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, StringConstraints

Category = Literal[
    "Materials and Stock", "Office Supplies", "IT and Software",
    "Professional Services", "Utilities", "Transport and Logistics",
    "Equipment and Machinery", "Maintenance and Repairs", "Rent and Facilities",
    "Marketing and Advertising", "Other", "Unclassified",
]
CATEGORIES = get_args(Category)
PrintedString = Annotated[str, StringConstraints(min_length=1)]


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    description: PrintedString | None
    quantity: PrintedString | None
    unit_price: PrintedString | None
    amount: PrintedString | None


class AmbiguousField(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    field: PrintedString
    reason: PrintedString


class InvoiceExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    supplier_name: PrintedString | None
    supplier_tax_id: PrintedString | None
    invoice_number: PrintedString | None
    invoice_date: PrintedString | None
    due_date: PrintedString | None
    currency: PrintedString | None
    line_items: list[LineItem]
    subtotal: PrintedString | None
    tax_rate: PrintedString | None
    tax: PrintedString | None
    total: PrintedString | None
    category: Category
    missing_fields: list[PrintedString]
    ambiguous_fields: list[AmbiguousField]
    review_required: bool
    review_reasons: list[PrintedString]


def bridge_schema() -> dict:
    """Export the validation schema with inline object definitions for review."""
    schema = InvoiceExtraction.model_json_schema()
    definitions = schema.pop("$defs", {})

    def inline(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return inline(definitions[node["$ref"].rsplit("/", 1)[-1]])
            return {key: inline(value) for key, value in node.items() if key != "title"}
        if isinstance(node, list):
            return [inline(value) for value in node]
        return node

    return inline(schema)


if __name__ == "__main__":
    print(json.dumps(bridge_schema(), indent=2))
