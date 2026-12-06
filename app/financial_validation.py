"""Independent Decimal arithmetic for simple invoices."""

from decimal import Decimal, DecimalException


def check_printed_arithmetic(extraction: dict) -> dict[str, bool]:
    """Check simple printed line, subtotal, percentage tax and total arithmetic."""
    def printed(value: str) -> Decimal:
        if not isinstance(value, str):
            raise ValueError("Expected a printed numeric string")
        number = Decimal(value)
        if not number.is_finite():
            raise ValueError("Non-finite amount")
        return number

    try:
        lines = extraction["line_items"]
        amounts = [printed(line["amount"]) for line in lines]
        subtotal = printed(extraction["subtotal"])
        tax = printed(extraction["tax"])
        rate = extraction["tax_rate"].removesuffix("%")
        if not extraction["tax_rate"].endswith("%"):
            raise ValueError("Expected a printed percentage")
        total = printed(extraction["total"])
        return {
            "lines_match": bool(lines) and all(
                printed(line["quantity"]) * printed(line["unit_price"]) == amount
                for line, amount in zip(lines, amounts, strict=True)
            ),
            "subtotal_matches": sum(amounts) == subtotal,
            "tax_matches": subtotal * printed(rate) / 100 == tax,
            "total_matches": subtotal + tax == total,
        }
    except (DecimalException, ValueError, KeyError, TypeError, AttributeError):
        return {"printed_arithmetic_checkable": False}
