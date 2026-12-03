"""Tests for offers: eligibility, stacking, caps and clamping."""

from datetime import date

import pytest

from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote
from bestcart.pricing import landed_cost

TODAY = date(2026, 12, 3)


def make_quote(*offers: Offer, price: int = 30_000, fees: tuple[Fee, ...] = ()) -> PlatformQuote:
    item = Item(name="Nerds Gelato 100ml", unit_price_paise=price)
    return PlatformQuote(platform="Swiggy", items=(item,), fees=fees, offers=offers)


def make_cart(**overrides: object) -> Cart:
    return Cart(as_of=TODAY, **overrides)


def coupon(code: str, **kwargs: object) -> Offer:
    return Offer(code=code, kind=OfferKind.COUPON, **kwargs)


def test_flat_coupon_reduces_total() -> None:
    result = landed_cost(make_quote(coupon("FLAT50", flat_paise=5_000)), make_cart())
    line = result.discount_lines[0]
    assert (line.code, line.kind, line.amount_paise) == ("FLAT50", OfferKind.COUPON, 5_000)
    assert result.discounts_total_paise == 5_000
    assert result.total_paise == 25_000


def test_percent_coupon_is_a_share_of_the_items_subtotal() -> None:
    result = landed_cost(make_quote(coupon("TEN", percent_bps=1_000)), make_cart())
    assert result.discounts_total_paise == 3_000
    assert result.total_paise == 27_000


def test_percent_discount_is_capped() -> None:
    offer = coupon("CAPPED", percent_bps=2_000, max_discount_paise=4_000)
    result = landed_cost(make_quote(offer), make_cart())
    assert result.discounts_total_paise == 4_000
    assert result.total_paise == 26_000


def test_minimum_order_not_met_skips_the_offer_with_a_reason() -> None:
    offer = coupon("BIG", flat_paise=5_000, min_order_paise=50_000)
    result = landed_cost(make_quote(offer), make_cart())
    assert result.discount_lines == ()
    assert result.skipped_offers[0].code == "BIG"
    assert result.skipped_offers[0].reason == "minimum order \u20b9500.00 not met"
    assert result.total_paise == 30_000


def test_minimum_order_exactly_met_applies() -> None:
    offer = coupon("EXACT", flat_paise=5_000, min_order_paise=30_000)
    assert landed_cost(make_quote(offer), make_cart()).total_paise == 25_000


def test_expired_offer_is_skipped() -> None:
    offer = coupon("OLD", flat_paise=5_000, valid_until=date(2026, 12, 2))
    result = landed_cost(make_quote(offer), make_cart())
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "expired on 2026-12-02"


def test_offer_not_yet_valid_is_skipped() -> None:
    offer = coupon("SOON", flat_paise=5_000, valid_from=date(2026, 12, 4))
    result = landed_cost(make_quote(offer), make_cart())
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "not valid until 2026-12-04"


@pytest.mark.parametrize("window", [{"valid_from": TODAY}, {"valid_until": TODAY}])
def test_validity_window_is_inclusive(window: dict[str, date]) -> None:
    result = landed_cost(make_quote(coupon("EDGE", flat_paise=5_000, **window)), make_cart())
    assert result.discounts_total_paise == 5_000


def test_bank_offer_applies_when_the_card_matches() -> None:
    offer = Offer(code="HDFC10", kind=OfferKind.BANK, bank="HDFC", percent_bps=1_000)
    result = landed_cost(make_quote(offer), make_cart(bank=" hdfc "))
    assert result.discounts_total_paise == 3_000


@pytest.mark.parametrize("bank", ["icici", None])
def test_bank_offer_is_skipped_for_another_or_no_card(bank: str | None) -> None:
    offer = Offer(code="HDFC10", kind=OfferKind.BANK, bank="HDFC", percent_bps=1_000)
    result = landed_cost(make_quote(offer), make_cart(bank=bank))
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "requires a hdfc card"


def test_first_order_offer_applies_on_a_first_order() -> None:
    offer = coupon("WELCOME", flat_paise=5_000, first_order_only=True)
    result = landed_cost(make_quote(offer), make_cart(is_first_order=True))
    assert result.discounts_total_paise == 5_000


def test_first_order_offer_is_skipped_otherwise() -> None:
    offer = coupon("WELCOME", flat_paise=5_000, first_order_only=True)
    result = landed_cost(make_quote(offer), make_cart(is_first_order=False))
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "first order only"


def test_membership_offer_applies_for_a_member_of_that_platform() -> None:
    offer = Offer(code="GOLD10", kind=OfferKind.MEMBERSHIP, percent_bps=1_000)
    result = landed_cost(make_quote(offer), make_cart(memberships={"Swiggy"}))
    assert result.discounts_total_paise == 3_000


def test_membership_offer_is_skipped_for_a_non_member() -> None:
    offer = Offer(code="GOLD10", kind=OfferKind.MEMBERSHIP, percent_bps=1_000)
    result = landed_cost(make_quote(offer), make_cart())
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "requires Swiggy membership"


def test_stackable_offers_are_all_applied_in_quote_order() -> None:
    first = coupon("A", flat_paise=2_000)
    second = Offer(code="B", kind=OfferKind.BANK, bank="hdfc", percent_bps=1_000)
    result = landed_cost(make_quote(first, second), make_cart(bank="hdfc"))
    assert [line.code for line in result.discount_lines] == ["A", "B"]
    assert result.discounts_total_paise == 5_000


def test_larger_non_stackable_offer_beats_the_stackable_group() -> None:
    offers = (
        coupon("A", flat_paise=1_000),
        coupon("B", flat_paise=1_000),
        coupon("C", flat_paise=5_000, stackable=False),
    )
    result = landed_cost(make_quote(*offers), make_cart())
    assert [line.code for line in result.discount_lines] == ["C"]
    assert {skipped.code for skipped in result.skipped_offers} == {"A", "B"}
    assert {skipped.reason for skipped in result.skipped_offers} == {
        "not in the best valid combination"
    }


def test_larger_stackable_group_beats_a_non_stackable_offer() -> None:
    offers = (
        coupon("A", flat_paise=3_000),
        coupon("B", flat_paise=3_000),
        coupon("C", flat_paise=4_000, stackable=False),
    )
    result = landed_cost(make_quote(*offers), make_cart())
    assert [line.code for line in result.discount_lines] == ["A", "B"]
    assert result.discounts_total_paise == 6_000
    assert [skipped.code for skipped in result.skipped_offers] == ["C"]


def test_best_of_two_non_stackable_offers_wins() -> None:
    offers = (
        coupon("X", flat_paise=3_000, stackable=False),
        coupon("Y", flat_paise=4_000, stackable=False),
    )
    result = landed_cost(make_quote(*offers), make_cart())
    assert [line.code for line in result.discount_lines] == ["Y"]
    assert [skipped.code for skipped in result.skipped_offers] == ["X"]


def test_tie_goes_to_the_stackable_group() -> None:
    offers = (
        coupon("N", flat_paise=2_000, stackable=False),
        coupon("S", flat_paise=2_000),
    )
    result = landed_cost(make_quote(*offers), make_cart())
    assert [line.code for line in result.discount_lines] == ["S"]
    assert [skipped.code for skipped in result.skipped_offers] == ["N"]


def test_discount_is_clamped_to_items_subtotal_and_fees_are_still_charged() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900)
    quote = make_quote(coupon("HUGE", flat_paise=100_000), fees=(delivery,))
    result = landed_cost(quote, make_cart())
    assert result.discounts_total_paise == 30_000
    assert result.total_paise == 4_900


def test_several_discounts_are_clamped_in_quote_order() -> None:
    quote = make_quote(
        coupon("A", flat_paise=7_000),
        coupon("B", flat_paise=7_000),
        price=10_000,
    )
    result = landed_cost(quote, make_cart())
    assert [line.amount_paise for line in result.discount_lines] == [7_000, 3_000]
    assert result.total_paise == 0


def test_percent_applies_to_items_only_not_to_fees() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=5_000)
    quote = make_quote(coupon("TEN", percent_bps=1_000), fees=(delivery,))
    result = landed_cost(quote, make_cart())
    assert result.discounts_total_paise == 3_000
    assert result.total_paise == 32_000


def test_offer_with_zero_discount_is_skipped() -> None:
    result = landed_cost(make_quote(coupon("ZERO", percent_bps=0)), make_cart())
    assert result.discount_lines == ()
    assert result.skipped_offers[0].reason == "gives no discount on this order"


def test_free_delivery_threshold_is_checked_before_discounts() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900)
    quote = make_quote(coupon("FLAT50", flat_paise=5_000), price=20_000, fees=(delivery,))
    result = landed_cost(quote, make_cart())
    assert result.fee_lines[0].charged_paise == 0
    assert result.total_paise == 15_000


def test_fee_waiving_perk_gives_no_discount_line() -> None:
    perk = Offer(code="GOLD", kind=OfferKind.MEMBERSHIP, waives_fees=(FeeKind.DELIVERY,))
    result = landed_cost(make_quote(perk), make_cart(memberships={"swiggy"}))
    assert result.discount_lines == ()
    assert result.skipped_offers == ()
    assert result.total_paise == 30_000


def test_landed_cost_with_offers_is_deterministic() -> None:
    offers = (
        coupon("A", flat_paise=2_000),
        coupon("B", percent_bps=1_000, stackable=False),
    )
    quote = make_quote(*offers)
    assert landed_cost(quote, make_cart()) == landed_cost(quote, make_cart())


def test_offer_with_nothing_left_to_discount_is_skipped() -> None:
    quote = make_quote(
        coupon("ALL", flat_paise=10_000),
        coupon("MORE", flat_paise=5_000),
        price=10_000,
    )
    result = landed_cost(quote, make_cart())
    assert [line.code for line in result.discount_lines] == ["ALL"]
    assert [skipped.code for skipped in result.skipped_offers] == ["MORE"]
    assert result.total_paise == 0
