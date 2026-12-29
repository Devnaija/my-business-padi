import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Settings
from app.models import IntentType, PeriodSummary, SaleRecord
from app.parsers.router import parse_message
from app.services.sheets import SheetsService


def _fmt_money(amount: float, currency: str) -> str:
    return f"{currency}{amount:,.2f}"


def _fmt_qty(qty: float) -> str:
    return str(int(qty)) if qty.is_integer() else f"{qty:g}"


def _help_text(currency: str) -> str:
    return (
        "*My Business Padi — Sales Tracker*\n\n"
        "*Log a Sale (Command or Natural Language):*\n"
        f"- `sale 2 Sneakers {currency}120`\n"
        f"- `sale 2 Sneakers @ {currency}60 via card to John`\n"
        "- `sale Coffee | 3 | 15 | Cash | Walk-in | Morning order`\n"
        "- Or just text naturally: _\"Sold 2 hoodies to Mike for $90 via Zelle\"_\n\n"
        "*Retrieve Data:*\n"
        "- `today` — Today's sales summary\n"
        "- `week` — This week's summary\n"
        "- `month` — This month's summary\n"
        "- `all` — All-time summary\n"
        "- `recent` or `recent 10` — Latest sales\n"
        "- `search <item or customer>` — Filter sales\n"
        "- `undo` — Delete the last logged sale\n"
        "- `help` — Show this menu"
    )


def _format_summary(summary: PeriodSummary, currency: str, show_rows: bool = False) -> str:
    if summary.transaction_count == 0:
        return f"*{summary.label}*\nNo sales recorded yet."

    lines = [
        f"*{summary.label}*",
        f"Transactions: *{summary.transaction_count}*",
        f"Units Sold: *{_fmt_qty(summary.total_units)}*",
        f"Total Revenue: *{_fmt_money(summary.total_revenue, currency)}*",
    ]

    if summary.top_items and not show_rows:
        lines.append("\n*Top Items:*")
        for name, qty, rev in summary.top_items:
            lines.append(f"- {name} ({_fmt_qty(qty)}): {_fmt_money(rev, currency)}")

    if summary.payment_breakdown and not show_rows:
        lines.append("\n*By Payment Method:*")
        for method, amount in sorted(
            summary.payment_breakdown.items(), key=lambda x: x[1], reverse=True
        ):
            lines.append(f"- {method}: {_fmt_money(amount, currency)}")

    if show_rows and summary.recent_rows:
        lines.append("\n*Entries:*")
        for row in summary.recent_rows:
            lines.append(
                f"- {row.date} | {row.item} x{_fmt_qty(row.quantity)} = "
                f"{_fmt_money(row.total, currency)} ({row.payment_method}, {row.customer})"
            )

    return "\n".join(lines)


async def handle_incoming_text(
    text: str,
    sender_number: str,
    sender_name: str,
    settings: Settings,
    sheets: SheetsService,
) -> str:
    """Parse an incoming WhatsApp message, execute the action, and return the reply."""
    currency = settings.currency_symbol
    parsed = await parse_message(text, settings)

    if parsed.intent == IntentType.HELP:
        return _help_text(currency)

    if parsed.intent == IntentType.LOG_SALE:
        if not parsed.item or parsed.total is None:
            return (
                "I couldn't catch the item or price for that sale.\n"
                f"Try: `sale 2 Sneakers {currency}120` or _\"Sold 2 sneakers for $120\"_"
            )

        now = datetime.now(ZoneInfo(settings.timezone))
        unit_price = (
            parsed.unit_price
            if parsed.unit_price is not None
            else round(parsed.total / parsed.quantity, 2)
        )
        record = SaleRecord(
            date=now.strftime("%Y-%m-%d"),
            time=now.strftime("%H:%M:%S"),
            item=parsed.item,
            quantity=parsed.quantity,
            unit_price=unit_price,
            total=parsed.total,
            payment_method=parsed.payment_method,
            customer=parsed.customer,
            notes=parsed.notes,
            logged_by=sender_name or sender_number,
        )
        await asyncio.to_thread(sheets.append_sale, record)

        return (
            "*Sale Saved to Google Sheets*\n"
            f"- Item: *{record.item}*\n"
            f"- Qty: *{_fmt_qty(record.quantity)}* @ {_fmt_money(record.unit_price, currency)}\n"
            f"- Total: *{_fmt_money(record.total, currency)}*\n"
            f"- Payment: {record.payment_method}\n"
            f"- Customer: {record.customer}\n"
            f"- Date: {record.date} {record.time}"
        )

    if parsed.intent == IntentType.SUMMARY_TODAY:
        summary = await asyncio.to_thread(sheets.summarize, "today")
        return _format_summary(summary, currency)

    if parsed.intent == IntentType.SUMMARY_WEEK:
        summary = await asyncio.to_thread(sheets.summarize, "week")
        return _format_summary(summary, currency)

    if parsed.intent == IntentType.SUMMARY_MONTH:
        summary = await asyncio.to_thread(sheets.summarize, "month")
        return _format_summary(summary, currency)

    if parsed.intent == IntentType.SUMMARY_ALL:
        summary = await asyncio.to_thread(sheets.summarize, "all")
        return _format_summary(summary, currency)

    if parsed.intent == IntentType.RECENT_SALES:
        summary = await asyncio.to_thread(sheets.summarize, "recent", None, parsed.limit)
        return _format_summary(summary, currency, show_rows=True)

    if parsed.intent == IntentType.SEARCH_ITEM:
        if not parsed.search_query:
            return "Please specify what to search for, e.g. `search sneakers`."
        summary = await asyncio.to_thread(
            sheets.summarize, "search", parsed.search_query, 10
        )
        return _format_summary(summary, currency, show_rows=True)

    if parsed.intent == IntentType.UNDO_LAST:
        deleted = await asyncio.to_thread(sheets.delete_last_sale)
        if not deleted:
            return "No sales found to undo."
        return (
            "*Last Sale Removed*\n"
            f"Deleted: {deleted.item} x{_fmt_qty(deleted.quantity)} "
            f"({_fmt_money(deleted.total, currency)}) from {deleted.date}."
        )

    return (
        "Sorry, I didn't understand that.\n"
        f"Try `sale 2 Sneakers {currency}120`, `today`, or send `help` for all commands."
    )
