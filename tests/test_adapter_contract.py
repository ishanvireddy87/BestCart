"""Contract tests: every discovered platform adapter must pass all of these.

The suite is parametrized over discover_adapters(), so a new adapter module is
tested automatically, with no new test code.
"""

from datetime import date

import pytest

from bestcart.adapters import (
    ListingNotFound,
    ListingUnavailable,
    PlatformAdapter,
    discover_adapters,
    load_adapters,
)
from bestcart.models import Cart, Listing, Offer, OrderLine, PlatformQuote
from bestcart.pricing import landed_cost

CART = Cart(as_of=date(2026, 12, 3))
NONSENSE = "zzqxv kjwpl"


@pytest.fixture(params=sorted(discover_adapters()))
def adapter(request: pytest.FixtureRequest) -> PlatformAdapter:
    return load_adapters()[request.param]


def catalog(adapter: PlatformAdapter) -> list[Listing]:
    return adapter.search("", limit=1000)


def first_available(adapter: PlatformAdapter) -> Listing:
    return next(listing for listing in catalog(adapter) if listing.available)


def test_name_is_non_empty_and_matches_registry(adapter: PlatformAdapter) -> None:
    assert adapter.name.strip()
    assert discover_adapters()[adapter.name] is type(adapter)


def test_synthetic_flag_is_a_bool(adapter: PlatformAdapter) -> None:
    assert isinstance(adapter.synthetic, bool)


def test_blank_search_browses_the_catalog(adapter: PlatformAdapter) -> None:
    listings = catalog(adapter)
    assert listings
    assert all(isinstance(listing, Listing) for listing in listings)
    ids = [listing.listing_id for listing in listings]
    assert len(ids) == len(set(ids))


def test_search_respects_the_limit(adapter: PlatformAdapter) -> None:
    size = len(catalog(adapter))
    assert len(adapter.search("", limit=1)) == 1
    assert len(adapter.search("", limit=3)) == min(3, size)


@pytest.mark.parametrize("limit", [0, -1])
def test_search_rejects_a_limit_below_one(adapter: PlatformAdapter, limit: int) -> None:
    with pytest.raises(ValueError):
        adapter.search("milk", limit=limit)


def test_search_is_deterministic(adapter: PlatformAdapter) -> None:
    assert adapter.search("amul vanilla") == adapter.search("amul vanilla")


def test_every_listing_is_found_by_its_own_name(adapter: PlatformAdapter) -> None:
    for listing in catalog(adapter):
        found = {item.listing_id for item in adapter.search(listing.name, limit=100)}
        assert listing.listing_id in found


def test_nonsense_query_finds_nothing(adapter: PlatformAdapter) -> None:
    assert adapter.search(NONSENSE) == []


def test_listings_are_labelled_with_their_platform(adapter: PlatformAdapter) -> None:
    assert all(listing.platform == adapter.name for listing in catalog(adapter))
    assert all(listing.synthetic == adapter.synthetic for listing in catalog(adapter))


def test_quote_reflects_the_order(adapter: PlatformAdapter) -> None:
    listing = first_available(adapter)
    quote = adapter.get_quote([OrderLine(listing_id=listing.listing_id, quantity=2)])
    assert isinstance(quote, PlatformQuote)
    assert quote.platform == adapter.name
    assert quote.synthetic == adapter.synthetic
    assert len(quote.items) == 1
    assert quote.items[0].quantity == 2
    assert quote.items[0].unit_price_paise == listing.unit_price_paise
    assert quote.items_subtotal_paise == 2 * listing.unit_price_paise


def test_empty_order_is_rejected(adapter: PlatformAdapter) -> None:
    with pytest.raises(ValueError):
        adapter.get_quote([])


def test_unknown_listing_raises_listing_not_found(adapter: PlatformAdapter) -> None:
    with pytest.raises(ListingNotFound):
        adapter.get_quote([OrderLine(listing_id="no-such-listing")])


def test_unavailable_listings_raise_listing_unavailable(adapter: PlatformAdapter) -> None:
    for listing in catalog(adapter):
        if not listing.available:
            with pytest.raises(ListingUnavailable):
                adapter.get_quote([OrderLine(listing_id=listing.listing_id)])


def test_quote_offers_match_get_offers(adapter: PlatformAdapter) -> None:
    quote = adapter.get_quote([OrderLine(listing_id=first_available(adapter).listing_id)])
    offers = adapter.get_offers()
    assert all(isinstance(offer, Offer) for offer in offers)
    assert quote.offers == tuple(offers)


def test_offer_codes_are_unique(adapter: PlatformAdapter) -> None:
    codes = [offer.code for offer in adapter.get_offers()]
    assert len(codes) == len(set(codes))


def test_quote_can_be_priced(adapter: PlatformAdapter) -> None:
    quote = adapter.get_quote([OrderLine(listing_id=first_available(adapter).listing_id)])
    breakdown = landed_cost(quote, CART)
    assert breakdown.platform == adapter.name
    assert breakdown.total_paise >= 0
