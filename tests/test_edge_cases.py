"""Edge cases that earlier tests did not pin down."""

from datetime import date, timedelta

import pytest

from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote
from bestcart.pricing import CostBreakdown, FeeLine, landed_cost

TODAY = date(2026, 12, 3)
CART = Cart(as_of=TODAY)
DELIVERY = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900)


def make_quote(*offers: Offer, price: int = 30_000, fees: tuple[Fee, ...] = ()) -> PlatformQuote:
    item = Item(name="Nerds Gelato 100ml", unit_price_paise=price)
    return PlatformQuote(platform="Swiggy", items=(item,), fees=fees, offers=offers)


def coupon(code: str, **kwargs: object) -> Offer:
    return Offer(code=code, kind=OfferKind.COUPON, **kwargs)


def fee_line(result: CostBreakdown, kind: FeeKind) -> FeeLine:
    return next(line for line in result.fee_lines if line.kind is kind)


@pytest.mark.parametrize("order", [("E", "W"), ("W", "E")])
def test_waiver_survives_when_its_discount_is_clamped_away(order: tuple[str, str]) -> None:
    offers = {
        "E": coupon("E", flat_paise=10_000),
        "W": coupon("W", flat_paise=6_000, waives_fees=(FeeKind.DELIVERY,)),
    }
    quote = make_quote(*(offers[key] for key in order), price=10_000, fees=(DELIVERY,))
    result = landed_cost(quote, CART)
    assert result.discounts_total_paise == 10_000
    assert fee_line(result, FeeKind.DELIVERY).waived_reason == "waived by W"
    assert result.total_paise == 0


def test_zero_priced_basket_has_nothing_to_discount() -> None:
    quote = make_quote(coupon("FLAT50", flat_paise=5_000), price=0, fees=(DELIVERY,))
    result = landed_cost(quote, CART)
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "no discount left on this order"
    assert result.total_paise == 4_900


def test_eligibility_reasons_follow_a_fixed_order() -> None:
    offer = coupon(
        "OLD",
        flat_paise=5_000,
        valid_until=TODAY - timedelta(days=1),
        min_order_paise=50_000,
    )
    result = landed_cost(make_quote(offer), CART)
    assert result.skipped_offers[0].reason == "expired on 2026-12-02"


@pytest.mark.parametrize(("price", "discount"), [(99, 2), (100, 3)])
def test_percent_discount_rounds_half_up_to_whole_paise(price: int, discount: int) -> None:
    result = landed_cost(make_quote(coupon("QUARTER", percent_bps=250), price=price), CART)
    assert result.discounts_total_paise == discount
    assert result.total_paise == price - discount
