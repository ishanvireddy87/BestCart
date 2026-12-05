"""Toing was added with one JSON file and one three-line adapter, and nothing else."""

from datetime import date

from bestcart.adapters import discover_adapters, load_adapters
from bestcart.models import Cart, OrderLine
from bestcart.pricing import landed_cost

CART = Cart(as_of=date(2026, 12, 3))
CHIPS = {
    "Swiggy": "swg-005",
    "Zomato": "zmt-1005",
    "Zepto": "zpt-a05",
    "Instamart": "imt-505",
    "Toing": "tng-005",
}


def test_toing_is_discovered_without_any_registration() -> None:
    assert "Toing" in discover_adapters()


def test_toing_wins_the_small_basket_and_the_total_is_hand_checked() -> None:
    adapters = load_adapters()
    totals = {
        platform: landed_cost(
            adapters[platform].get_quote([OrderLine(listing_id=listing_id)]), CART
        ).total_paise
        for platform, listing_id in CHIPS.items()
    }
    assert totals["Toing"] == 4_800
    assert min(totals, key=totals.__getitem__) == "Toing"
