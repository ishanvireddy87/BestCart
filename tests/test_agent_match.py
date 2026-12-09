"""Tests for cross-platform matching: vetoes, anchoring, availability and thresholds."""

import pytest

from bestcart.agent.match import compatible, coverage, match_line, overlap, words
from bestcart.agent.state import BasketLine
from bestcart.matching.attributes import Attributes
from bestcart.matching.embed import HashingEmbedder
from bestcart.models import Listing

EMBEDDER = HashingEmbedder()
LAYS = Attributes(brand="lays", quantity=52, unit="g")


def listing(
    platform: str, listing_id: str, name: str, size: str, *, available: bool = True
) -> Listing:
    return Listing(
        platform=platform,
        listing_id=listing_id,
        name=name,
        size_label=size,
        unit_price_paise=5000,
        available=available,
        synthetic=True,
    )


def candidates(*, swiggy_52_available: bool = True) -> dict[str, list[Listing]]:
    return {
        "Swiggy": [
            listing("Swiggy", "sw-1", "Lay's Classic Chips", "52 g", available=swiggy_52_available),
            listing("Swiggy", "sw-2", "Lay's Classic Chips", "100 g"),
        ],
        "Zepto": [
            listing("Zepto", "zp-1", "Lays Classic Chips", "52 g"),
            listing("Zepto", "zp-2", "Lays Classic Chips", "100 g"),
        ],
        "Zomato": [listing("Zomato", "zm-1", "Kurkure Masala Munch", "90 g")],
    }


def test_compatible_applies_the_brand_size_and_pack_rules() -> None:
    assert compatible(LAYS, LAYS, strict_brand=False)
    assert compatible(LAYS, LAYS, strict_brand=True)
    other_brand = LAYS.model_copy(update={"brand": "kurkure"})
    assert not compatible(LAYS, other_brand, strict_brand=False)
    unknown_brand = LAYS.model_copy(update={"brand": None})
    assert compatible(LAYS, unknown_brand, strict_brand=False)
    assert not compatible(LAYS, unknown_brand, strict_brand=True)
    assert compatible(Attributes(), other_brand, strict_brand=True)
    assert not compatible(LAYS, LAYS.model_copy(update={"quantity": 100}), strict_brand=False)
    assert not compatible(LAYS, LAYS.model_copy(update={"unit": "ml"}), strict_brand=False)
    assert compatible(Attributes(brand="lays"), LAYS, strict_brand=False)
    assert not compatible(LAYS, LAYS.model_copy(update={"pack_count": 2}), strict_brand=False)


def test_the_best_listing_anchors_and_other_platforms_align_to_it() -> None:
    line = BasketLine(name="Lay's Classic Chips", size_label="52 g")
    match = match_line(line, candidates(), EMBEDDER)
    assert match.anchor_platform == "Swiggy"
    assert match.listings["Swiggy"].listing_id == "sw-1"
    assert match.listings["Zepto"].listing_id == "zp-1"
    assert match.listings["Zomato"] is None
    assert match.scores["Swiggy"] == pytest.approx(1.0)
    assert set(match.listings) == {"Swiggy", "Zepto", "Zomato"}


def test_without_a_size_the_choice_is_deterministic() -> None:
    line = BasketLine(name="Lay's Classic Chips")
    first = match_line(line, candidates(), EMBEDDER)
    assert first.anchor_platform is not None
    assert first == match_line(line, candidates(), EMBEDDER)


def test_unavailable_listings_are_never_matched() -> None:
    line = BasketLine(name="Lay's Classic Chips", size_label="52 g")
    match = match_line(line, candidates(swiggy_52_available=False), EMBEDDER)
    assert match.anchor_platform == "Zepto"
    assert match.listings["Swiggy"] is None  # only its 100 g listing is left


def test_an_unrelated_request_matches_nothing() -> None:
    match = match_line(BasketLine(name="Completely unrelated gadget"), candidates(), EMBEDDER)
    assert match.anchor_platform is None
    assert match.scores == {}
    assert set(match.listings) == {"Swiggy", "Zepto", "Zomato"}
    assert all(found is None for found in match.listings.values())


def test_a_strict_threshold_rejects_even_a_good_match() -> None:
    line = BasketLine(name="Lay's Classic Chips", size_label="52 g")
    assert match_line(line, candidates(), EMBEDDER, min_score=1.5).anchor_platform is None


def test_a_platform_without_candidates_gets_none() -> None:
    pool = {"Swiggy": candidates()["Swiggy"], "Zomato": []}
    line = BasketLine(name="Lay's Classic Chips", size_label="52 g")
    match = match_line(line, pool, EMBEDDER)
    assert match.anchor_platform == "Swiggy"
    assert match.listings["Zomato"] is None


def test_words_coverage_and_overlap_ignore_punctuation_digits_and_plurals() -> None:
    assert words("Lay's Chips") == words("Lays chip")
    assert words("Coca-Cola 750 ml") == frozenset({"coca", "cola", "ml"})
    assert coverage("Amul Milk", "Amul Vanilla Ice Cream") == 0.5
    assert coverage("Maggi Noodles", "Maggi Masala Noodles 70 g") == 1.0
    assert coverage("!!!", "anything") == 1.0
    assert overlap("Maggi Noodles", "Maggi 2-Minute Masala Noodles") == 1.0
    assert overlap("Amul Taaza Toned Milk", "Amul Vanilla Ice Cream") == 0.25
    assert overlap("!!!", "anything") == 1.0


def test_a_same_brand_listing_of_a_different_product_is_not_a_match() -> None:
    pool = {"Swiggy": [listing("Swiggy", "sw-9", "Amul Vanilla Ice Cream", "1 L")]}
    match = match_line(BasketLine(name="Amul Milk"), pool, EMBEDDER, min_score=0.3)
    assert match.anchor_platform is None
    assert match.listings["Swiggy"] is None


def test_other_platforms_cannot_align_to_a_different_product_of_the_same_brand() -> None:
    pool = {
        "Swiggy": [listing("Swiggy", "sw-9", "Amul Vanilla Ice Cream", "1 L")],
        "Zepto": [listing("Zepto", "zp-9", "Amul Taaza Toned Milk", "1 L")],
    }
    match = match_line(BasketLine(name="Amul Milk"), pool, EMBEDDER, min_score=0.3)
    assert match.anchor_platform == "Zepto"
    assert match.listings["Zepto"].listing_id == "zp-9"
    assert match.listings["Swiggy"] is None
