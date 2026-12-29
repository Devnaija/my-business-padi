from app.models import IntentType
from app.parsers.command_parser import parse_command


def test_parse_simple_sale():
    res = parse_command("sale 2 sneakers $120")
    assert res.intent == IntentType.LOG_SALE
    assert res.item == "Sneakers"
    assert res.quantity == 2.0
    assert res.unit_price == 60.0
    assert res.total == 120.0


def test_parse_unit_price_with_at_and_clauses():
    res = parse_command("sale 3 hoodies @ $45 via zelle to Mike")
    assert res.intent == IntentType.LOG_SALE
    assert res.item == "Hoodies"
    assert res.quantity == 3.0
    assert res.unit_price == 45.0
    assert res.total == 135.0
    assert res.payment_method == "Zelle"
    assert res.customer == "Mike"


def test_parse_pipe_sale():
    res = parse_command("sale Espresso | 4 | @5 | Card | Sarah | Morning rush")
    assert res.intent == IntentType.LOG_SALE
    assert res.item == "Espresso"
    assert res.quantity == 4.0
    assert res.unit_price == 5.0
    assert res.total == 20.0
    assert res.payment_method == "Card"
    assert res.customer == "Sarah"
    assert res.notes == "Morning rush"


def test_parse_query_commands():
    assert parse_command("today").intent == IntentType.SUMMARY_TODAY
    assert parse_command("week").intent == IntentType.SUMMARY_WEEK
    assert parse_command("month").intent == IntentType.SUMMARY_MONTH
    assert parse_command("all").intent == IntentType.SUMMARY_ALL
    assert parse_command("undo").intent == IntentType.UNDO_LAST
    assert parse_command("help").intent == IntentType.HELP

    recent = parse_command("recent 10")
    assert recent.intent == IntentType.RECENT_SALES
    assert recent.limit == 10

    search = parse_command("search sneakers")
    assert search.intent == IntentType.SEARCH_ITEM
    assert search.search_query == "sneakers"
