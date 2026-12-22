"""Pricing a saved list on each single app, checked against the pricing engine."""

from datetime import date

import pytest
from pydantic import ValidationError

from bestcart.catalog.models import CatalogListing, Product
from bestcart.checkout.estimate import ALERT, ListEntry, PlatformTerms, check_list
from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote
from bestcart.money import format_inr
from bestcart.pricing import landed_cost


def stock(platform: str, product: str, price: int, available: bool = True) -> CatalogListing:
    return CatalogListing(
        platform=platform,
        listing_id=f"{product}-{platform}",
        price_paise=price,
        available=available,
    )


def product(product_id: str, name: str, size: str, listings: list[CatalogListing]) -> Product:
    return Product(
        id=product_id,
        name=name,
        brand="Brand",
        size_label=size,
        section="s1",
        listings=tuple(listings),
    )


CHIPS = product(
    "p1", "Chips", "52 g", [stock("A", "p1", 2000), stock("B", "p1", 2200), stock("C", "p1", 2100)]
)
COLA = product(
    "p2",
    "Cola",
    "750 ml",
    [stock("A", "p2", 3800), stock("B", "p2", 3600), stock("C", "p2", 3700, available=False)],
)
GUM = product(
    "p3",
    "Gum",
    "1 pc",
    [stock("A", "p3", 500, available=False), stock("B", "p3", 500, False), stock("C", "p3", 500)],
)
SAME = product(
    "p4", "Same", "1 pc", [stock("A", "p4", 1000), stock("B", "p4", 1000), stock("C", "p4", 1000)]
)
HDFC20 = Offer(
    code="HDFC20",
    kind=OfferKind.BANK,
    percent_bps=2000,
    max_discount_paise=1500,
    bank="hdfc",
)
FEES_A = (
    Fee(kind=FeeKind.DELIVERY, amount_paise=3000, free_above_paise=10000),
    Fee(kind=FeeKind.PLATFORM, amount_paise=500),
)
FEES_B = (Fee(kind=FeeKind.DELIVERY, amount_paise=2500),)
TERMS = {
    "A": PlatformTerms(fees=FEES_A, offers=(HDFC20,)),
    "B": PlatformTerms(fees=FEES_B),
    "C": PlatformTerms(),
}
PLATFORMS = ("A", "B", "C", "D")  # D has no fee schedule
CART = Cart(as_of=date(2026, 12, 9))
MIXED = [
    ListEntry(product=CHIPS, quantity=2, platform="A"),
    ListEntry(product=COLA, quantity=1, platform="B"),
]


def totals(result) -> list[tuple[str, int | None]]:
    return [(estimate.platform, estimate.total_paise) for estimate in result.estimates]


def test_items_on_different_apps_raise_the_alert_and_name_the_cheapest_single_app() -> None:
    result = check_list(MIXED, PLATFORMS, TERMS, CART)
    assert ALERT == "Add items from the same platform"
    assert result.alert == ALERT
    assert result.same_platform is False
    assert result.platforms_in_list == ("A", "B")
    assert totals(result) == [("B", 10500), ("A", 11300), ("C", None), ("D", None)]
    assert (result.best_platform, result.best_total_paise) == ("B", 10500)
    assert format_inr(10500) in result.message and "B" in result.message


def test_a_platform_missing_an_item_or_its_fees_is_never_given_a_total() -> None:
    result = check_list(MIXED, PLATFORMS, TERMS, CART)
    by_name = {estimate.platform: estimate for estimate in result.estimates}
    assert by_name["C"].complete is False and by_name["C"].missing == ("Cola 750 ml",)
    assert by_name["C"].breakdown is None
    assert by_name["D"].complete is False
    assert by_name["D"].problem is not None and "no fee schedule" in by_name["D"].problem


def test_the_buyers_bank_decides_whether_an_offer_applies() -> None:
    with_card = Cart(as_of=date(2026, 12, 9), bank="HDFC")
    result = check_list(MIXED, PLATFORMS, TERMS, with_card)
    assert totals(result)[:2] == [("A", 9800), ("B", 10500)]
    assert result.best_platform == "A"
    assert format_inr(9800) in result.message
    chosen = result.estimates[0].breakdown
    assert chosen is not None and chosen.discounts_total_paise == 1500
    plain = check_list(MIXED, PLATFORMS, TERMS, CART).estimates[1].breakdown
    assert plain is not None
    assert [(skip.code, skip.reason) for skip in plain.skipped_offers] == [
        ("HDFC20", "requires a hdfc card")
    ]


def test_an_estimate_equals_the_engine_pricing_the_same_quote_directly() -> None:
    result = check_list(MIXED, PLATFORMS, TERMS, CART)
    by_name = {estimate.platform: estimate for estimate in result.estimates}
    quote = PlatformQuote(
        platform="B",
        items=(
            Item(name="Chips", size_label="52 g", unit_price_paise=2200, quantity=2),
            Item(name="Cola", size_label="750 ml", unit_price_paise=3600, quantity=1),
        ),
        fees=FEES_B,
        synthetic=True,
    )
    assert by_name["B"].total_paise == landed_cost(quote, CART).total_paise == 10500


def test_a_list_on_one_app_gets_no_alert_and_that_apps_total() -> None:
    entries = [
        ListEntry(product=CHIPS, quantity=2, platform="A"),
        ListEntry(product=COLA, quantity=1, platform="A"),
    ]
    result = check_list(entries, PLATFORMS, TERMS, CART)
    assert result.alert is None and result.same_platform is True
    assert result.platforms_in_list == ("A",)
    assert result.message == f"All items are on A. Estimated total: {format_inr(11300)}."


def test_a_list_on_one_app_that_cannot_supply_it_has_no_estimate() -> None:
    entries = [ListEntry(product=COLA, quantity=1, platform="C")]
    result = check_list(entries, PLATFORMS, TERMS, CART)
    assert result.alert is None
    assert result.message == "C cannot supply the whole list right now, so there is no estimate."
    assert totals(result)[:2] == [("B", 6100), ("A", 7300)]


def test_when_no_single_app_has_everything_there_is_no_best_app() -> None:
    entries = [
        ListEntry(product=COLA, quantity=1, platform="A"),
        ListEntry(product=GUM, quantity=1, platform="C"),
    ]
    result = check_list(entries, PLATFORMS, TERMS, CART)
    assert result.alert == ALERT
    assert result.best_platform is None and result.best_total_paise is None
    assert result.message.startswith("No single app has every item")
    assert all(estimate.total_paise is None for estimate in result.estimates)


def test_an_empty_list_is_not_an_error() -> None:
    result = check_list([], PLATFORMS, TERMS, CART)
    assert result.alert is None and result.estimates == ()
    assert result.message == "Your list is empty."


def test_equal_totals_are_ordered_by_platform_name() -> None:
    terms = {name: PlatformTerms() for name in ("A", "B", "C")}
    entries = [ListEntry(product=SAME, quantity=1, platform="A")]
    result = check_list(entries, PLATFORMS, terms, CART)
    assert totals(result) == [("A", 1000), ("B", 1000), ("C", 1000), ("D", None)]


def test_an_entry_needs_at_least_one_of_the_item() -> None:
    with pytest.raises(ValidationError):
        ListEntry(product=CHIPS, quantity=0, platform="A")
