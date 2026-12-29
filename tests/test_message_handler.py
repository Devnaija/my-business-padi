from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo
import pytest

from app.config import Settings
from app.handlers.message_handler import handle_incoming_text
from app.models import PeriodSummary, SaleRecord
from app.services.sheets import SheetsService


class FakeSheetsService(SheetsService):
    """In-memory SheetsService stub for testing."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.rows: list[SaleRecord] = []

    def append_sale(self, record: SaleRecord) -> None:
        self.rows.append(record)

    def get_all_sales(self) -> list[SaleRecord]:
        return list(self.rows)

    def delete_last_sale(self) -> Optional[SaleRecord]:
        if not self.rows:
            return None
        return self.rows.pop()


@pytest.mark.asyncio
async def test_log_query_and_undo_flow():
    settings = Settings(
        currency_symbol="$",
        timezone="America/New_York",
        gemini_api_key="",
    )
    sheets = FakeSheetsService(settings)

    # 1. Log a sale
    reply1 = await handle_incoming_text(
        text="sale 2 Sneakers @ $60 via Card to John",
        sender_number="15551234567",
        sender_name="Owner",
        settings=settings,
        sheets=sheets,
    )
    assert "Sale Saved to Google Sheets" in reply1
    assert "$120.00" in reply1
    assert len(sheets.rows) == 1

    # 2. Query today's summary
    reply2 = await handle_incoming_text(
        text="today",
        sender_number="15551234567",
        sender_name="Owner",
        settings=settings,
        sheets=sheets,
    )
    assert "Transactions: *1*" in reply2
    assert "Total Revenue: *$120.00*" in reply2

    # 3. Search item
    reply3 = await handle_incoming_text(
        text="search sneakers",
        sender_number="15551234567",
        sender_name="Owner",
        settings=settings,
        sheets=sheets,
    )
    assert "Sneakers x2" in reply3

    # 4. Undo last sale
    reply4 = await handle_incoming_text(
        text="undo",
        sender_number="15551234567",
        sender_name="Owner",
        settings=settings,
        sheets=sheets,
    )
    assert "Last Sale Removed" in reply4
    assert len(sheets.rows) == 0
