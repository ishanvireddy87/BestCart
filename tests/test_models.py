"""Tests for the domain models."""

from datetime import date

import pytest
from pydantic import ValidationError

from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote


def test_item_line_total_multiplies_price_by_quantity() -> None:
    item = Item(name="Nerds Gelato 100ml", unit_price_paise=24_900, quantity=2)
    assert item.line_total_paise == 49_800


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "Tub", "unit_price_paise": -1},
        {"name": "Tub", "unit_price_paise": 100, "quantity": 0},
        {"name": "", "unit_price_paise": 100},
    ],
)
def test_item_rejects_invalid_values(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Item(**kwargs)


def test_models_are_frozen() -> None:
    item = Item(name="Tub", unit_price_paise=100)
    with pytest.raises(ValidationError):
        item.quantity = 3


def test_models_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Item(name="Tub", unit_price_paise=100, colour="red")


def test_fee_allows_zero_amount_and_optional_free_threshold() -> None:
    free_platform_fee = Fee(kind=FeeKind.PLATFORM, amount_paise=0)
    assert free_platform_fee.amount_paise == 0
    assert free_platform_fee.free_above_paise is None
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900)
    assert delivery.free_above_paise == 19_900


def test_percent_offer_with_cap_and_minimum_order() -> None:
    offer = Offer(
        code="SAVE20",
        kind=OfferKind.COUPON,
        percent_bps=2_000,
        max_discount_paise=10_000,
        min_order_paise=29_900,
    )
    assert offer.percent_bps == 2_000
    assert offer.max_discount_paise == 10_000
    assert offer.stackable is True
    assert offer.first_order_only is False


def test_offer_must_give_a_benefit() -> None:
    with pytest.raises(ValidationError, match="discount or waive"):
        Offer(code="EMPTY", kind=OfferKind.COUPON)


def test_offer_cannot_be_both_percent_and_flat() -> None:
    with pytest.raises(ValidationError, match="both percent_bps and flat_paise"):
        Offer(code="BOTH", kind=OfferKind.COUPON, percent_bps=1_000, flat_paise=5_000)


def test_offer_percent_cannot_exceed_100_percent() -> None:
    with pytest.raises(ValidationError):
        Offer(code="TOOMUCH", kind=OfferKind.COUPON, percent_bps=10_001)


def test_offer_validity_window_must_be_ordered() -> None:
    with pytest.raises(ValidationError, match="valid_from"):
        Offer(
            code="BACKWARDS",
            kind=OfferKind.COUPON,
            flat_paise=5_000,
            valid_from=date(2026, 12, 31),
            valid_until=date(2026, 12, 1),
        )


def test_bank_offer_must_name_its_bank() -> None:
    with pytest.raises(ValidationError, match="name its bank"):
        Offer(code="CARD", kind=OfferKind.BANK, flat_paise=5_000)


def test_bank_name_is_normalized() -> None:
    offer = Offer(code="HDFC10", kind=OfferKind.BANK, bank="  HDFC ", percent_bps=1_000)
    assert offer.bank == "hdfc"


def test_membership_offer_can_waive_fees_without_a_discount() -> None:
    perk = Offer(code="GOLD", kind=OfferKind.MEMBERSHIP, waives_fees=(FeeKind.DELIVERY,))
    assert perk.waives_fees == (FeeKind.DELIVERY,)


def test_quote_subtotal_sums_line_totals_and_defaults_are_empty() -> None:
    quote = PlatformQuote(
        platform="Swiggy",
        items=(
            Item(name="Nerds Gelato 100ml", unit_price_paise=24_900, quantity=2),
            Item(name="Brownie", unit_price_paise=9_900),
        ),
    )
    assert quote.items_subtotal_paise == 59_700
    assert quote.fees == ()
    assert quote.offers == ()
    assert quote.synthetic is False


def test_quote_requires_at_least_one_item() -> None:
    with pytest.raises(ValidationError):
        PlatformQuote(platform="Swiggy", items=())


def test_quote_builds_tuples_and_enums_from_plain_data() -> None:
    quote = PlatformQuote(
        platform="Zepto",
        items=[{"name": "Tub", "unit_price_paise": 100}],
        fees=[{"kind": "delivery", "amount_paise": 2_500}],
        synthetic=True,
    )
    assert isinstance(quote.items, tuple)
    assert quote.items[0].name == "Tub"
    assert quote.fees[0].kind is FeeKind.DELIVERY
    assert quote.synthetic is True


def test_cart_normalizes_bank_and_memberships() -> None:
    cart = Cart(
        as_of=date(2026, 12, 3),
        bank=" HDFC ",
        memberships={"Swiggy One", "ZOMATO Gold"},
    )
    assert cart.bank == "hdfc"
    assert cart.memberships == frozenset({"swiggy one", "zomato gold"})


def test_cart_defaults() -> None:
    cart = Cart(as_of=date(2026, 12, 3))
    assert cart.bank is None
    assert cart.is_first_order is False
    assert cart.memberships == frozenset()


def test_cart_parses_iso_date_strings() -> None:
    assert Cart(as_of="2026-12-03").as_of == date(2026, 12, 3)
