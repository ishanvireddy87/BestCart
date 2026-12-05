"""Tests for brand, size and pack-count extraction."""

import pytest

from bestcart.adapters import load_adapters
from bestcart.matching.attributes import Attributes, extract_attributes
from bestcart.models import Listing

CASES = [
    ("Willy Wonka Nerds Ice Cream Tub", "100 ml", "wonka", 100, "ml", 1),
    ("Wonka Nerds Gelato 100ml", None, "wonka", 100, "ml", 1),
    ("Amul Real Vanilla Ice Cream 1000ml Tub", None, "amul", 1000, "ml", 1),
    ("Amul Vanilla Ice Cream 1 Ltr", None, "amul", 1000, "ml", 1),
    ("Amul Vanilla Ice Cream Tub", "1 L", "amul", 1000, "ml", 1),
    ("Lay's Chips - Magic Masala (52 gm)", None, "lays", 52, "g", 1),
    ("Coca Cola Soft Drink (750 ml)", None, "coca cola", 750, "ml", 1),
    ("Coca-Cola Soft Drink", "750 ml", "coca cola", 750, "ml", 1),
    ("Maggi 2-Minute Masala Noodles (Pack of 4)", "280 g", "maggi", 280, "g", 4),
    ("Maggi Masala Noodles 4 Pack 280 g", None, "maggi", 280, "g", 4),
    ("Maggi Masala Noodles Family Pack 560gm", None, "maggi", 560, "g", 1),
    ("Kwality Wall's Cornetto Double Chocolate", "120 ml", "kwality walls", 120, "ml", 1),
    ("Real Fruit Power Mixed Fruit Juice", "1 L", "real fruit power", 1000, "ml", 1),
    ("Paneer Tikka Roll", None, None, None, None, 1),
    ("Basmati Rice 1.5 kg", None, None, 1500, "g", 1),
    ("Mineral Water 0.5 Litre", None, None, 500, "ml", 1),
]

NO_SIZE = {"swg-011", "swg-012", "swg-013", "zmt-1011", "zmt-1012"}
NO_BRAND = {"swg-011", "swg-012", "swg-013", "zmt-1011", "zmt-1012", "zmt-1013", "tng-011"}
WONKA_IDS = {"swg-001", "zmt-1001", "zpt-a01", "imt-501", "tng-001"}


def all_listings() -> dict[str, Listing]:
    return {
        listing.listing_id: listing
        for adapter in load_adapters().values()
        for listing in adapter.search("", limit=1000)
    }


def attrs(listing: Listing) -> Attributes:
    return extract_attributes(listing.name, listing.size_label)


@pytest.mark.parametrize(("name", "size_label", "brand", "quantity", "unit", "pack"), CASES)
def test_extracts_brand_size_and_pack_count(
    name: str,
    size_label: str | None,
    brand: str | None,
    quantity: int | None,
    unit: str | None,
    pack: int,
) -> None:
    expected = Attributes(brand=brand, quantity=quantity, unit=unit, pack_count=pack)
    assert extract_attributes(name, size_label) == expected


def test_a_size_is_found_for_every_listing_except_restaurant_dishes() -> None:
    missing = {lid for lid, listing in all_listings().items() if attrs(listing).quantity is None}
    assert missing == NO_SIZE


def test_a_brand_is_found_for_every_packaged_product() -> None:
    missing = {lid for lid, listing in all_listings().items() if attrs(listing).brand is None}
    assert missing == NO_BRAND


def test_the_same_product_gets_identical_attributes_on_every_platform() -> None:
    listings = all_listings()
    assert len({attrs(listings[lid]) for lid in WONKA_IDS}) == 1


def test_look_alikes_in_size_or_pack_are_told_apart() -> None:
    listings = all_listings()
    assert attrs(listings["swg-002"]) != attrs(listings["swg-003"])  # 1 L vs 500 ml
    assert attrs(listings["swg-008"]) != attrs(listings["swg-009"])  # single vs pack of 4
