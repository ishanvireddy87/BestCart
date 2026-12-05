"""Tests for Listing and OrderLine."""

import pytest
from pydantic import ValidationError

from bestcart.models import Listing, OrderLine

VALID: dict[str, object] = {
    "platform": "Zepto",
    "listing_id": "zpt-1",
    "name": "Nerds Gelato",
    "unit_price_paise": 24_900,
}


def test_listing_defaults() -> None:
    listing = Listing(**VALID)
    assert listing.available is True
    assert listing.synthetic is False
    assert listing.size_label is None
    assert listing.store is None


@pytest.mark.parametrize(
    "overrides",
    [{"platform": ""}, {"listing_id": ""}, {"name": ""}, {"unit_price_paise": -1}],
)
def test_listing_rejects_invalid_values(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Listing(**{**VALID, **overrides})


def test_listing_converts_to_a_priced_item() -> None:
    item = Listing(**{**VALID, "size_label": "100ml"}).to_item(2)
    assert (item.name, item.size_label, item.quantity) == ("Nerds Gelato", "100ml", 2)
    assert item.line_total_paise == 49_800


def test_order_line_defaults_to_one() -> None:
    assert OrderLine(listing_id="zpt-1").quantity == 1


@pytest.mark.parametrize("kwargs", [{"listing_id": ""}, {"listing_id": "zpt-1", "quantity": 0}])
def test_order_line_rejects_invalid_values(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        OrderLine(**kwargs)
