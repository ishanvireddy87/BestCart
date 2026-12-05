"""Tests for the labeled pair dataset: coverage, correctness, no leakage, freshness."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from bestcart.matching.pairs import (
    Pair,
    ProductsFile,
    build_pairs,
    load_catalog,
    load_pairs,
    load_products,
    main,
    summarize,
)
from bestcart.models import Listing


@pytest.fixture(scope="module")
def catalog() -> dict[str, Listing]:
    return load_catalog()


@pytest.fixture(scope="module")
def products() -> ProductsFile:
    return load_products()


@pytest.fixture(scope="module")
def pairs(products: ProductsFile, catalog: dict[str, Listing]) -> list[Pair]:
    return build_pairs(products, catalog)


def raw(products: ProductsFile) -> dict:
    return products.model_dump(mode="json")


def test_labels_cover_every_listing_exactly_once(
    products: ProductsFile, catalog: dict[str, Listing]
) -> None:
    ids = [lid for label in products.products.values() for lid in label.listings]
    assert len(ids) == len(set(ids))
    assert set(ids) == set(catalog)


def test_a_product_has_at_most_one_listing_per_platform(
    products: ProductsFile, catalog: dict[str, Listing]
) -> None:
    for label in products.products.values():
        platforms = [catalog[lid].platform for lid in label.listings]
        assert len(platforms) == len(set(platforms))


def test_dataset_is_big_enough_and_balanced(pairs: list[Pair]) -> None:
    counts = summarize(pairs)
    assert counts["total"] >= 300
    assert counts["train/positive"] + counts["test/positive"] == 100
    assert counts["train/hard_negative"] + counts["test/hard_negative"] >= 150
    assert counts["train/easy_negative"] == 70
    assert counts["test/easy_negative"] == 40


def test_labels_follow_the_ground_truth(products: ProductsFile, pairs: list[Pair]) -> None:
    product_of = {lid: name for name, p in products.products.items() for lid in p.listings}
    family_of = {lid: p.family for p in products.products.values() for lid in p.listings}
    for pair in pairs:
        same_product = product_of[pair.left_id] == product_of[pair.right_id]
        same_family = family_of[pair.left_id] == family_of[pair.right_id]
        assert same_product == (pair.label == 1)
        assert pair.left_platform != pair.right_platform
        assert same_family == (pair.kind != "easy_negative")


def test_no_listing_or_product_appears_on_both_sides_of_the_split(
    products: ProductsFile, pairs: list[Pair]
) -> None:
    ids = {
        split: {x for pair in pairs if pair.split == split for x in (pair.left_id, pair.right_id)}
        for split in ("train", "test")
    }
    assert ids["train"] and ids["test"]
    assert ids["train"].isdisjoint(ids["test"])
    families = {
        split: {p.family for p in products.products.values() if p.split == split}
        for split in ("train", "test")
    }
    assert families["train"].isdisjoint(families["test"])


def test_pair_text_matches_the_catalog(pairs: list[Pair], catalog: dict[str, Listing]) -> None:
    assert all(pair.synthetic for pair in pairs)
    for pair in pairs:
        assert pair.left_name == catalog[pair.left_id].name
        assert pair.right_size == catalog[pair.right_id].size_label


def test_the_committed_file_is_current(pairs: list[Pair]) -> None:
    assert load_pairs() == pairs


def test_uncovered_listing_is_rejected(products: ProductsFile, catalog: dict[str, Listing]) -> None:
    smaller = dict(catalog)
    smaller["extra-1"] = next(iter(catalog.values())).model_copy(update={"listing_id": "extra-1"})
    with pytest.raises(ValueError, match="not covered"):
        build_pairs(products, smaller)


def test_unknown_listing_is_rejected(products: ProductsFile, catalog: dict[str, Listing]) -> None:
    data = raw(products)
    data["products"]["coca-cola-750ml"]["listings"].append("ghost-1")
    with pytest.raises(ValueError, match="unknown"):
        build_pairs(ProductsFile.model_validate(data), catalog)


def test_duplicate_listing_is_rejected(products: ProductsFile) -> None:
    data = raw(products)
    data["products"]["coca-cola-750ml"]["listings"].append("swg-001")
    with pytest.raises(ValidationError, match="two products"):
        ProductsFile.model_validate(data)


def test_a_family_cannot_span_both_splits(products: ProductsFile) -> None:
    data = raw(products)
    data["products"]["amul-vanilla-1l"]["split"] = "test"
    with pytest.raises(ValidationError, match="spans both splits"):
        ProductsFile.model_validate(data)


def test_ground_truth_must_be_marked_synthetic(products: ProductsFile) -> None:
    data = raw(products)
    data["synthetic"] = False
    with pytest.raises(ValidationError):
        ProductsFile.model_validate(data)


def test_main_writes_the_file_and_prints_counts(
    tmp_path: Path, pairs: list[Pair], capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "pairs.jsonl"
    counts = main(out)
    assert counts["total"] == len(pairs)
    assert len(out.read_text(encoding="utf-8").splitlines()) == len(pairs)
    assert "total:" in capsys.readouterr().out
