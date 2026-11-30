from datetime import date
from decimal import Decimal
from pathlib import Path

from rate_shopper.domain.capture import BatchConfig, BrowserCapture
from rate_shopper.domain.models import Scenario
from rate_shopper.extraction.browser import extract

ROOT = Path(__file__).parents[1]
CONFIG = BatchConfig.model_validate_json((ROOT / "config/hotels.json").read_bytes())
SCENARIO = Scenario.model_validate_json((ROOT / "config/scenario.json").read_bytes())


def capture(name: str) -> BrowserCapture:
    return BrowserCapture.model_validate_json(
        (ROOT / f"tests/fixtures/observed/{name}.json").read_bytes()
    )


def test_ozon_duplicate_amount_is_no_bank_price_not_crossed_out() -> None:
    c = capture("ozon-bandos-bank-prices")
    scenario = SCENARIO.model_copy(update={
        "checkin": date(2026, 12, 4), "checkout": date(2026, 12, 6),
    })
    target = next(h for h in CONFIG.hotels if h.id == "geo-0")
    normal, bank = extract(c, scenario, target, "ozon-bank")
    assert normal.public_total == Decimal("167937")
    assert normal.bank_product_total is None
    assert bank.bank_product_total == Decimal("164766")
    assert bank.public_total is None and bank.access_type == "bank"
    assert bank.special_payment_product == "Ozon Банк"
    assert normal.id != bank.id
    assert normal.crossed_out_total is bank.crossed_out_total is None
    assert normal.meal_plan == bank.meal_plan == "half_board"
    assert normal.source_fragments["pointer"] == bank.source_fragments["pointer"]

    # The same amounts without the visible payment labels remain ambiguous.
    unlabelled = c.model_copy(update={
        "provenance": "synthetic", "snapshot": c.snapshot.replace("с Ozon Банком", ""),
    })
    assert extract(unlabelled, scenario, target, "unlabelled") == []
    # One amount on another tariff does not inherit the bank condition from the page.
    room = c.cards[0]
    single = c.model_copy(update={
        "provenance": "synthetic", "cards": (room.model_copy(update={
            "rates": (room.rates[0].model_copy(update={"price": "167 937 ₽"}),),
        }),),
    })
    only = extract(single, scenario, target, "single")
    assert len(only) == 1 and only[0].access_type == "public"

