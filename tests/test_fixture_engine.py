"""Tests for the fixture engine, using small throwaway fixture files."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from bestcart.adapters.base import ListingNotFound, ListingUnavailable
from bestcart.adapters.fixture import FixtureAdapter, FixtureError, load_fixture
from bestcart.models import Cart, OrderLine
from bestcart.pricing import landed_cost


class DemoAdapter(FixtureAdapter):
    name = "Demo"


def fixture_data() -> dict[str, Any]:
    return {
        "synthetic": True,
        "note": "Hand-written test data.",
        "platform": "Demo",
        "listings": [
            {
                "listing_id": "d-1",
                "name": "Wonka Nerds Gelato",
                "size_label": "100ml",
                "unit_price_paise": 24_900,
                "store": "Creamstone",
            },
            {
                "listing_id": "d-2",
                "name": "Classic Vanilla Tub",
                "size_label": "500ml",
                "unit_price_paise": 39_900,
                "store": "Creamstone",
            },
            {
                "listing_id": "d-3",
                "name": "Mango Sorbet",
                "unit_price_paise": 18_900,
                "store": "Frost & Co",
                "available": False,
            },
        ],
        "fees": [
            {"kind": "delivery", "amount_paise": 4_900, "free_above_paise": 29_900},
            {"kind": "platform", "amount_paise": 500},
        ],
        "offers": [{"code": "SAVE50", "kind": "coupon", "flat_paise": 5_000}],
    }


def write(tmp_path: Path, data: object, name: str = "demo.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def adapter(tmp_path: Path) -> DemoAdapter:
    write(tmp_path, fixture_data())
    return DemoAdapter(tmp_path)


# --- loading and validating fixture files ---


def test_load_fixture_reads_a_valid_file(tmp_path: Path) -> None:
    data = load_fixture(write(tmp_path, fixture_data()))
    assert data.platform == "Demo"
    assert [listing.listing_id for listing in data.listings] == ["d-1", "d-2", "d-3"]
    assert len(data.fees) == 2
    assert [offer.code for offer in data.offers] == ["SAVE50"]


def test_fixture_without_the_synthetic_label_is_rejected(tmp_path: Path) -> None:
    data = fixture_data()
    del data["synthetic"]
    with pytest.raises(FixtureError, match="synthetic"):
        load_fixture(write(tmp_path, data))


@pytest.mark.parametrize("value", [False, "true", 1])
def test_fixture_must_say_synthetic_is_exactly_true(tmp_path: Path, value: object) -> None:
    data = fixture_data()
    data["synthetic"] = value
    with pytest.raises(FixtureError, match="synthetic"):
        load_fixture(write(tmp_path, data))


def test_fixture_must_be_a_json_object(tmp_path: Path) -> None:
    with pytest.raises(FixtureError, match="synthetic"):
        load_fixture(write(tmp_path, [1, 2]))


def test_fixture_without_a_note_is_rejected(tmp_path: Path) -> None:
    data = fixture_data()
    del data["note"]
    with pytest.raises(FixtureError, match="note"):
        load_fixture(write(tmp_path, data))


def test_fixture_with_no_listings_is_rejected(tmp_path: Path) -> None:
    data = fixture_data()
    data["listings"] = []
    with pytest.raises(FixtureError):
        load_fixture(write(tmp_path, data))


def test_fixture_with_duplicate_listing_ids_is_rejected(tmp_path: Path) -> None:
    data = fixture_data()
    data["listings"] = [data["listings"][0], data["listings"][0]]
    with pytest.raises(FixtureError, match="duplicate"):
        load_fixture(write(tmp_path, data))


def test_fixture_with_unknown_fields_is_rejected(tmp_path: Path) -> None:
    data = fixture_data()
    data["surprise"] = 1
    with pytest.raises(FixtureError):
        load_fixture(write(tmp_path, data))


def test_fixture_with_invalid_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "demo.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(FixtureError, match="valid JSON"):
        load_fixture(path)


def test_missing_fixture_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(FixtureError, match="cannot read"):
        load_fixture(tmp_path / "nope.json")


# --- the adapter built on the engine ---


def test_adapter_is_synthetic_and_loads_its_fixture_by_name(adapter: DemoAdapter) -> None:
    assert adapter.synthetic is True
    assert adapter.name == "Demo"


def test_adapter_rejects_a_fixture_for_another_platform(tmp_path: Path) -> None:
    data = fixture_data()
    data["platform"] = "Other"
    write(tmp_path, data)
    with pytest.raises(FixtureError, match="Other"):
        DemoAdapter(tmp_path)


def test_adapter_uses_the_repository_fixture_folder_by_default() -> None:
    with pytest.raises(FixtureError):
        DemoAdapter()  # there is no demo.json in data/fixtures


def test_blank_search_browses_in_listing_id_order(adapter: DemoAdapter) -> None:
    assert [listing.listing_id for listing in adapter.search("")] == ["d-1", "d-2", "d-3"]


def test_search_ranks_by_matched_words_then_listing_id(adapter: DemoAdapter) -> None:
    assert adapter.search("wonka nerds")[0].listing_id == "d-1"
    assert [listing.listing_id for listing in adapter.search("creamstone")] == ["d-1", "d-2"]


def test_search_matches_store_names(adapter: DemoAdapter) -> None:
    assert [listing.listing_id for listing in adapter.search("frost")] == ["d-3"]


def test_search_respects_the_limit(adapter: DemoAdapter) -> None:
    assert len(adapter.search("", limit=2)) == 2


def test_search_with_no_match_returns_nothing(adapter: DemoAdapter) -> None:
    assert adapter.search("zzzz") == []


def test_search_rejects_a_non_positive_limit(adapter: DemoAdapter) -> None:
    with pytest.raises(ValueError):
        adapter.search("nerds", limit=0)


def test_search_results_are_labeled_with_platform_and_synthetic(adapter: DemoAdapter) -> None:
    listings = adapter.search("")
    assert all(listing.platform == "Demo" and listing.synthetic for listing in listings)


def test_get_quote_prices_the_lines_with_fees_and_offers(adapter: DemoAdapter) -> None:
    lines = [OrderLine(listing_id="d-1", quantity=2), OrderLine(listing_id="d-2")]
    quote = adapter.get_quote(lines)
    assert quote.platform == "Demo"
    assert quote.synthetic is True
    assert [(item.name, item.quantity) for item in quote.items] == [
        ("Wonka Nerds Gelato", 2),
        ("Classic Vanilla Tub", 1),
    ]
    assert [fee.kind.value for fee in quote.fees] == ["delivery", "platform"]
    assert [offer.code for offer in quote.offers] == ["SAVE50"]
    result = landed_cost(quote, Cart(as_of=date(2026, 12, 3)))
    assert result.items_subtotal_paise == 89_700
    assert result.total_paise == 85_200  # delivery free above 299, + 5 platform fee, - 50 coupon


def test_get_quote_rejects_an_empty_order(adapter: DemoAdapter) -> None:
    with pytest.raises(ValueError):
        adapter.get_quote([])


def test_get_quote_rejects_an_unknown_listing(adapter: DemoAdapter) -> None:
    with pytest.raises(ListingNotFound):
        adapter.get_quote([OrderLine(listing_id="nope")])


def test_get_quote_rejects_an_unavailable_listing(adapter: DemoAdapter) -> None:
    with pytest.raises(ListingUnavailable):
        adapter.get_quote([OrderLine(listing_id="d-3")])


def test_get_offers_returns_the_fixture_offers(adapter: DemoAdapter) -> None:
    assert [offer.code for offer in adapter.get_offers()] == ["SAVE50"]
