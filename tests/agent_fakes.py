"""Fake platforms for agent tests: hand-made listings, a flat delivery fee, optional offers."""

from collections.abc import Sequence

from bestcart.adapters.base import AdapterError, PlatformAdapter
from bestcart.models import Fee, Item, Listing, Offer, OrderLine, PlatformQuote


def listing(platform: str, listing_id: str, name: str, size: str, price: int = 5000) -> Listing:
    return Listing(
        platform=platform,
        listing_id=listing_id,
        name=name,
        size_label=size,
        unit_price_paise=price,
        synthetic=True,
    )


def fake_adapter(
    platform: str,
    listings: list[Listing],
    *,
    fee_paise: int = 0,
    offers: Sequence[Offer] = (),
    fail_search: bool = False,
    fail_quote: bool = False,
) -> PlatformAdapter:
    by_id = {item.listing_id: item for item in listings}
    fees = (Fee(kind="delivery", amount_paise=fee_paise),) if fee_paise else ()

    class Fake(PlatformAdapter):
        name = platform
        synthetic = True

        def search(self, query: str, limit: int = 10) -> list[Listing]:
            if fail_search:
                raise AdapterError("platform is down")
            return list(listings)[:limit]

        def get_quote(self, lines: Sequence[OrderLine]) -> PlatformQuote:
            if fail_quote:
                raise AdapterError("quote service down")
            items = tuple(
                Item(
                    name=by_id[line.listing_id].name,
                    size_label=by_id[line.listing_id].size_label,
                    unit_price_paise=by_id[line.listing_id].unit_price_paise,
                    quantity=line.quantity,
                )
                for line in lines
            )
            return PlatformQuote(
                platform=platform, items=items, fees=fees, offers=tuple(offers), synthetic=True
            )

        def get_offers(self) -> list[Offer]:
            return list(offers)

    return Fake()
