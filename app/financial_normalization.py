"""Shared deterministic financial normalization, date display, and PDF evidence helpers."""

from __future__ import annotations

import calendar
import re
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class NormalizationError(ValueError):
    """Typed deterministic rejection of malformed, ambiguous, or conflicting values."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class MoneyValue:
    raw: str
    amount: Decimal
    currency: str | None = None


ISO_CURRENCIES = frozenset({
    "NGN", "USD", "EUR", "GBP", "CAD", "AUD", "ZAR", "GHS", "KES", "JPY", "CHF", "CNY", "INR",
})
SYMBOL_TO_ISO = {
    "₦": "NGN",
    "€": "EUR",
    "£": "GBP",
}
AMBIGUOUS_SYMBOLS = {
    "$": frozenset({"USD", "CAD", "AUD"}),
}
CURRENCY_PREFIX_RE = re.compile(
    r"^(?P<token>₦|€|£|\$|[A-Za-z]{3})\s*(?P<rest>.+)$"
)
CURRENCY_SUFFIX_RE = re.compile(
    r"^(?P<rest>.+?)\s*(?P<token>₦|€|£|\$|[A-Za-z]{3})$"
)
PLAIN_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)?$")
COMMA_GROUPED_RE = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
SPACE_GROUPED_RE = re.compile(r"^\d{1,3}(?:[ \u00a0]\d{3})+(?:\.\d+)?$")
PERCENTAGE_RE = re.compile(
    r"^(?P<sign>[+-])?\s*(?P<num>\d+(?:\.\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?)\s*(?:%|percent)$",
    re.IGNORECASE,
)

MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
SHORT_MONTHS = (
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
NUMERIC_DATE_RE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$")
DMY_TEXT_DATE_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})$")
MDY_TEXT_DATE_RE = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})$")


def normalize_currency(value: object) -> str | None:
    """Normalize a recognized ISO currency code or unambiguous symbol; return None if unrecognized."""
    if not isinstance(value, str):
        return None
    cleaned = unicodedata.normalize("NFKC", value).strip()
    if not cleaned:
        return None
    if cleaned in SYMBOL_TO_ISO:
        return SYMBOL_TO_ISO[cleaned]
    upper = cleaned.upper()
    if re.fullmatch(r"[A-Z]{3}", upper):
        return upper
    return None


def _resolve_token_currency(token: str, expected_currency: str | None) -> str:
    if token in SYMBOL_TO_ISO:
        resolved = SYMBOL_TO_ISO[token]
        if expected_currency and resolved != expected_currency:
            raise NormalizationError("CURRENCY_CONFLICT", f"Amount currency {resolved} conflicts with {expected_currency}")
        return resolved
    if token in AMBIGUOUS_SYMBOLS:
        allowed = AMBIGUOUS_SYMBOLS[token]
        if expected_currency:
            if expected_currency not in allowed:
                raise NormalizationError("CURRENCY_CONFLICT", f"Symbol {token} conflicts with {expected_currency}")
            return expected_currency
        raise NormalizationError("AMBIGUOUS_CURRENCY", f"Currency symbol {token} is ambiguous without an ISO currency code")
    upper = token.upper()
    if upper in ISO_CURRENCIES or (expected_currency and upper == expected_currency):
        if expected_currency and upper != expected_currency:
            raise NormalizationError("CURRENCY_CONFLICT", f"Amount currency {upper} conflicts with {expected_currency}")
        return upper
    raise NormalizationError("MALFORMED_AMOUNT", f"Unrecognized currency token: {token}")


def _validate_grouped_number(text: str) -> Decimal:
    if PLAIN_NUMBER_RE.fullmatch(text):
        normalized = text
    elif COMMA_GROUPED_RE.fullmatch(text):
        normalized = text.replace(",", "")
    elif SPACE_GROUPED_RE.fullmatch(text):
        normalized = text.replace(" ", "").replace("\u00a0", "")
    else:
        raise NormalizationError("MALFORMED_AMOUNT", f"Malformed or ambiguous numeric representation: {text!r}")
    try:
        amount = Decimal(normalized)
    except InvalidOperation as error:
        raise NormalizationError("MALFORMED_AMOUNT", f"Invalid decimal value: {text!r}") from error
    if not amount.is_finite():
        raise NormalizationError("NON_FINITE", "Expected a finite numeric value")
    if abs(amount.adjusted()) > 100 or abs(amount.as_tuple().exponent) > 100:
        raise NormalizationError("OUT_OF_RANGE", "Numeric value magnitude or precision exceeds bounds")
    return amount


def parse_money(
    value: object,
    *,
    expected_currency: str | None = None,
    allow_negative: bool = False,
) -> MoneyValue:
    """Strictly normalize a printed monetary string into a finite Decimal without guessing."""
    if not isinstance(value, str):
        raise NormalizationError("MALFORMED_AMOUNT", "Expected a printed monetary string")
    raw = value
    text = unicodedata.normalize("NFKC", value).strip()
    if not text:
        raise NormalizationError("MALFORMED_AMOUNT", "Empty monetary string")
    lower = text.casefold()
    if lower in {"nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
        raise NormalizationError("NON_FINITE", "Non-finite monetary value")

    expected = normalize_currency(expected_currency) if expected_currency is not None else None
    negative = False

    # Support accounting parentheses like "(6,000.00)" only when negative values are permitted.
    if text.startswith("(") and text.endswith(")"):
        if not allow_negative:
            raise NormalizationError("NEGATIVE_AMOUNT", "Parenthesized negative amount is not permitted here")
        negative = True
        text = text[1:-1].strip()

    # Normalize Unicode minus and leading sign before or after a currency symbol (e.g., "-₦6,000" or "₦-6,000").
    text = text.replace("\u2212", "-")
    if text.startswith("-"):
        if negative:
            raise NormalizationError("MALFORMED_AMOUNT", "Conflicting negative markers")
        negative = True
        text = text[1:].strip()
    elif text.startswith("+"):
        text = text[1:].strip()

    detected_currency: str | None = None
    prefix_match = CURRENCY_PREFIX_RE.fullmatch(text)
    if prefix_match:
        detected_currency = _resolve_token_currency(prefix_match.group("token"), expected)
        text = prefix_match.group("rest").strip()
        if text.startswith("-"):
            if negative:
                raise NormalizationError("MALFORMED_AMOUNT", "Duplicate sign marker")
            negative = True
            text = text[1:].strip()
        elif text.startswith("+"):
            text = text[1:].strip()

    suffix_match = CURRENCY_SUFFIX_RE.fullmatch(text)
    if suffix_match:
        suffix_currency = _resolve_token_currency(suffix_match.group("token"), expected)
        if detected_currency is not None:
            raise NormalizationError("MALFORMED_AMOUNT", "Multiple currency tokens in one amount")
        detected_currency = suffix_currency
        text = suffix_match.group("rest").strip()

    # Reject any remaining stray symbols, duplicate signs, or ambiguous formats.
    amount = _validate_grouped_number(text)
    if negative:
        if not allow_negative and amount != 0:
            raise NormalizationError("NEGATIVE_AMOUNT", "Negative monetary value is not permitted here")
        amount = -amount

    return MoneyValue(raw=raw, amount=amount, currency=detected_currency or expected)


def parse_quantity(value: object) -> Decimal:
    """Normalize a printed line-item quantity (no currency symbols, non-negative)."""
    if not isinstance(value, str):
        raise NormalizationError("MALFORMED_AMOUNT", "Expected a printed quantity string")
    text = unicodedata.normalize("NFKC", value).strip().replace("\u2212", "-")
    if not text:
        raise NormalizationError("MALFORMED_AMOUNT", "Empty quantity string")
    if text.startswith("-"):
        raise NormalizationError("NEGATIVE_AMOUNT", "Negative quantity is not permitted")
    if text.startswith("+"):
        text = text[1:].strip()
    return _validate_grouped_number(text)


def parse_percentage(value: object) -> Decimal:
    """Normalize an explicit percentage string (e.g., '7.5%', '7.5 %', '0%')."""
    if not isinstance(value, str):
        raise NormalizationError("INVALID_PERCENTAGE", "Expected a printed percentage string")
    text = unicodedata.normalize("NFKC", value).strip().replace("\u2212", "-")
    match = PERCENTAGE_RE.fullmatch(text)
    if not match:
        raise NormalizationError("INVALID_PERCENTAGE", f"Expected an explicit percentage: {value!r}")
    if match.group("sign") == "-":
        raise NormalizationError("INVALID_PERCENTAGE", "Negative percentage is not permitted")
    rate = _validate_grouped_number(match.group("num"))
    if rate < 0 or rate > Decimal("100"):
        raise NormalizationError("INVALID_PERCENTAGE", "Percentage out of valid [0, 100] range")
    return rate


def round_money(value: Decimal, places: int = 2) -> Decimal:
    quantizer = Decimal("1").scaleb(-places)
    return value.quantize(quantizer, rounding=ROUND_HALF_UP)


def format_decimal(number: Decimal) -> str:
    text = format(number, "f")
    if text == "-0" or text.startswith("-0.") and set(text[3:]) <= {"0"}:
        text = text[1:]
    whole, _, fraction = text.partition(".")
    return f"{whole}.{fraction.rstrip('0').ljust(2, '0')}"


def format_money_label(currency: str | None, value: object) -> str:
    code = normalize_currency(currency)
    prefix = "₦" if code == "NGN" else f"{code} " if code else ""
    try:
        if isinstance(value, Decimal):
            amount = value
        else:
            amount = parse_money(str(value), expected_currency=code, allow_negative=True).amount
        formatted = format_decimal(amount)
        sign = "-" if formatted.startswith("-") else ""
        body = formatted[1:] if sign else formatted
        whole, _, fraction = body.partition(".")
        return f"{sign}{prefix}{int(whole):,}.{fraction}"
    except (NormalizationError, InvalidOperation, ValueError, TypeError):
        return f"{prefix}{value}" if prefix and not str(value).startswith(prefix) else str(value)


def _resolve_date_parts(value: object, *, date_order: str | None = None) -> tuple[int, int, int, str] | tuple[None, None, None, str]:
    """Resolve (year, month, day, resolution_status) without guessing ambiguous numeric dates."""
    if not isinstance(value, str):
        return None, None, None, "absent"
    text = unicodedata.normalize("NFKC", value).strip()
    if not text:
        return None, None, None, "absent"

    year = month = day = None
    resolution = "unambiguous"
    iso = ISO_DATE_RE.fullmatch(text)
    if iso:
        year, month, day = map(int, iso.groups())
    else:
        numeric = NUMERIC_DATE_RE.fullmatch(text)
        if numeric:
            first, second, yr = map(int, numeric.groups())
            if first > 12 and second <= 12:
                day, month, year = first, second, yr
            elif second > 12 and first <= 12:
                month, day, year = first, second, yr
            elif first == second and first <= 12:
                day, month, year = first, second, yr
            elif date_order == "DMY":
                day, month, year = first, second, yr
                resolution = "context_dmy"
            elif date_order == "MDY":
                month, day, year = first, second, yr
                resolution = "context_mdy"
            else:
                return None, None, None, "ambiguous"
        else:
            dmy = DMY_TEXT_DATE_RE.fullmatch(text)
            if dmy:
                day = int(dmy.group(1))
                month = MONTHS.get(dmy.group(2).casefold())
                year = int(dmy.group(3))
            else:
                mdy = MDY_TEXT_DATE_RE.fullmatch(text)
                if mdy:
                    month = MONTHS.get(mdy.group(1).casefold())
                    day = int(mdy.group(2))
                    year = int(mdy.group(3))
                else:
                    return None, None, None, "unparseable"

    if not month or not 1 <= month <= 12 or not 1 <= year <= 9999:
        return None, None, None, "invalid"
    max_day = calendar.monthrange(year, month)[1]
    if not 1 <= day <= max_day:
        return None, None, None, "invalid"
    return year, month, day, resolution


def _infer_numeric_date_order(*dates: object, locale_hint: str | None = None) -> str | None:
    """Infer DMY or MDY only from explicit locale evidence or unambiguous numeric sibling dates."""
    if isinstance(locale_hint, str):
        hint = locale_hint.strip().upper()
        if hint in {"DMY", "DD/MM/YYYY"}:
            return "DMY"
        if hint in {"MDY", "MM/DD/YYYY"}:
            return "MDY"
    orders: set[str] = set()
    for candidate in dates:
        if not isinstance(candidate, str):
            continue
        match = NUMERIC_DATE_RE.fullmatch(unicodedata.normalize("NFKC", candidate).strip())
        if not match:
            continue
        first, second, _ = map(int, match.groups())
        if first > 12 and 1 <= second <= 12:
            orders.add("DMY")
        elif second > 12 and 1 <= first <= 12:
            orders.add("MDY")
    return next(iter(orders)) if len(orders) == 1 else None


def normalize_date_iso(value: object, *, sibling_date: object = None, locale_hint: str | None = None) -> str | None:
    """Normalize a date to ISO YYYY-MM-DD when unambiguous or backed by verified sibling/locale evidence."""
    order = _infer_numeric_date_order(value, sibling_date, locale_hint=locale_hint)
    year, month, day, _ = _resolve_date_parts(value, date_order=order)
    if year is None:
        return None
    return f"{year:04d}-{month:02d}-{day:02d}"


def normalize_date_display(value: object, *, sibling_date: object = None, locale_hint: str | None = None) -> str | None:
    """Format unambiguous or context-verified dates as 'DD Mon YYYY'; preserve ambiguous numeric dates verbatim."""
    if not isinstance(value, str):
        return None
    text = unicodedata.normalize("NFKC", value).strip()
    if not text:
        return None
    order = _infer_numeric_date_order(value, sibling_date, locale_hint=locale_hint)
    year, month, day, _ = _resolve_date_parts(value, date_order=order)
    if year is None:
        return text
    return f"{day:02d} {SHORT_MONTHS[month]} {year:04d}"


def normalize_invoice_dates(
    invoice_date: object,
    due_date: object,
    *,
    locale_hint: str | None = None,
) -> dict:
    """Return original strings, normalized ISO YYYY-MM-DD values, DD Mon YYYY displays, and ambiguity flags."""
    order = _infer_numeric_date_order(invoice_date, due_date, locale_hint=locale_hint)
    inv_y, inv_m, inv_d, inv_res = _resolve_date_parts(invoice_date, date_order=order)
    due_y, due_m, due_d, due_res = _resolve_date_parts(due_date, date_order=order)
    ambiguous_fields = []
    if inv_res == "ambiguous":
        ambiguous_fields.append("invoice_date")
    if due_res == "ambiguous":
        ambiguous_fields.append("due_date")
    return {
        "original": {
            "invoice_date": invoice_date if isinstance(invoice_date, str) else None,
            "due_date": due_date if isinstance(due_date, str) else None,
        },
        "iso": {
            "invoice_date": f"{inv_y:04d}-{inv_m:02d}-{inv_d:02d}" if inv_y is not None else None,
            "due_date": f"{due_y:04d}-{due_m:02d}-{due_d:02d}" if due_y is not None else None,
        },
        "display": {
            "invoice_date": (
                f"{inv_d:02d} {SHORT_MONTHS[inv_m]} {inv_y:04d}"
                if inv_y is not None
                else (invoice_date.strip() if isinstance(invoice_date, str) and invoice_date.strip() else None)
            ),
            "due_date": (
                f"{due_d:02d} {SHORT_MONTHS[due_m]} {due_y:04d}"
                if due_y is not None
                else (due_date.strip() if isinstance(due_date, str) and due_date.strip() else None)
            ),
        },
        "resolution": {
            "invoice_date": inv_res,
            "due_date": due_res,
            "inferred_order": order,
        },
        "ambiguous_dates": ambiguous_fields,
    }


def _canonical_observation_key(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text).casefold().replace("_", " ")
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    # Normalize "X is missing" / "missing X" / "absent X" to one canonical missing-field key.
    missing_prefix = re.fullmatch(r"(?:missing|absent)\s+(.+)", cleaned)
    if missing_prefix:
        return f"missing:{missing_prefix.group(1)}"
    missing_suffix = re.fullmatch(r"(.+?)\s+(?:is|are)\s+(?:missing|absent)", cleaned)
    if missing_suffix:
        return f"missing:{missing_suffix.group(1)}"
    return cleaned


def dedupe_observations(
    review_reasons: list[str] | None = None,
    missing_fields: list[str] | None = None,
    ambiguous_fields: list[dict] | None = None,
) -> list[str]:
    """Deduplicate semantically equivalent observations while keeping readable phrasing."""
    ordered: list[str] = []
    seen: set[str] = set()

    def add(label: str) -> None:
        cleaned = " ".join(unicodedata.normalize("NFKC", label).split()).strip()
        if not cleaned:
            return
        key = _canonical_observation_key(cleaned)
        if key not in seen:
            seen.add(key)
            ordered.append(cleaned)

    for reason in review_reasons or ():
        if isinstance(reason, str):
            add(reason)
    for field in missing_fields or ():
        if isinstance(field, str) and field.strip():
            readable = field.replace("_", " ").strip()
            if readable.casefold() == "supplier tax id":
                readable = "supplier tax ID"
            add(f"Missing {readable}")
    for item in ambiguous_fields or ():
        if isinstance(item, dict) and item.get("field") and item.get("reason"):
            field_label = str(item["field"]).replace("_", " ").strip()
            add(f"{field_label} · {item['reason']}")
    return ordered


# --- Explicit payment restriction detection (document text & model observations) ---

NEGATED_NOT_PAYABLE_RE = re.compile(
    r"\b(?:is\s+not|not\s+marked(?:\s+as)?|without|remove(?:d)?|no\s+longer)\s+['\"]?not\s+payable['\"]?\b",
    re.IGNORECASE,
)
POSITIVE_NOT_PAYABLE_PATTERNS = (
    re.compile(r"\bsynthetic\s+(?:fixture|test\s+document)[^\n.]{0,40}\bnot\s+payable\b", re.IGNORECASE),
    re.compile(r"\bnot\s+payable\b", re.IGNORECASE),
    re.compile(r"\bno\s+payment\s+should\s+be\s+made\b", re.IGNORECASE),
    re.compile(r"\bdo\s+not\s+pay\b", re.IGNORECASE),
    re.compile(r"\bnon[-\s]?payable\b", re.IGNORECASE),
)


def detect_not_payable_evidence(text: str | None) -> str | None:
    """Return the matched explicit not-payable marking if present and not negated; else None."""
    if not isinstance(text, str) or not text.strip():
        return None
    normalized = unicodedata.normalize("NFKC", text)
    # Inspect line-by-line (or clause-by-clause) so an explicit marking cannot hide behind unrelated text,
    # while negated phrases like "is not marked not payable" are safely ignored.
    for line in re.split(r"[\r\n]+", normalized):
        stripped = " ".join(line.split()).strip()
        if not stripped:
            continue
        if NEGATED_NOT_PAYABLE_RE.search(stripped):
            continue
        for pattern in POSITIVE_NOT_PAYABLE_PATTERNS:
            if pattern.search(stripped):
                return stripped[:240]
    return None


def extract_pdf_pages(document: bytes) -> list[str]:
    """Deterministically extract plain text per page from a valid PDF without external services."""
    if not document or not document.startswith(b"%PDF-"):
        return []
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    pages: list[str] = []
    try:
        with closing(pdfium.PdfDocument(document)) as pdf:
            for index in range(len(pdf)):
                with closing(pdf[index]) as page, closing(page.get_textpage()) as text_page:
                    pages.append(text_page.get_text_range() or "")
    except Exception:
        return []
    return pages


PDF_DISCOUNT_LINE_RE = re.compile(
    r"^\s*(?P<label>(?:(?:pre|post)[- ]tax\s+|[A-Za-z][A-Za-z0-9 &'/-]{0,40}\s+)?discount(?:\s*\([^)\n]{1,32}\))?)\s*[:\-]?\s*(?P<value>[^\r\n]+?)\s*$",
    re.IGNORECASE,
)
PDF_DISCOUNT_RATE_RE = re.compile(r"(?<![\d.])\d+(?:\.\d+)?\s*(?:%|percent)(?![A-Za-z])", re.IGNORECASE)
PDF_SUBTOTAL_LINE_RE = re.compile(r"^\s*(?:gross\s+)?subtotal\b", re.IGNORECASE)
PDF_TAX_LINE_RE = re.compile(r"^\s*(?:vat\b|tax(?!\s*id\b)(?:\s+rate|\s+amount|\s+total)?\b)", re.IGNORECASE)
PDF_TOTAL_LINE_RE = re.compile(r"^\s*(?:grand\s+|invoice\s+)?total\b", re.IGNORECASE)


def extract_verified_pdf_discount(
    document: bytes,
    *,
    expected_currency: str | None = None,
) -> dict | None:
    """Extract an explicit printed invoice-level discount rate, amount and placement.

    Placement comes from explicit pre/post-tax wording or structural line order.
    Arithmetic differences never establish a discount.
    """
    pages = extract_pdf_pages(document)
    if not pages:
        return None

    matches: list[dict] = []
    for page_index, text in enumerate(pages, start=1):
        lines = [line.strip() for line in re.split(r"[\r\n]+", text) if line.strip()]
        subtotal_idx = next((i for i, l in enumerate(lines) if PDF_SUBTOTAL_LINE_RE.match(l)), None)
        search_from = (subtotal_idx + 1) if subtotal_idx is not None else 0
        tax_idx = next((i for i in range(search_from, len(lines)) if PDF_TAX_LINE_RE.match(lines[i])), None)
        total_idx = next((i for i in range(search_from, len(lines)) if PDF_TOTAL_LINE_RE.match(lines[i])), None)
        for idx, line in enumerate(lines):
            found = PDF_DISCOUNT_LINE_RE.match(line)
            if not found:
                continue
            raw_val = found.group("value").strip()
            rates = list(dict.fromkeys(
                match.group(0).strip().replace(" ", "")
                for match in PDF_DISCOUNT_RATE_RE.finditer(f"{found.group('label')} {raw_val}")
            ))
            if len(rates) > 1:
                continue
            rate = rates[0] if rates else None
            try:
                parsed = parse_money(raw_val, expected_currency=expected_currency, allow_negative=True)
            except NormalizationError:
                residual = PDF_DISCOUNT_RATE_RE.sub("", raw_val).strip(" :()=-")
                if not rate or residual:
                    continue
                amount = None
            else:
                amount = abs(parsed.amount)
            # Determine pre_tax vs post_tax strictly from explicit line order on the PDF.
            label = found.group("label")
            stated_application = (
                "pre_tax" if re.search(r"\bpre[- ]tax\b", label, re.IGNORECASE) else
                "post_tax" if re.search(r"\bpost[- ]tax\b", label, re.IGNORECASE) else None
            )
            if subtotal_idx is not None and tax_idx is not None and subtotal_idx < idx < tax_idx:
                structural_application = "pre_tax"
            elif tax_idx is not None and total_idx is not None and tax_idx < idx < total_idx:
                structural_application = "post_tax"
            else:
                structural_application = None
            if stated_application and structural_application and stated_application != structural_application:
                continue
            application = stated_application or structural_application or "unknown"
            matches.append({
                "page": page_index,
                "supporting_text": line[:240],
                "description": label.strip(),
                "kind": "percentage" if rate else "fixed",
                "rate": rate,
                "amount": format_decimal(amount) if amount is not None else None,
                "raw_amount": raw_val,
                "application": application,
            })

    if len(matches) != 1:
        return None
    entry = matches[0]
    return {
        "page": entry["page"],
        "supporting_text": entry["supporting_text"],
        "verification_method": "pypdfium2_exact_line_parse",
        "discounts": [{
            "description": entry["description"],
            "kind": entry["kind"],
            "rate": entry["rate"],
            "amount": entry["amount"],
            "application": entry["application"],
        }],
        "discount_total": entry["amount"],
    }


def extract_verified_not_payable_evidence(document: bytes) -> dict:
    """Extract minimal verified payment-restriction evidence from PDF bytes without retaining full content.

    Returns a compact hash-bindable summary suitable for persistence before staged reviewer PDF
    bytes are cleared during Drive handoff or native batch staging.
    """
    pages = extract_pdf_pages(document)
    if not pages:
        return {
            "checked": False,
            "has_not_payable": False,
            "page": None,
            "supporting_text": "PDF text layer unavailable for deterministic restriction check",
            "verification_method": "pypdfium2_pdf_text_v1",
        }
    for page_index, text in enumerate(pages, start=1):
        hit = detect_not_payable_evidence(text)
        if hit:
            return {
                "checked": True,
                "has_not_payable": True,
                "page": page_index,
                "supporting_text": hit[:240],
                "verification_method": "pypdfium2_pdf_text_v1",
            }
    return {
        "checked": True,
        "has_not_payable": False,
        "page": None,
        "supporting_text": "No explicit not-payable marking detected",
        "verification_method": "pypdfium2_pdf_text_v1",
    }


# --- Independent document classification (Stage 9B.2) ---
# Only explicit printed phrases establish a classification. Names, invoice numbers or tax IDs that merely
# contain DEMO/TEST are returned as supporting indicators and never classify a document on their own.

SYNTHETIC_PATTERNS = (
    re.compile(r"\bsynthetic\s+(?:demonstration|demo|fixture|test)\b", re.IGNORECASE),
    re.compile(r"\bsynthetic\s+development\s+fixture\b", re.IGNORECASE),
    re.compile(r"\bdemonstration\s+only\b", re.IGNORECASE),
    re.compile(r"\bfictional(?:\s+\w+)?\s+supplier\b", re.IGNORECASE),
    re.compile(r"\ball\s+parties\s+and\s+transaction\s+details\s+are\s+fictional\b", re.IGNORECASE),
)
SAMPLE_PATTERNS = (re.compile(r"\bsample\s+invoice\b", re.IGNORECASE),)
INDICATOR_RE = re.compile(r"\b(?:demo|test)\b|^(?:demo|test)[-_]|[-_](?:demo|test)\b", re.IGNORECASE)


def classify_document(text: str | None, model_evidence: list[str] | None = None,
                      identifiers: list[str] | None = None,
                      verified_supplement_evidence: list[str] | None = None) -> dict:
    """Separate model claims from independently verified source-text classification."""
    evidence: list[dict] = []
    proposed: list[dict] = []
    sources = []
    if isinstance(text, str) and text.strip():
        for line in re.split(r"[\r\n]+", unicodedata.normalize("NFKC", text)):
            sources.append(("verified_pdf_text", " ".join(line.split())))
    for item in model_evidence or ():
        if isinstance(item, str) and item.strip():
            sources.append(("model_observation", " ".join(unicodedata.normalize("NFKC", item).split())))
    for item in verified_supplement_evidence or ():
        if isinstance(item, str) and item.strip():
            sources.append(("verified_pdf_text", " ".join(unicodedata.normalize("NFKC", item).split())))
    kind = None
    for source, line in sources:
        if not line:
            continue
        if any(p.search(line) for p in SYNTHETIC_PATTERNS):
            item = {"source": source, "text": line[:240], "kind": "SYNTHETIC"}
            (evidence if source == "verified_pdf_text" else proposed).append(item)
        elif any(p.search(line) for p in SAMPLE_PATTERNS):
            item = {"source": source, "text": line[:240], "kind": "SAMPLE"}
            (evidence if source == "verified_pdf_text" else proposed).append(item)
    indicators = [value for value in (identifiers or ()) if isinstance(value, str) and INDICATOR_RE.search(value)]
    kind = evidence[0]["kind"] if evidence else (
        "STANDARD" if isinstance(text, str) and text.strip() else "UNKNOWN"
    )
    return {"classification": kind, "evidence": evidence[:5], "model_observations": proposed[:5],
            "evidence_status": "verified" if evidence else "unverified" if proposed else "not_claimed",
            "supporting_indicators": indicators}


# --- Stage 9B.5: Verified PDF V3 evidence extractors (zero-inference historical supplements) ---
# Strictly parse explicit printed PDF lines between Subtotal and Total / header metadata.
# Never infer missing fields or tax components from arithmetic balancing.

PDF_TAX_COMPONENT_LINE_RE = re.compile(
    r"^\s*(?P<name>VAT|Value\s+Added\s+Tax|Levy|(?:[A-Za-z][A-Za-z ]{0,24}\s+)?(?:Levy|Tax|Duty|Excise))"
    r"(?!\s*(?:ID|Total|Rate|Amount)\b)"
    r"\s*(?:\(\s*(?P<paren_rate>\d+(?:\.\d+)?\s*%)\s*\)|\s+(?P<inline_rate>\d+(?:\.\d+)?\s*%))"
    r"\s*[:\-]?\s*(?P<amount>[^\r\n]+?)\s*$",
    re.IGNORECASE,
)
PDF_PO_LINE_RE = re.compile(
    r"^\s*(?:Purchase\s+Order(?:\s+(?:Number|No\.?|Ref(?:erence)?))?|PO(?:\s+(?:Number|No\.?|Ref(?:erence)?))?)\s*[:#\-]\s*(?P<val>\S[^\r\n]*?)\s*$",
    re.IGNORECASE,
)
PDF_PAYMENT_REF_LINE_RE = re.compile(
    r"^\s*(?:Payment\s+Ref(?:erence)?|Remittance\s+Ref(?:erence)?)\s*[:#\-]\s*(?P<val>\S[^\r\n]*?)\s*$",
    re.IGNORECASE,
)


def extract_verified_pdf_v3_supplement(
    document: bytes,
    *,
    extraction: dict | None = None,
    expected_currency: str | None = None,
) -> dict | None:
    """Extract verified V3 evidence (multi-tax components, PO, payment ref, classification, date order)
    from canonical PDF bytes without altering original v1/v2 extraction payloads.

    Only emits tax_components when >=2 explicit rate-bearing tax/levy lines appear between
    Subtotal and Total on the PDF (never inferred from arithmetic differences).
    """
    pages = extract_pdf_pages(document)
    if not pages:
        return None

    extraction = extraction or {}
    currency = normalize_currency(expected_currency or extraction.get("currency"))
    tax_components: list[dict] = []
    tax_lines: list[tuple[int, str]] = []
    po_match: tuple[int, str, str] | None = None
    ref_match: tuple[int, str, str] | None = None
    class_phrases: list[tuple[int, str]] = []

    for page_index, page_text in enumerate(pages, start=1):
        lines = [" ".join(line.split()).strip() for line in re.split(r"[\r\n]+", page_text) if line.strip()]
        subtotal_idx = next((i for i, l in enumerate(lines) if PDF_SUBTOTAL_LINE_RE.match(l)), None)
        total_idx = next(
            (i for i in range((subtotal_idx + 1) if subtotal_idx is not None else 0, len(lines)) if PDF_TOTAL_LINE_RE.match(lines[i])),
            len(lines),
        )

        for idx, line in enumerate(lines):
            if po_match is None:
                m_po = PDF_PO_LINE_RE.match(line)
                if m_po and m_po.group("val").strip().casefold() not in {"none", "n/a", "-"}:
                    po_match = (page_index, line[:240], m_po.group("val").strip())
            if ref_match is None:
                m_ref = PDF_PAYMENT_REF_LINE_RE.match(line)
                if m_ref and m_ref.group("val").strip().casefold() not in {"none", "n/a", "-"}:
                    ref_match = (page_index, line[:240], m_ref.group("val").strip())
            if any(p.search(line) for p in SYNTHETIC_PATTERNS) or any(p.search(line) for p in SAMPLE_PATTERNS):
                if not any(existing == line[:240] for _, existing in class_phrases):
                    class_phrases.append((page_index, line[:240]))

            if subtotal_idx is not None and subtotal_idx < idx < total_idx:
                m_tax = PDF_TAX_COMPONENT_LINE_RE.match(line)
                if m_tax:
                    raw_rate = (m_tax.group("paren_rate") or m_tax.group("inline_rate") or "").strip()
                    raw_amt = m_tax.group("amount").strip()
                    try:
                        parse_percentage(raw_rate)
                        parse_money(raw_amt, expected_currency=currency, allow_negative=False)
                    except NormalizationError:
                        continue
                    tax_components.append({
                        "name": m_tax.group("name").strip(),
                        "rate": raw_rate.replace(" ", ""),
                        "taxable_base": None,
                        "amount": raw_amt,
                        "treatment": "exclusive",
                        "evidence": line[:240],
                    })
                    tax_lines.append((page_index, line[:240]))

    payload: dict = {}
    supporting_parts: list[str] = []
    first_page: int | None = None

    # 1. Multi-tax components (only if not already in extraction and >=2 explicit components printed on PDF)
    if not extraction.get("tax_components") and len(tax_components) >= 2:
        payload["tax_components"] = tax_components
        for pg, txt in tax_lines:
            first_page = first_page or pg
            supporting_parts.append(txt)

    # 2. Optional PO and payment reference (only if not already in extraction)
    if not extraction.get("purchase_order_number") and po_match is not None:
        first_page = first_page or po_match[0]
        payload["purchase_order_number"] = po_match[2]
        supporting_parts.append(po_match[1])
    if not extraction.get("payment_reference") and ref_match is not None:
        first_page = first_page or ref_match[0]
        payload["payment_reference"] = ref_match[2]
        supporting_parts.append(ref_match[1])

    # 3. Document classification phrases (only if not already in extraction)
    if not extraction.get("document_classification_evidence") and class_phrases:
        first_page = first_page or class_phrases[0][0]
        payload["document_classification_evidence"] = [txt for _, txt in class_phrases[:5]]
        for _, txt in class_phrases[:2]:
            if txt not in supporting_parts:
                supporting_parts.append(txt)

    # 4. Sibling-date disambiguation provenance when an ambiguous numeric date resolves via unambiguous sibling
    date_info = normalize_invoice_dates(extraction.get("invoice_date"), extraction.get("due_date"))
    if (
        date_info["resolution"]["inferred_order"] is not None
        and any(res.startswith("context_") for res in (date_info["resolution"]["invoice_date"], date_info["resolution"]["due_date"]))
    ):
        order = date_info["resolution"]["inferred_order"]
        payload["date_disambiguation"] = {
            "locale_hint": order,
            "method": "verified_sibling_date",
            "invoice_date_iso": date_info["iso"]["invoice_date"],
            "due_date_iso": date_info["iso"]["due_date"],
        }
        first_page = first_page or 1
        supporting_parts.append(
            f"Sibling date order {order}: {extraction.get('invoice_date')} / {extraction.get('due_date')}"
        )

    if not payload:
        return None
    return {
        "page": first_page or 1,
        "supporting_text": " | ".join(supporting_parts)[:480],
        "verification_method": "pypdfium2_exact_v3_evidence_v1",
        **payload,
    }
