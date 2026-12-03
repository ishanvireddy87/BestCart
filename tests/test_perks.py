"""Tests for membership perks: offers that waive fees."""

from datetime import date

from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote
from bestcart.pricing import CostBreakdown, FeeLine, landed_cost

TODAY = date(2026, 12, 3)
DELIVERY = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900)
PLATFORM = Fee(kind=FeeKind.PLATFORM, amount_paise=500)
MEMBER = Cart(as_of=TODAY, memberships={"swiggy"})
NON_MEMBER = Cart(as_of=TODAY)


def make_quote(*offers: Offer, fees: tuple[Fee, ...] = ()) -> PlatformQuote:
    item = Item(name="Nerds Gelato 100ml", unit_price_paise=30_000)
    return PlatformQuote(platform="Swiggy", items=(item,), fees=fees, offers=offers)


def perk(code: str, *kinds: FeeKind, **kwargs: object) -> Offer:
    return Offer(code=code, kind=OfferKind.MEMBERSHIP, waives_fees=kinds, **kwargs)


def coupon(code: str, **kwargs: object) -> Offer:
    return Offer(code=code, kind=OfferKind.COUPON, **kwargs)


def fee_line(result: CostBreakdown, kind: FeeKind) -> FeeLine:
    return next(line for line in result.fee_lines if line.kind is kind)


def test_member_perk_waives_delivery_and_leaves_other_fees() -> None:
    quote = make_quote(perk("GOLD", FeeKind.DELIVERY), fees=(DELIVERY, PLATFORM))
    result = landed_cost(quote, MEMBER)
    delivery = fee_line(result, FeeKind.DELIVERY)
    assert (delivery.listed_paise, delivery.charged_paise) == (4_900, 0)
    assert delivery.waived_reason == "waived by GOLD"
    assert fee_line(result, FeeKind.PLATFORM).charged_paise == 500
    assert result.total_paise == 30_500


def test_perk_is_skipped_for_a_non_member() -> None:
    quote = make_quote(perk("GOLD", FeeKind.DELIVERY), fees=(DELIVERY, PLATFORM))
    result = landed_cost(quote, NON_MEMBER)
    assert [skipped.code for skipped in result.skipped_offers] == ["GOLD"]
    assert result.skipped_offers[0].reason == "requires Swiggy membership"
    assert fee_line(result, FeeKind.DELIVERY).charged_paise == 4_900
    assert result.total_paise == 35_400


def test_one_perk_can_waive_several_fee_kinds() -> None:
    quote = make_quote(perk("GOLD", FeeKind.DELIVERY, FeeKind.PLATFORM), fees=(DELIVERY, PLATFORM))
    result = landed_cost(quote, MEMBER)
    assert result.fees_total_paise == 0
    assert result.total_paise == 30_000


def test_perk_and_coupon_both_apply() -> None:
    quote = make_quote(
        perk("GOLD", FeeKind.DELIVERY),
        coupon("FLAT50", flat_paise=5_000),
        fees=(DELIVERY, PLATFORM),
    )
    result = landed_cost(quote, MEMBER)
    assert fee_line(result, FeeKind.DELIVERY).charged_paise == 0
    assert result.discounts_total_paise == 5_000
    assert result.total_paise == 25_500


def test_perk_does_not_use_up_the_non_stackable_slot() -> None:
    quote = make_quote(
        coupon("BIG", flat_paise=5_000, stackable=False),
        perk("GOLD", FeeKind.DELIVERY),
        fees=(DELIVERY,),
    )
    result = landed_cost(quote, MEMBER)
    assert [line.code for line in result.discount_lines] == ["BIG"]
    assert fee_line(result, FeeKind.DELIVERY).charged_paise == 0
    assert result.total_paise == 25_000


def test_offer_with_discount_and_waiver_applies_both() -> None:
    quote = make_quote(
        coupon("FREEDEL", flat_paise=2_000, waives_fees=(FeeKind.DELIVERY,)),
        fees=(DELIVERY,),
    )
    result = landed_cost(quote, NON_MEMBER)
    assert [line.code for line in result.discount_lines] == ["FREEDEL"]
    assert fee_line(result, FeeKind.DELIVERY).waived_reason == "waived by FREEDEL"
    assert result.total_paise == 28_000


def test_waiver_offer_wins_when_free_delivery_makes_it_cheaper() -> None:
    quote = make_quote(
        coupon("N", flat_paise=1_000, stackable=False, waives_fees=(FeeKind.DELIVERY,)),
        coupon("M", flat_paise=5_000, stackable=False),
        fees=(DELIVERY,),
    )
    result = landed_cost(quote, NON_MEMBER)
    assert [line.code for line in result.discount_lines] == ["N"]
    assert [skipped.code for skipped in result.skipped_offers] == ["M"]
    assert fee_line(result, FeeKind.DELIVERY).waived_reason == "waived by N"
    assert result.total_paise == 29_000


def test_bigger_discount_wins_over_a_smaller_discount_with_waiver() -> None:
    quote = make_quote(
        coupon("N", flat_paise=1_000, stackable=False, waives_fees=(FeeKind.DELIVERY,)),
        coupon("M", flat_paise=9_000, stackable=False),
        fees=(DELIVERY,),
    )
    result = landed_cost(quote, NON_MEMBER)
    assert [line.code for line in result.discount_lines] == ["M"]
    assert [skipped.code for skipped in result.skipped_offers] == ["N"]
    assert fee_line(result, FeeKind.DELIVERY).charged_paise == 4_900
    assert result.total_paise == 25_900


def test_threshold_waiver_keeps_its_own_reason() -> None:
    delivery = Fee(kind=FeeKind.DELIVERY, amount_paise=4_900, free_above_paise=19_900)
    result = landed_cost(make_quote(perk("GOLD", FeeKind.DELIVERY), fees=(delivery,)), MEMBER)
    assert fee_line(result, FeeKind.DELIVERY).waived_reason == "free above \u20b9199.00"
    assert result.total_paise == 30_000


def test_zero_listed_fee_is_not_marked_waived() -> None:
    free_platform_fee = Fee(kind=FeeKind.PLATFORM, amount_paise=0)
    quote = make_quote(perk("GOLD", FeeKind.PLATFORM), fees=(free_platform_fee,))
    line = fee_line(landed_cost(quote, MEMBER), FeeKind.PLATFORM)
    assert line.charged_paise == 0
    assert line.waived is False


def test_perk_must_meet_the_minimum_order() -> None:
    quote = make_quote(perk("GOLD", FeeKind.DELIVERY, min_order_paise=50_000), fees=(DELIVERY,))
    result = landed_cost(quote, MEMBER)
    assert result.skipped_offers[0].reason == "minimum order \u20b9500.00 not met"
    assert fee_line(result, FeeKind.DELIVERY).charged_paise == 4_900
    assert result.total_paise == 34_900


def test_zero_value_discount_with_a_waiver_still_acts_as_a_perk() -> None:
    offer = coupon("ZEROFREE", percent_bps=0, waives_fees=(FeeKind.DELIVERY,))
    result = landed_cost(make_quote(offer, fees=(DELIVERY,)), NON_MEMBER)
    assert result.discount_lines == ()
    assert result.skipped_offers == ()
    assert fee_line(result, FeeKind.DELIVERY).charged_paise == 0
    assert result.total_paise == 30_000


def test_first_perk_in_quote_order_gets_the_credit() -> None:
    quote = make_quote(
        perk("G1", FeeKind.DELIVERY),
        perk("G2", FeeKind.DELIVERY),
        fees=(DELIVERY,),
    )
    result = landed_cost(quote, MEMBER)
    assert fee_line(result, FeeKind.DELIVERY).waived_reason == "waived by G1"
    assert result.total_paise == 30_000
