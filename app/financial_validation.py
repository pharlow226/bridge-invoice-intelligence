"""Independent, discount-aware deterministic Decimal financial validation."""

from __future__ import annotations

from decimal import Decimal

from app.financial_normalization import (
    NormalizationError,
    format_decimal,
    normalize_currency,
    parse_money,
    parse_percentage,
    parse_quantity,
    round_money,
)


def _merge_discount_inputs(extraction: dict, supplement: dict | None, contract_version: int) -> tuple[list[dict], object, object, str]:
    """Resolve discount inputs without fabricating undocumented discounts.

    Returns (discounts_list, discount_total_raw, taxable_amount_raw, source_kind).
    """
    if isinstance(supplement, dict) and (supplement.get("discounts") or supplement.get("discount_total") is not None):
        return (
            list(supplement.get("discounts") or []),
            supplement.get("discount_total"),
            supplement.get("taxable_amount", extraction.get("taxable_amount")),
            supplement.get("source") or "verified_pdf_text",
        )
    if contract_version >= 2 or any(k in extraction for k in ("discounts", "discount_total", "taxable_amount")):
        return (
            list(extraction.get("discounts") or []),
            extraction.get("discount_total"),
            extraction.get("taxable_amount"),
            "extraction_v2",
        )
    return ([], None, None, "extraction_v1")


def _verified_discount_conflicts(extraction: dict, supplement: dict | None) -> bool:
    """Detect conflicting model discount observations before verified PDF evidence is applied."""
    if not isinstance(supplement, dict) or not (
        supplement.get("discounts") or supplement.get("discount_total") is not None
    ):
        return False
    source_discounts = list(supplement.get("discounts") or [])
    model_discounts = list(extraction.get("discounts") or [])
    if model_discounts and len(model_discounts) != len(source_discounts):
        return True

    def money(value):
        if value is None:
            return None
        try:
            return parse_money(value, expected_currency=normalize_currency(extraction.get("currency")),
                              allow_negative=True).amount.copy_abs()
        except (NormalizationError, AttributeError, TypeError):
            return None

    def rate_number(value):
        if not isinstance(value, str):
            return None
        try:
            return parse_percentage(value)
        except NormalizationError:
            # A model may preserve the digits while dropping the printed percent mark.
            token = value.strip().casefold().removesuffix("percent").removesuffix("%").strip()
            try:
                return Decimal(token) if token and token.isascii() else None
            except Exception:
                return None

    for model, source in zip(model_discounts, source_discounts):
        if not isinstance(model, dict) or not isinstance(source, dict):
            return True
        model_kind, source_kind = model.get("kind"), source.get("kind")
        if model_kind not in (None, "unknown", source_kind):
            return True
        model_amount, source_amount = money(model.get("amount")), money(source.get("amount"))
        if model.get("amount") is not None and source.get("amount") is not None:
            if model_amount is None or source_amount is None or model_amount != source_amount:
                return True
        model_rate, source_rate = model.get("rate"), source.get("rate")
        if model_rate is not None and source_rate is not None:
            parsed_model_rate, parsed_source_rate = rate_number(model_rate), rate_number(source_rate)
            if parsed_model_rate is None or parsed_source_rate is None or parsed_model_rate != parsed_source_rate:
                return True
        model_application, source_application = model.get("application"), source.get("application")
        if (model_application not in (None, "unknown")
                and source_application not in (None, "unknown")
                and model_application != source_application):
            return True

    model_total = money(extraction.get("discount_total"))
    source_total = money(supplement.get("discount_total"))
    if extraction.get("discount_total") is not None and supplement.get("discount_total") is not None:
        if model_total is None or source_total is None or model_total != source_total:
            return True
    if (extraction.get("discount_total") is not None and supplement.get("discount_total") is None
            and source_discounts):
        source = source_discounts[0]
        if source.get("kind") == "percentage" and source.get("rate") is not None:
            subtotal = money(extraction.get("subtotal"))
            rate = rate_number(source.get("rate"))
            if subtotal is None or rate is None:
                return True
            calculated = round_money(subtotal * rate / Decimal("100"))
            if model_total is None or model_total != calculated:
                return True
    return False


def evaluate_financial_validation(
    extraction: dict,
    *,
    supplement: dict | None = None,
    contract_version: int = 1,
) -> dict:
    """Evaluate line, subtotal, discount, taxable base, tax, and total checks independently."""
    if not isinstance(extraction, dict):
        return {
            "arithmetic": {"printed_arithmetic_checkable": False},
            "check_states": {
                "lines_match": "uncheckable",
                "subtotal_matches": "uncheckable",
                "discount_matches": "not_applicable",
                "taxable_amount_matches": "not_applicable",
                "tax_matches": "uncheckable",
                "total_matches": "uncheckable",
            },
            "discount_status": "unavailable_v1" if contract_version == 1 else "absent",
            "currency_conflicts": [],
            "uncheckable_reasons": ["Extraction payload is not an object"],
            "normalized": {},
            "comparisons": [],
        }

    raw_currency = extraction.get("currency")
    expected_currency = normalize_currency(raw_currency)
    currency_conflicts: list[str] = []
    uncheckable_reasons: list[str] = []

    def try_money(field: str, raw_value: object, *, allow_negative: bool = False) -> Decimal | None:
        if raw_value is None:
            return None
        try:
            return parse_money(raw_value, expected_currency=expected_currency, allow_negative=allow_negative).amount
        except NormalizationError as error:
            if error.code == "CURRENCY_CONFLICT":
                currency_conflicts.append(f"{field}: {error}")
            else:
                uncheckable_reasons.append(f"{field}: {error}")
            return None

    # 1. Line-item arithmetic (with optional line-level discounts, never double-counted)
    lines = extraction.get("line_items")
    line_amounts: list[Decimal] = []
    line_discounts_total = Decimal("0")
    has_line_discounts = False
    lines_state = "uncheckable"
    if isinstance(lines, list) and lines:
        all_lines_parseable = True
        all_lines_match = True
        for index, line in enumerate(lines):
            if not isinstance(line, dict):
                all_lines_parseable = False
                uncheckable_reasons.append(f"line_items[{index}]: invalid row")
                continue
            amt = try_money(f"line_items[{index}].amount", line.get("amount"))
            if amt is not None:
                line_amounts.append(amt)
            else:
                all_lines_parseable = False
            try:
                qty = parse_quantity(line.get("quantity"))
            except NormalizationError as error:
                uncheckable_reasons.append(f"line_items[{index}].quantity: {error}")
                all_lines_parseable = False
                continue
            unit = try_money(f"line_items[{index}].unit_price", line.get("unit_price"))
            if unit is None or amt is None:
                all_lines_parseable = False
                continue
            gross_line = qty * unit
            line_disc = Decimal("0")
            raw_line_disc_amt = line.get("discount_amount")
            raw_line_disc_rate = line.get("discount_rate")
            if raw_line_disc_amt is not None or raw_line_disc_rate is not None:
                has_line_discounts = True
                amt_disc = (
                    abs(try_money(f"line_items[{index}].discount_amount", raw_line_disc_amt, allow_negative=True))
                    if raw_line_disc_amt is not None else None
                )
                if raw_line_disc_amt is not None and amt_disc is None:
                    all_lines_parseable = False
                    continue
                rate_disc = None
                if raw_line_disc_rate is not None:
                    try:
                        pct = parse_percentage(raw_line_disc_rate)
                        rate_disc = round_money(gross_line * pct / Decimal("100"))
                    except NormalizationError as error:
                        uncheckable_reasons.append(f"line_items[{index}].discount_rate: {error}")
                        all_lines_parseable = False
                        continue
                if amt_disc is not None and rate_disc is not None:
                    if round_money(amt_disc) != rate_disc:
                        all_lines_match = False
                    line_disc = amt_disc
                else:
                    line_disc = amt_disc if amt_disc is not None else (rate_disc or Decimal("0"))
                if line_disc > gross_line:
                    all_lines_match = False
                line_discounts_total += line_disc
            expected_line = round_money(gross_line - line_disc)
            if round_money(amt) != expected_line:
                all_lines_match = False
        if all_lines_parseable:
            lines_state = "passed" if all_lines_match else "failed"
    else:
        uncheckable_reasons.append("line_items: absent or empty")

    # 2. Subtotal reconciliation
    subtotal = try_money("subtotal", extraction.get("subtotal"))
    subtotal_state = "uncheckable"
    calculated_subtotal: Decimal | None = None
    if isinstance(lines, list) and lines and len(line_amounts) == len(lines) and subtotal is not None:
        calculated_subtotal = round_money(sum(line_amounts, Decimal("0")))
        subtotal_state = "passed" if round_money(subtotal) == calculated_subtotal else "failed"

    # 3. Discount & Taxable-Amount reconciliation (evidence-based, zero undocumented inference)
    discounts_list, discount_total_raw, taxable_raw, discount_source = _merge_discount_inputs(
        extraction, supplement, contract_version,
    )
    verified_discount_conflict = _verified_discount_conflicts(extraction, supplement)
    printed_taxable = try_money("taxable_amount", taxable_raw) if taxable_raw is not None else None
    raw_tax_rate = extraction.get("tax_rate")
    tax_rate: Decimal | None = None
    if raw_tax_rate is not None:
        try:
            tax_rate = parse_percentage(raw_tax_rate)
        except NormalizationError as error:
            uncheckable_reasons.append(f"tax_rate: {error}")

    discount_state = "not_applicable"
    taxable_state = "not_applicable"
    pre_tax_discount = Decimal("0")
    post_tax_discount = Decimal("0")
    total_discount: Decimal | None = None
    discount_ambiguous = False

    if not discounts_list and discount_total_raw is None:
        if has_line_discounts:
            discount_status = "zero" if line_discounts_total == 0 else "present"
        elif contract_version == 1 and discount_source == "extraction_v1":
            discount_status = "unavailable_v1"
        else:
            discount_status = "absent"
    else:
        discount_status = "present"
        parsed_entries: list[tuple[Decimal, str]] = []
        entry_error = False
        entry_mismatch = False

        if discounts_list:
            for idx, entry in enumerate(discounts_list):
                if not isinstance(entry, dict):
                    entry_error = True
                    uncheckable_reasons.append(f"discounts[{idx}]: invalid entry")
                    continue
                kind = entry.get("kind") or "fixed"
                application = entry.get("application") or "unknown"
                raw_amt = entry.get("amount")
                raw_rate = entry.get("rate")
                parsed_amt: Decimal | None = None
                if raw_amt is not None:
                    val = try_money(f"discounts[{idx}].amount", raw_amt, allow_negative=True)
                    if val is None:
                        entry_error = True
                        continue
                    parsed_amt = abs(val)
                calc_pct_amt: Decimal | None = None
                if raw_rate is not None:
                    try:
                        pct = parse_percentage(raw_rate)
                    except NormalizationError as error:
                        uncheckable_reasons.append(f"discounts[{idx}].rate: {error}")
                        entry_error = True
                        continue
                    if subtotal is None:
                        entry_error = True
                        continue
                    calc_pct_amt = round_money(subtotal * pct / Decimal("100"))
                elif kind == "percentage":
                    entry_error = True
                    uncheckable_reasons.append(f"discounts[{idx}]: percentage discount missing rate")
                    continue

                if parsed_amt is not None and calc_pct_amt is not None:
                    if round_money(parsed_amt) != calc_pct_amt:
                        entry_mismatch = True
                    effective = parsed_amt
                elif parsed_amt is not None:
                    effective = parsed_amt
                elif calc_pct_amt is not None:
                    effective = calc_pct_amt
                else:
                    entry_error = True
                    uncheckable_reasons.append(f"discounts[{idx}]: missing amount and rate")
                    continue
                parsed_entries.append((effective, application))

        parsed_discount_total: Decimal | None = None
        if discount_total_raw is not None:
            val = try_money("discount_total", discount_total_raw, allow_negative=True)
            if val is None:
                entry_error = True
            else:
                parsed_discount_total = abs(val)

        # Prevent silent double counting if line-level discounts already match an unitemized discount_total.
        if has_line_discounts and not discounts_list and parsed_discount_total is not None and parsed_discount_total > 0:
            discount_status = "ambiguous"
            discount_ambiguous = True
            discount_state = "uncheckable"
            uncheckable_reasons.append("discount_total: ambiguous overlap with line-item discounts")
        elif entry_error:
            discount_status = "ambiguous"
            discount_ambiguous = True
            discount_state = "uncheckable"
        else:
            if parsed_entries:
                entries_sum = round_money(sum((amt for amt, _ in parsed_entries), Decimal("0")))
                if parsed_discount_total is not None and round_money(parsed_discount_total) != entries_sum:
                    entry_mismatch = True
                total_discount = parsed_discount_total if parsed_discount_total is not None else entries_sum
            else:
                total_discount = parsed_discount_total or Decimal("0")
                parsed_entries = [(total_discount, "unknown")]

            if total_discount == 0 and not entry_mismatch:
                discount_status = "zero"
                discount_state = "passed"
            else:
                # Resolve pre_tax vs post_tax strictly from explicit structure (never silently guess).
                unknown_entries = [amt for amt, app in parsed_entries if app == "unknown" and amt > 0]
                pre_tax_discount = sum((amt for amt, app in parsed_entries if app == "pre_tax"), Decimal("0"))
                post_tax_discount = sum((amt for amt, app in parsed_entries if app == "post_tax"), Decimal("0"))

                if unknown_entries:
                    unknown_sum = sum(unknown_entries, Decimal("0"))
                    if subtotal is not None and printed_taxable is not None:
                        if round_money(printed_taxable) == round_money(subtotal - pre_tax_discount - unknown_sum):
                            pre_tax_discount += unknown_sum
                        elif round_money(printed_taxable) == round_money(subtotal - pre_tax_discount):
                            post_tax_discount += unknown_sum
                        else:
                            discount_status = "ambiguous"
                            discount_ambiguous = True
                    elif tax_rate is not None and tax_rate == 0:
                        # Zero tax makes pre-tax and post-tax mathematically identical.
                        pre_tax_discount += unknown_sum
                    else:
                        discount_status = "ambiguous"
                        discount_ambiguous = True
                        uncheckable_reasons.append("discount: pre-tax vs post-tax treatment is not established by document")

                if discount_ambiguous:
                    discount_state = "uncheckable"
                elif subtotal is not None and total_discount > subtotal:
                    discount_state = "failed"
                elif entry_mismatch:
                    discount_state = "failed"
                else:
                    discount_state = "passed"

    if verified_discount_conflict:
        discount_status = "ambiguous"
        discount_ambiguous = True
        discount_state = "uncheckable"
        uncheckable_reasons.append("Verified PDF discount evidence conflicts with the AI extraction")

    # Compute taxable base when unambiguous
    taxable_amount: Decimal | None = None
    if subtotal is not None and not discount_ambiguous:
        expected_taxable = round_money(subtotal - pre_tax_discount)
        if printed_taxable is not None:
            taxable_amount = printed_taxable
            taxable_state = "passed" if round_money(printed_taxable) == expected_taxable else "failed"
        elif pre_tax_discount > 0:
            taxable_amount = expected_taxable
            taxable_state = "passed" if expected_taxable >= 0 else "failed"
        else:
            taxable_amount = subtotal
            taxable_state = "not_applicable"
    elif printed_taxable is not None or discount_ambiguous:
        taxable_state = "uncheckable"

    # 4. Tax reconciliation (independent per-component validation when tax_components are present)
    tax = try_money("tax", extraction.get("tax"))
    tax_state = "uncheckable"
    calculated_tax: Decimal | None = None
    supp_components = (supplement or {}).get("tax_components") if isinstance(supplement, dict) else None
    components = extraction.get("tax_components") or supp_components or []
    supp_tax_status = (supplement or {}).get("tax_status") if isinstance(supplement, dict) else None
    effective_tax_status = extraction.get("tax_status") or supp_tax_status
    tax_exempt = (effective_tax_status == "exempt" and not components
                  and (tax is None or tax == 0) and extraction.get("tax_rate") in (None, "0", "0%"))
    component_state: str | None = None
    component_comparisons: list[dict] = []
    if tax_exempt:
        tax_state = "not_applicable"
        calculated_tax = Decimal("0.00")
    elif components:
        component_sum = Decimal("0")
        comp_parseable = True
        comp_match = True
        for ci, comp in enumerate(components):
            if not isinstance(comp, dict) or (comp.get("treatment") or "exclusive") != "exclusive":
                comp_parseable = False
                uncheckable_reasons.append(f"tax_components[{ci}]: unsupported tax treatment")
                continue
            c_amt = try_money(f"tax_components[{ci}].amount", comp.get("amount"))
            c_base = (try_money(f"tax_components[{ci}].taxable_base", comp.get("taxable_base"))
                      if comp.get("taxable_base") is not None else taxable_amount)
            try:
                c_rate = parse_percentage(comp.get("rate")) if comp.get("rate") is not None else None
            except NormalizationError as error:
                uncheckable_reasons.append(f"tax_components[{ci}].rate: {error}")
                c_rate = None
            if c_amt is None or c_base is None or c_rate is None:
                comp_parseable = False
                continue
            expected = round_money(c_base * c_rate / Decimal("100"))
            component_comparisons.append({
                "field": "tax_component",
                "name": comp.get("name"),
                "extracted": comp.get("amount"),
                "calculated": format_decimal(expected),
                "difference": format_decimal(round_money(c_amt) - expected),
            })
            if round_money(c_amt) != expected:
                comp_match = False
            component_sum += c_amt
        if discount_ambiguous or not comp_parseable:
            component_state = "uncheckable"
        else:
            component_state = "passed" if comp_match else "failed"
            calculated_tax = round_money(component_sum)
        if component_state == "passed" and tax is not None:
            tax_state = "passed" if round_money(tax) == calculated_tax else "failed"
        elif component_state == "failed":
            tax_state = "failed"
    elif taxable_amount is not None and tax_rate is not None and tax is not None and not discount_ambiguous:
        calculated_tax = round_money(taxable_amount * tax_rate / Decimal("100"))
        tax_state = "passed" if round_money(tax) == calculated_tax else "failed"

    # 5. Grand-total reconciliation (uses extracted tax so tax-rate-only mismatch isolates cleanly)
    total = try_money("total", extraction.get("total"))
    total_state = "uncheckable"
    calculated_total: Decimal | None = None
    effective_tax = Decimal("0.00") if tax_exempt else tax
    if subtotal is not None and effective_tax is not None and total is not None and not discount_ambiguous:
        calculated_total = round_money(subtotal - pre_tax_discount + effective_tax - post_tax_discount)
        total_state = "passed" if round_money(total) == calculated_total else "failed"

    check_states = {
        "lines_match": lines_state,
        "subtotal_matches": subtotal_state,
        "discount_matches": discount_state,
        "taxable_amount_matches": taxable_state,
        "tax_matches": tax_state,
        "total_matches": total_state,
    }
    if component_state is not None:
        check_states["tax_components_match"] = component_state

    # Build backward-compatible boolean arithmetic map.
    arithmetic: dict[str, bool] = {}
    for key in ("lines_match", "subtotal_matches", "discount_matches", "taxable_amount_matches",
                "tax_components_match", "tax_matches", "total_matches"):
        if key not in check_states:
            continue
        state = check_states[key]
        if state == "passed":
            arithmetic[key] = True
        elif state == "failed":
            arithmetic[key] = False

    has_uncheckable = any(state == "uncheckable" for state in check_states.values()) or bool(currency_conflicts)
    if not arithmetic:
        arithmetic = {"printed_arithmetic_checkable": False}
    elif has_uncheckable:
        arithmetic["printed_arithmetic_checkable"] = False

    # Build exact Decimal comparisons for failed/checked fields.
    comparisons: list[dict] = []
    if calculated_subtotal is not None and subtotal is not None:
        comparisons.append({
            "field": "subtotal",
            "extracted": extraction["subtotal"],
            "calculated": format_decimal(calculated_subtotal),
            "difference": format_decimal(round_money(subtotal) - calculated_subtotal),
        })
    if printed_taxable is not None and subtotal is not None and not discount_ambiguous:
        expected_taxable = round_money(subtotal - pre_tax_discount)
        comparisons.append({
            "field": "taxable_amount",
            "extracted": str(taxable_raw),
            "calculated": format_decimal(expected_taxable),
            "difference": format_decimal(round_money(printed_taxable) - expected_taxable),
        })
    if calculated_tax is not None and tax is not None:
        comparisons.append({
            "field": "tax",
            "extracted": extraction["tax"],
            "calculated": format_decimal(calculated_tax),
            "difference": format_decimal(round_money(tax) - calculated_tax),
        })
    if calculated_total is not None and total is not None:
        comparisons.append({
            "field": "total",
            "extracted": extraction["total"],
            "calculated": format_decimal(calculated_total),
            "difference": format_decimal(round_money(total) - calculated_total),
        })

    normalized = {
        "currency": expected_currency,
        "subtotal": format_decimal(subtotal) if subtotal is not None else None,
        "discount_total": format_decimal(total_discount) if total_discount is not None and total_discount > 0 else (
            "0.00" if discount_status == "zero" else None
        ),
        "pre_tax_discount": format_decimal(pre_tax_discount) if pre_tax_discount > 0 else None,
        "post_tax_discount": format_decimal(post_tax_discount) if post_tax_discount > 0 else None,
        "taxable_amount": format_decimal(taxable_amount) if taxable_amount is not None and (pre_tax_discount > 0 or printed_taxable is not None) else None,
        "tax_rate": format_decimal(tax_rate) if tax_rate is not None else None,
        "tax": format_decimal(tax) if tax is not None else None,
        "total": format_decimal(total) if total is not None else None,
        "discount_source": discount_source if discount_status == "present" else None,
    }

    raw_status = effective_tax_status
    if components:
        tax_status = "multi_component" if len(components) > 1 else "explicit"
    elif raw_status in {"zero_rated", "exempt", "ambiguous"}:
        tax_status = raw_status
    elif extraction.get("tax") is None and extraction.get("tax_rate") is None:
        tax_status = "absent"
    else:
        tax_status = "explicit"
    subtotal_equals_total = (
        subtotal is not None and total is not None and round_money(subtotal) == round_money(total)
    ) if (subtotal is not None and total is not None) else None

    return {
        "arithmetic": arithmetic,
        "tax_status": tax_status,
        "subtotal_equals_total": subtotal_equals_total,
        "tax_component_comparisons": component_comparisons,
        "check_states": check_states,
        "discount_status": discount_status,
        "currency_conflicts": currency_conflicts,
        "uncheckable_reasons": uncheckable_reasons,
        "normalized": normalized,
        "comparisons": comparisons,
    }


def check_printed_arithmetic(
    extraction: dict,
    *,
    supplement: dict | None = None,
    contract_version: int = 1,
) -> dict[str, bool]:
    """Backward-compatible wrapper returning independent boolean checks (or uncheckable marker)."""
    return evaluate_financial_validation(
        extraction, supplement=supplement, contract_version=contract_version,
    )["arithmetic"]
