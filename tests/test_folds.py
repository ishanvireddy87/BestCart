"""Tests for the cross-validation folds: coverage, no leakage, and validation."""

import pytest
from pydantic import ValidationError

from bestcart.matching.folds import Fold, FoldsFile, build_folds, load_folds
from bestcart.matching.pairs import ProductsFile, load_catalog, load_products
from bestcart.models import Listing


@pytest.fixture(scope="module")
def products() -> ProductsFile:
    return load_products()


@pytest.fixture(scope="module")
def catalog() -> dict[str, Listing]:
    return load_catalog()


@pytest.fixture(scope="module")
def folds(products: ProductsFile, catalog: dict[str, Listing]) -> list[Fold]:
    return build_folds(load_folds(), products, catalog)


def spec(*folds: list[str]) -> dict:
    return {"synthetic": True, "note": "x", "folds": list(folds)}


def test_every_family_is_held_out_exactly_once(products: ProductsFile) -> None:
    held_out = [family for fold in load_folds().folds for family in fold]
    assert len(held_out) == len(set(held_out))
    assert set(held_out) == {label.family for label in products.products.values()}


def test_each_test_set_has_every_kind_of_pair(folds: list[Fold]) -> None:
    assert len(folds) == 3
    for fold in folds:
        assert {pair.kind for pair in fold.test} == {"positive", "hard_negative", "easy_negative"}


def test_no_listing_or_family_is_on_both_sides(folds: list[Fold], products: ProductsFile) -> None:
    family_of = {lid: p.family for p in products.products.values() for lid in p.listings}
    for fold in folds:
        test_ids = {lid for pair in fold.test for lid in (pair.left_id, pair.right_id)}
        train_ids = {lid for pair in fold.train for lid in (pair.left_id, pair.right_id)}
        assert test_ids.isdisjoint(train_ids)
        assert {family_of[lid] for lid in test_ids} <= set(fold.families)
        assert not {family_of[lid] for lid in train_ids} & set(fold.families)


def test_the_split_field_marks_each_side(folds: list[Fold]) -> None:
    for fold in folds:
        assert {pair.split for pair in fold.test} == {"test"}
        assert {pair.split for pair in fold.train} == {"train"}


def test_every_positive_and_hard_negative_lands_on_exactly_one_side(folds: list[Fold]) -> None:
    for kind in ("positive", "hard_negative"):
        totals = {sum(pair.kind == kind for pair in (*fold.train, *fold.test)) for fold in folds}
        assert len(totals) == 1  # the same total in every fold
    assert sum(pair.kind == "positive" for fold in folds for pair in fold.test) == 100
    assert sum(pair.kind == "hard_negative" for fold in folds for pair in fold.test) >= 150


def test_labels_follow_kinds_and_pairs_cross_platforms(folds: list[Fold]) -> None:
    for fold in folds:
        pairs = (*fold.train, *fold.test)
        assert len({pair.pair_id for pair in pairs}) == len(pairs)
        for pair in pairs:
            assert pair.label == int(pair.kind == "positive")
            assert pair.left_platform != pair.right_platform


def test_the_committed_folds_file_is_synthetic() -> None:
    assert "SYNTHETIC" in load_folds().note


def test_a_family_cannot_be_in_two_folds() -> None:
    with pytest.raises(ValidationError, match="two folds"):
        FoldsFile.model_validate(spec(["a"], ["a", "b"]))


def test_a_fold_cannot_be_empty() -> None:
    with pytest.raises(ValidationError, match="no families"):
        FoldsFile.model_validate(spec(["a"], []))


def test_at_least_two_folds_are_needed() -> None:
    with pytest.raises(ValidationError):
        FoldsFile.model_validate(spec(["a", "b"]))


def test_folds_must_be_marked_synthetic() -> None:
    with pytest.raises(ValidationError):
        FoldsFile.model_validate({**spec(["a"], ["b"]), "synthetic": False})


def test_folds_must_cover_exactly_the_product_families(
    products: ProductsFile, catalog: dict[str, Listing]
) -> None:
    with pytest.raises(ValueError, match="disagree on families"):
        build_folds(FoldsFile.model_validate(spec(["ice-cream"], ["milk"])), products, catalog)


def test_products_and_catalog_must_agree(
    products: ProductsFile, catalog: dict[str, Listing]
) -> None:
    smaller = {lid: item for lid, item in catalog.items() if lid != "swg-001"}
    with pytest.raises(ValueError, match="catalog"):
        build_folds(load_folds(), products, smaller)
