from collections import defaultdict
from datetime import datetime, timedelta
import json
import logging
from typing import Optional
from zoneinfo import ZoneInfo

import gspread
from google.oauth2.service_account import Credentials

from app.config import Settings
from app.models import PeriodSummary, SaleRecord

logger = logging.getLogger(__name__)

SHEET_HEADERS = [
    "Date",
    "Time",
    "Item",
    "Quantity",
    "Unit Price",
    "Total",
    "Payment Method",
    "Customer",
    "Notes",
    "Logged By",
]

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def _safe_float(val: object, default: float = 0.0) -> float:
    """Convert cell values like '$1,250.00' or '' to float safely."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = str(val).strip().replace("$", "").replace(",", "")
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


class SheetsService:
    """Google Sheets persistence and reporting service."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._worksheet: Optional[gspread.Worksheet] = None

    def _get_worksheet(self) -> gspread.Worksheet:
        """Lazily authenticate and return the target worksheet, ensuring headers exist."""
        if self._worksheet is not None:
            return self._worksheet

        if not self.settings.google_sheet_id:
            raise ValueError("GOOGLE_SHEET_ID is not configured in .env")

        if self.settings.google_service_account_json.strip():
            service_account_info = json.loads(self.settings.google_service_account_json)
            creds = Credentials.from_service_account_info(
                service_account_info,
                scopes=SCOPES,
            )
        else:
            creds = Credentials.from_service_account_file(
                self.settings.google_service_account_file,
                scopes=SCOPES,
            )
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_key(self.settings.google_sheet_id)

        try:
            ws = spreadsheet.worksheet(self.settings.google_worksheet_name)
        except gspread.WorksheetNotFound:
            ws = spreadsheet.add_worksheet(
                title=self.settings.google_worksheet_name,
                rows=1000,
                cols=len(SHEET_HEADERS),
            )

        existing_first_row = ws.row_values(1)
        if not existing_first_row:
            ws.append_row(SHEET_HEADERS, value_input_option="USER_ENTERED")

        self._worksheet = ws
        return ws

    def append_sale(self, record: SaleRecord) -> None:
        """Append a single SaleRecord row to the Google Sheet."""
        ws = self._get_worksheet()
        row = [
            record.date,
            record.time,
            record.item,
            record.quantity,
            record.unit_price,
            record.total,
            record.payment_method,
            record.customer,
            record.notes,
            record.logged_by,
        ]
        ws.append_row(row, value_input_option="USER_ENTERED")

    def get_all_sales(self) -> list[SaleRecord]:
        """Fetch all sales rows from the worksheet."""
        ws = self._get_worksheet()
        rows = ws.get_all_values()
        if len(rows) <= 1:
            return []

        records: list[SaleRecord] = []
        for row in rows[1:]:
            if not any(cell.strip() for cell in row):
                continue
            padded = row + [""] * max(0, len(SHEET_HEADERS) - len(row))
            qty = _safe_float(padded[3], 1.0)
            if qty <= 0:
                qty = 1.0
            records.append(
                SaleRecord(
                    date=padded[0].strip(),
                    time=padded[1].strip(),
                    item=padded[2].strip() or "Unknown Item",
                    quantity=qty,
                    unit_price=_safe_float(padded[4], 0.0),
                    total=_safe_float(padded[5], 0.0),
                    payment_method=padded[6].strip() or "Unspecified",
                    customer=padded[7].strip() or "Walk-in",
                    notes=padded[8].strip(),
                    logged_by=padded[9].strip(),
                )
            )
        return records

    def delete_last_sale(self) -> Optional[SaleRecord]:
        """Delete the most recent sale row from the sheet and return it."""
        ws = self._get_worksheet()
        rows = ws.get_all_values()
        if len(rows) <= 1:
            return None

        last_row_idx = len(rows)
        last_row = rows[-1]
        padded = last_row + [""] * max(0, len(SHEET_HEADERS) - len(last_row))
        deleted = SaleRecord(
            date=padded[0].strip(),
            time=padded[1].strip(),
            item=padded[2].strip() or "Unknown Item",
            quantity=_safe_float(padded[3], 1.0) or 1.0,
            unit_price=_safe_float(padded[4], 0.0),
            total=_safe_float(padded[5], 0.0),
            payment_method=padded[6].strip() or "Unspecified",
            customer=padded[7].strip() or "Walk-in",
            notes=padded[8].strip(),
            logged_by=padded[9].strip(),
        )
        ws.delete_rows(last_row_idx)
        return deleted

    def summarize(
        self,
        period: str,
        search_query: Optional[str] = None,
        limit: int = 5,
    ) -> PeriodSummary:
        """Compute sales summary for 'today', 'week', 'month', 'all', 'search', or 'recent'."""
        now = datetime.now(ZoneInfo(self.settings.timezone))
        today_str = now.strftime("%Y-%m-%d")
        week_start = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
        month_prefix = now.strftime("%Y-%m")

        all_sales = self.get_all_sales()
        filtered: list[SaleRecord] = []
        label = "All Time"

        if period == "today":
            label = f"Today ({today_str})"
            filtered = [s for s in all_sales if s.date == today_str]
        elif period == "week":
            label = f"This Week (since {week_start})"
            filtered = [s for s in all_sales if s.date >= week_start]
        elif period == "month":
            label = f"This Month ({now.strftime('%B %Y')})"
            filtered = [s for s in all_sales if s.date.startswith(month_prefix)]
        elif period == "search" and search_query:
            q = search_query.lower()
            label = f"Search: '{search_query}'"
            filtered = [
                s
                for s in all_sales
                if q in s.item.lower()
                or q in s.customer.lower()
                or q in s.notes.lower()
            ]
        elif period == "recent":
            label = f"Last {limit} Sales"
            filtered = all_sales[-limit:]
        else:
            filtered = all_sales

        item_totals: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        payment_totals: dict[str, float] = defaultdict(float)
        total_units = 0.0
        total_revenue = 0.0

        for sale in filtered:
            total_units += sale.quantity
            total_revenue += sale.total
            item_totals[sale.item][0] += sale.quantity
            item_totals[sale.item][1] += sale.total
            payment_totals[sale.payment_method] += sale.total

        top_items = sorted(
            [(name, vals[0], round(vals[1], 2)) for name, vals in item_totals.items()],
            key=lambda x: x[2],
            reverse=True,
        )[:5]

        return PeriodSummary(
            label=label,
            transaction_count=len(filtered),
            total_units=round(total_units, 2),
            total_revenue=round(total_revenue, 2),
            top_items=top_items,
            payment_breakdown={k: round(v, 2) for k, v in payment_totals.items()},
            recent_rows=list(reversed(filtered[-limit:])),
            generated_at=now,
        )
