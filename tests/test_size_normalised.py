"""Sizes written differently but equal in value must score as equal."""

from bestcart.matching.attributes import Attributes
from bestcart.matching.baseline import string_score
from bestcart.matching.pairs import make_pair
from bestcart.matching.sizenorm import normalised_tokens, string_size_score
from bestcart.models import Listing


def item(platform: str, name: str, size: str | None) -> Listing:
    return Listing(
        platform=platform,
        listing_id=f"{platform}-1",
        name=name,
        size_label=size,
        unit_price_paise=100,
        synthetic=True,
    )


def pair(left: Listing, right: Listing):
    return make_pair("positive", "train", left, right)


def test_litres_and_millilitres_agree() -> None:
    same = pair(item("A", "Amul Taaza Milk", "1000 ml"), item("B", "Amul Taaza Milk", "1 L"))
    assert string_size_score(same) == 1.0
    assert string_score(same) < string_size_score(same)


def test_a_size_inside_the_name_still_matches_a_size_label() -> None:
    left = item("A", "Lays Classic Chips (52 g)", None)
    right = item("B", "Lays Classic Chips", "52 g")
    assert string_size_score(pair(left, right)) == 1.0


def test_different_sizes_score_lower_than_equal_sizes() -> None:
    equal = pair(item("A", "Amul Taaza Milk", "1000 ml"), item("B", "Amul Taaza Milk", "1 L"))
    different = pair(item("A", "Amul Taaza Milk", "500 ml"), item("B", "Amul Taaza Milk", "1 L"))
    assert string_size_score(equal) > string_size_score(different)


def test_without_sizes_it_matches_the_plain_score() -> None:
    left = item("A", "Coca Cola Soft Drink", None)
    right = item("B", "Coca-Cola Soft Drink", None)
    plain = pair(left, right)
    assert string_size_score(plain) == string_score(plain)


def test_a_pack_count_becomes_part_of_the_size(monkeypatch) -> None:
    fake = Attributes(quantity=70, unit="g", pack_count=3)
    monkeypatch.setattr(
        "bestcart.matching.sizenorm.extract_attributes", lambda name, size=None: fake
    )
    assert {"70g", "x3"} <= normalised_tokens("Maggi Noodles", "70 g")
