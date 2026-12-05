"""Tests for the four synthetic platform fixtures: data quality and a golden ranking."""

from datetime import date

import pytest

from bestcart.adapters import PlatformAdapter, discover_adapters, load_adapters
from bestcart.models import Cart, FeeKind, Listing, OfferKind, OrderLine
from bestcart.pricing import landed_cost

PLATFORMS = ["Instamart", "Swiggy", "Zepto", "Zomato"]
CART = Cart(as_of=date(2026, 12, 3))

# The same product on every platform, under four different names.
WONKA = {
    "Swiggy": "swg-001",
    "Zomato": "zmt-1001",
    "Zepto": "zpt-a01",
    "Instamart": "imt-501",
}

# Basket A: 2 x Wonka Nerds + 1 x Amul Vanilla 1 L. Totals are in paise, cheapest first.
BASKET_A = {
    "Swiggy": [("swg-001", 2), ("swg-002", 1)],
    "Zomato": [("zmt-1001", 2), ("zmt-1002", 1)],
    "Zepto": [("zpt-a01", 2), ("zpt-a02", 1)],
    "Instamart": [("imt-501", 2), ("imt-502", 1)],
}
TOTALS_A = {"Instamart": 69_000, "Zepto": 69_200, "Swiggy": 72_300, "Zomato": 77_300}

# Basket B: one packet of Lay's Classic Salted. Fees dominate a small basket.
BASKET_B = {
    "Swiggy": [("swg-005", 1)],
    "Zomato": [("zmt-1005", 1)],
    "Zepto": [("zpt-a05", 1)],
    "Instamart": [("imt-505", 1)],
}
TOTALS_B = {"Zepto": 5_400, "Instamart": 5_500, "Swiggy": 8_400, "Zomato": 8_500}


@pytest.fixture(scope="module")
def adapters() -> dict[str, PlatformAdapter]:
    return load_adapters()


def catalog(adapter: PlatformAdapter) -> list[Listing]:
    return adapter.search("", limit=100)


def test_the_four_platforms_are_discovered() -> None:
    assert set(PLATFORMS) <= set(discover_adapters())


@pytest.mark.parametrize("platform", PLATFORMS)
def test_each_catalog_looks_realistic(adapters: dict[str, PlatformAdapter], platform: str) -> None:
    adapter = adapters[platform]
    listings = catalog(adapter)
    assert len(listings) >= 10
    assert all(listing.synthetic for listing in listings)
    assert any(not listing.available for listing in listings)
    kinds = {offer.kind for offer in adapter.get_offers()}
    assert kinds >= {OfferKind.COUPON, OfferKind.BANK, OfferKind.MEMBERSHIP}
    quote = adapter.get_quote([OrderLine(listing_id=listings[0].listing_id)])
    assert FeeKind.DELIVERY in {fee.kind for fee in quote.fees}


def test_listing_ids_are_unique_across_platforms(adapters: dict[str, PlatformAdapter]) -> None:
    ids = [listing.listing_id for name in PLATFORMS for listing in catalog(adapters[name])]
    assert len(ids) == len(set(ids))


def test_instamart_charges_no_platform_fee(adapters: dict[str, PlatformAdapter]) -> None:
    quote = adapters["Instamart"].get_quote([OrderLine(listing_id="imt-501")])
    fees = {fee.kind: fee.amount_paise for fee in quote.fees}
    assert fees[FeeKind.PLATFORM] == 0


@pytest.mark.parametrize(
    ("platform", "code", "listing_id", "expiry"),
    [
        ("Swiggy", "FEST20", "swg-001", "2026-11-30"),
        ("Instamart", "SUMMER25", "imt-501", "2026-10-31"),
    ],
)
def test_expired_offers_are_skipped(
    adapters: dict[str, PlatformAdapter],
    platform: str,
    code: str,
    listing_id: str,
    expiry: str,
) -> None:
    quote = adapters[platform].get_quote([OrderLine(listing_id=listing_id)])
    reasons = {skipped.code: skipped.reason for skipped in landed_cost(quote, CART).skipped_offers}
    assert reasons[code] == f"expired on {expiry}"


def test_the_same_product_is_named_differently_on_every_platform(
    adapters: dict[str, PlatformAdapter],
) -> None:
    names = set()
    for platform, listing_id in WONKA.items():
        listings = catalog(adapters[platform])
        listing = next(item for item in listings if item.listing_id == listing_id)
        names.add(listing.name)
    assert len(names) == len(WONKA)


@pytest.mark.parametrize(("platform", "listing_id"), list(WONKA.items()))
def test_search_finds_the_wonka_product_on_every_platform(
    adapters: dict[str, PlatformAdapter], platform: str, listing_id: str
) -> None:
    assert adapters[platform].search("wonka nerds")[0].listing_id == listing_id


@pytest.mark.parametrize(("basket", "expected"), [(BASKET_A, TOTALS_A), (BASKET_B, TOTALS_B)])
def test_golden_basket_totals_and_ranking(
    adapters: dict[str, PlatformAdapter],
    basket: dict[str, list[tuple[str, int]]],
    expected: dict[str, int],
) -> None:
    totals = {}
    for platform, lines in basket.items():
        order = [OrderLine(listing_id=lid, quantity=qty) for lid, qty in lines]
        totals[platform] = landed_cost(adapters[platform].get_quote(order), CART).total_paise
    assert totals == expected
    assert sorted(totals, key=totals.__getitem__) == list(expected)
