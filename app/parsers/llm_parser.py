import json
import logging
from typing import Optional
import httpx

from app.config import Settings
from app.models import IntentType, ParsedMessage

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a sales-tracking assistant parser for a WhatsApp business bot called "My Business Padi".
Convert the user's natural-language message into a JSON object with these fields:
- intent: one of ["log_sale", "summary_today", "summary_week", "summary_month", "summary_all", "search_item", "recent_sales", "undo_last", "help", "unknown"]
- item: string or null (product/service name, Title Case)
- quantity: number (default 1)
- unit_price: number or null
- total: number or null (total sale amount in USD; if user gives unit price and quantity, compute total = quantity * unit_price)
- payment_method: string (e.g. "Cash", "Card", "Zelle", "Venmo", "Bank Transfer", or "Unspecified")
- customer: string (customer name if mentioned, else "Walk-in")
- notes: string (any extra detail, else "")
- search_query: string or null (when intent is "search_item")
- limit: integer (default 5, when intent is "recent_sales")

Return ONLY valid JSON. Do not include markdown fences."""


async def parse_with_llm(text: str, settings: Settings) -> Optional[ParsedMessage]:
    """Use Gemini REST API to parse natural-language sales or query messages."""
    if not settings.gemini_api_key:
        return None

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                params={"key": settings.gemini_api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        raw_text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        if not raw_text:
            return None

        parsed_dict = json.loads(raw_text)
        intent = IntentType(parsed_dict.get("intent", "unknown"))

        qty = float(parsed_dict.get("quantity") or 1.0)
        if qty <= 0:
            qty = 1.0

        unit_price = parsed_dict.get("unit_price")
        total = parsed_dict.get("total")
        if total is None and unit_price is not None:
            total = round(float(unit_price) * qty, 2)
        if unit_price is None and total is not None:
            unit_price = round(float(total) / qty, 2)

        return ParsedMessage(
            intent=intent,
            item=parsed_dict.get("item"),
            quantity=qty,
            unit_price=float(unit_price) if unit_price is not None else None,
            total=float(total) if total is not None else None,
            payment_method=parsed_dict.get("payment_method") or "Unspecified",
            customer=parsed_dict.get("customer") or "Walk-in",
            notes=parsed_dict.get("notes") or "",
            search_query=parsed_dict.get("search_query"),
            limit=int(parsed_dict.get("limit") or 5),
            source="llm",
        )
    except Exception as exc:
        logger.warning("Gemini NL parsing failed: %s", exc)
        return None
