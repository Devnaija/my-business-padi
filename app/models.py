from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class IntentType(str, Enum):
    LOG_SALE = "log_sale"
    SUMMARY_TODAY = "summary_today"
    SUMMARY_WEEK = "summary_week"
    SUMMARY_MONTH = "summary_month"
    SUMMARY_ALL = "summary_all"
    SEARCH_ITEM = "search_item"
    RECENT_SALES = "recent_sales"
    UNDO_LAST = "undo_last"
    HELP = "help"
    UNKNOWN = "unknown"


class SaleRecord(BaseModel):
    """Represents a single sale entry stored in Google Sheets."""

    date: str = Field(..., description="ISO date YYYY-MM-DD")
    time: str = Field(..., description="Local time HH:MM:SS")
    item: str = Field(..., min_length=1)
    quantity: float = Field(default=1.0, gt=0)
    unit_price: float = Field(..., ge=0)
    total: float = Field(..., ge=0)
    payment_method: str = Field(default="Unspecified")
    customer: str = Field(default="Walk-in")
    notes: str = Field(default="")
    logged_by: str = Field(default="")


class ParsedMessage(BaseModel):
    """Result of parsing an incoming WhatsApp text message."""

    intent: IntentType
    item: Optional[str] = None
    quantity: float = 1.0
    unit_price: Optional[float] = None
    total: Optional[float] = None
    payment_method: str = "Unspecified"
    customer: str = "Walk-in"
    notes: str = ""
    search_query: Optional[str] = None
    limit: int = 5
    source: str = "command"  # 'command' or 'llm'


class PeriodSummary(BaseModel):
    """Aggregated sales summary for a given time period or search filter."""

    label: str
    transaction_count: int
    total_units: float
    total_revenue: float
    top_items: list[tuple[str, float, float]] = Field(
        default_factory=list,
        description="List of (item_name, total_qty, total_revenue)",
    )
    payment_breakdown: dict[str, float] = Field(default_factory=dict)
    recent_rows: list[SaleRecord] = Field(default_factory=list)
    generated_at: Optional[datetime] = None
