"""Tests for the landed-cost calculator: items, fees and taxes."""

from datetime import date

import pytest

from bestcart.models import Cart, Fee, FeeKind, Item, PlatformQuote
from bestcart.pricing import landed_cost

CART = Cart(as_of=date(2026, 12, 3))


def make_quote(*fees: Fee, price: int = 24_900, quantity: int = 1) -> PlatformQuote:
    item = Item(name="Nerds Gelato 100ml", unit_price_paise=price, quantity=quantity)
    return PlatformQuote(platform="Swiggy", items=(item,), fees=fees)


def test_total_is_items_plus_all_fees() -> None:
    quote = make_quote(
        Fee(kind=FeeKind.DELIVERY, amount_paise=4_900),
        Fee(kind=FeeKind.PLATFORM, amount_paise=500),
        Fee(kind=FeeKind.PACKAGING, amount_paise=1_000),
        Fee(kind=FeeKind.SURGE, amount_paise=2_000),
        Fee(kind=FeeKind.TAX, amount_paise=1_245),
    )
    result = landed_cost(quote, CART)
    assert result.platform == "Swiggy"
    assert result.items_subtotal_paise == 24_900
    assert result.fees_total_paise == 9_645
    assert result.total_paise == 34_545


def test_no_fees_means_total_equals_items_subtotal() -> None:
    result = landed_cost(make_quote(), CART)
    assert result.fee_lines == ()
    assert result.total_paise == 24_900


def test_zero_platform_fee_is_charged_as_zero_and_not_marked_waived() -> None:
    result = landed_cost(make_quote(Fee(kind=FeeKind.PLATFORM, amount_paise=0)), CART)
    line = result.fee_lines[0]
    assert line.charged_paise == 0
    assert line.waived is False
    assert line.waived_reason is None
    assert result.total_paise == 24_900


@pytest.mark.parametrize(("price", "charged"), [(19_899, 4_900), (19_900, 0), (19_901, 0)])
def test_free_delivery_threshold_boundary(price: int, charged: int) -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900)
    result = landed_cost(make_quote(delivery, price=price), CART)
    assert result.fee_lines[0].charged_paise == charged
    assert result.total_paise == price + charged


def test_waived_fee_keeps_listed_amount_and_explains_why() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900)
    line = landed_cost(make_quote(delivery, price=20_000), CART).fee_lines[0]
    assert line.listed_paise == 4_900
    assert line.charged_paise == 0
    assert line.waived is True
    assert line.waived_reason == "free above \u20b9199.00"


def test_threshold_uses_quantity_adjusted_subtotal() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900)
    result = landed_cost(make_quote(delivery, price=10_000, quantity=2), CART)
    assert result.fee_lines[0].charged_paise == 0
    assert result.total_paise == 20_000


def test_fee_without_threshold_is_never_waived() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900)
    result = landed_cost(make_quote(delivery, price=1_000_000), CART)
    assert result.fee_lines[0].charged_paise == 4_900
    assert result.total_paise == 1_004_900


def test_fee_lines_keep_quote_order() -> None:
    quote = make_quote(
        Fee(kind=FeeKind.DELIVERY, amount_paise=100),
        Fee(kind=FeeKind.PLATFORM, amount_paise=200),
        Fee(kind=FeeKind.TAX, amount_paise=300),
    )
    kinds = [line.kind for line in landed_cost(quote, CART).fee_lines]
    assert kinds == [FeeKind.DELIVERY, FeeKind.PLATFORM, FeeKind.TAX]


def test_landed_cost_is_deterministic() -> None:
    quote = make_quote(Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900))
    assert landed_cost(quote, CART) == landed_cost(quote, CART)
