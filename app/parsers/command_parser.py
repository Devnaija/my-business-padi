import re
from typing import Optional
from app.models import IntentType, ParsedMessage

_NUMBER_RE = re.compile(r"^\$?([\d,]+(?:\.\d+)?)(k)?$", re.IGNORECASE)

_PAYMENT_KEYWORDS = {
    "cash": "Cash",
    "card": "Card",
    "credit": "Credit Card",
    "debit": "Debit Card",
    "zelle": "Zelle",
    "venmo": "Venmo",
    "cashapp": "Cash App",
    "cash app": "Cash App",
    "paypal": "PayPal",
    "apple pay": "Apple Pay",
    "transfer": "Bank Transfer",
    "ach": "ACH",
    "check": "Check",
}


def _parse_amount(token: str) -> Optional[float]:
    """Parse a currency/number token like '$1,250.50' or '2.5k' into a float."""
    cleaned = token.strip()
    match = _NUMBER_RE.match(cleaned)
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    if match.group(2):
        value *= 1000.0
    return round(value, 2)


def _extract_payment_and_customer(text: str) -> tuple[str, str, str]:
    """
    Extract optional 'via <payment>' and 'to/for <customer>' clauses from trailing text.
    Returns (remaining_text, payment_method, customer).
    """
    payment = "Unspecified"
    customer = "Walk-in"
    remaining = text

    # Extract 'to <customer>' or 'for <customer>' (at end or before 'via')
    cust_match = re.search(
        r"\b(?:to|for)\s+([A-Za-z][A-Za-z0-9 .'-]{0,40}?)(?=\s+\bvia\b|\s*$)",
        remaining,
        re.IGNORECASE,
    )
    if cust_match:
        customer = cust_match.group(1).strip().title()
        remaining = (remaining[: cust_match.start()] + " " + remaining[cust_match.end() :]).strip()

    # Extract 'via <payment>'
    pay_match = re.search(
        r"\bvia\s+([A-Za-z ]{2,20}?)(?=\s+\b(?:to|for)\b|\s*$)",
        remaining,
        re.IGNORECASE,
    )
    if pay_match:
        raw_pay = pay_match.group(1).strip().lower()
        payment = _PAYMENT_KEYWORDS.get(raw_pay, raw_pay.title())
        remaining = (remaining[: pay_match.start()] + " " + remaining[pay_match.end() :]).strip()

    return remaining, payment, customer


def _parse_pipe_sale(body: str) -> Optional[ParsedMessage]:
    """
    Parse pipe-delimited sale:
    sale <item> | <qty> | <unit_price_or_total> | [payment] | [customer] | [notes]
    """
    if "|" not in body:
        return None
    parts = [p.strip() for p in body.split("|")]
    if len(parts) < 3:
        return None

    item = parts[0].strip().title()
    qty = _parse_amount(parts[1])
    raw_price = parts[2].strip()
    is_unit_price = raw_price.startswith("@")
    price_val = _parse_amount(raw_price.lstrip("@").strip() if is_unit_price else raw_price)
    if not item or qty is None or qty <= 0 or price_val is None or price_val < 0:
        return None

    payment = parts[3].strip().title() if len(parts) > 3 and parts[3].strip() else "Unspecified"
    customer = parts[4].strip().title() if len(parts) > 4 and parts[4].strip() else "Walk-in"
    notes = parts[5].strip() if len(parts) > 5 else ""

    if is_unit_price:
        unit_price = price_val
        total = round(unit_price * qty, 2)
    else:
        total = price_val
        unit_price = round(total / qty, 2)

    return ParsedMessage(
        intent=IntentType.LOG_SALE,
        item=item,
        quantity=qty,
        unit_price=unit_price,
        total=total,
        payment_method=payment,
        customer=customer,
        notes=notes,
        source="command",
    )


def _parse_structured_sale(body: str) -> Optional[ParsedMessage]:
    """
    Parse flexible structured sale after 'sale ' / 'sold ':
      - sale 2 sneakers 120
      - sale 2 sneakers @ 60
      - sale sneakers 2 120
      - sale coffee 5.50 via card to John
    """
    pipe_result = _parse_pipe_sale(body)
    if pipe_result:
        return pipe_result

    cleaned, payment, customer = _extract_payment_and_customer(body)
    tokens = cleaned.split()
    if len(tokens) < 2:
        return None

    # Check for '@ <unit_price>' syntax
    if "@" in tokens:
        at_idx = tokens.index("@")
        if at_idx == len(tokens) - 1:
            return None
        unit_price = _parse_amount(tokens[at_idx + 1])
        if unit_price is None:
            return None
        left_tokens = tokens[:at_idx]
        if not left_tokens:
            return None
        maybe_qty = _parse_amount(left_tokens[0])
        if maybe_qty is not None and len(left_tokens) >= 2:
            qty = maybe_qty
            item = " ".join(left_tokens[1:]).title()
        else:
            qty = 1.0
            item = " ".join(left_tokens).title()
        if qty <= 0 or not item:
            return None
        return ParsedMessage(
            intent=IntentType.LOG_SALE,
            item=item,
            quantity=qty,
            unit_price=unit_price,
            total=round(unit_price * qty, 2),
            payment_method=payment,
            customer=customer,
            source="command",
        )

    # Last token must be the total price
    total = _parse_amount(tokens[-1])
    if total is None:
        return None

    rest = tokens[:-1]
    if not rest:
        return None

    # Case A: sale <qty> <item...> <total>
    first_num = _parse_amount(rest[0])
    if first_num is not None and len(rest) >= 2:
        qty = first_num
        item = " ".join(rest[1:]).title()
    # Case B: sale <item...> <qty> <total>
    elif len(rest) >= 2 and _parse_amount(rest[-1]) is not None:
        qty = _parse_amount(rest[-1])  # type: ignore[assignment]
        item = " ".join(rest[:-1]).title()
    # Case C: sale <item...> <total> (qty defaults to 1)
    else:
        qty = 1.0
        item = " ".join(rest).title()

    if qty <= 0 or not item:
        return None

    return ParsedMessage(
        intent=IntentType.LOG_SALE,
        item=item,
        quantity=qty,
        unit_price=round(total / qty, 2),
        total=total,
        payment_method=payment,
        customer=customer,
        source="command",
    )


def parse_command(text: str) -> ParsedMessage:
    """Parse deterministic WhatsApp commands. Returns UNKNOWN if not a recognized command."""
    raw = text.strip()
    lower = raw.lower()

    if lower in {"help", "menu", "hi", "hello", "hey", "start", "?"}:
        return ParsedMessage(intent=IntentType.HELP, source="command")

    if lower in {"today", "today's sales", "todays sales", "sales today"}:
        return ParsedMessage(intent=IntentType.SUMMARY_TODAY, source="command")

    if lower in {"week", "this week", "weekly", "week sales"}:
        return ParsedMessage(intent=IntentType.SUMMARY_WEEK, source="command")

    if lower in {"month", "this month", "monthly", "month sales"}:
        return ParsedMessage(intent=IntentType.SUMMARY_MONTH, source="command")

    if lower in {"all", "all sales", "total", "summary"}:
        return ParsedMessage(intent=IntentType.SUMMARY_ALL, source="command")

    if lower in {"undo", "delete last", "cancel last"}:
        return ParsedMessage(intent=IntentType.UNDO_LAST, source="command")

    recent_match = re.match(r"^(?:recent|last)(?:\s+(\d+))?$", lower)
    if recent_match:
        limit = int(recent_match.group(1)) if recent_match.group(1) else 5
        limit = max(1, min(limit, 25))
        return ParsedMessage(intent=IntentType.RECENT_SALES, limit=limit, source="command")

    search_match = re.match(r"^(?:search|find)\s+(.+)$", raw, re.IGNORECASE)
    if search_match:
        return ParsedMessage(
            intent=IntentType.SEARCH_ITEM,
            search_query=search_match.group(1).strip(),
            source="command",
        )

    sale_match = re.match(r"^(?:sale|log|add)\s+(.+)$", raw, re.IGNORECASE | re.DOTALL)
    if sale_match:
        parsed_sale = _parse_structured_sale(sale_match.group(1).strip())
        if parsed_sale:
            return parsed_sale

    return ParsedMessage(intent=IntentType.UNKNOWN, source="command")
