"""The synthetic catalog: validation, loading, generation and queries."""

import json
import re
from collections import Counter

import pytest
from pydantic import ValidationError

from bestcart.catalog import generate
from bestcart.catalog.generate import build_catalog, slug, write_catalog
from bestcart.catalog.models import Catalog, CatalogListing, Product, Section
from bestcart.catalog.queries import (
    available_listings,
    cheapest,
    find_product,
    unavailable_listings,
)
from bestcart.catalog.store import CatalogError, load_catalog


def make_listing(platform: str, price: int, available: bool = True, product: str = "p1"):
    return CatalogListing(
        platform=platform,
        listing_id=f"{product}-{platform}",
        price_paise=price,
        available=available,
    )


def make_product(product_id: str = "p1", section: str = "s1", listings=None) -> Product:
    chosen = listings or (
        make_listing("A", 100, product=product_id),
        make_listing("B", 120, product=product_id),
    )
    return Product(
        id=product_id,
        name=product_id.upper(),
        brand="Brand",
        size_label="1 kg",
        section=section,
        listings=tuple(chosen),
    )


def make_catalog(**changes) -> Catalog:
    fields = {
        "synthetic": True,
        "note": "test data",
        "seed": 1,
        "platforms": ("A", "B"),
        "sections": (Section(id="s1", name="One"),),
        "products": (make_product(),),
    }
    return Catalog(**{**fields, **changes})


def test_a_well_formed_catalog_is_accepted() -> None:
    assert make_catalog().products[0].id == "p1"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"products": (make_product("p1"), make_product("p1"))}, "duplicate product ids"),
        (
            {"sections": (Section(id="s1", name="One"), Section(id="s1", name="Two"))},
            "duplicate section ids",
        ),
        ({"products": (make_product(section="nope"),)}, "unknown section"),
        (
            {"products": (make_product(listings=[make_listing("A", 100)]),)},
            "at least two platforms",
        ),
        (
            {
                "products": (
                    make_product(
                        listings=[
                            make_listing("A", 100),
                            CatalogListing(platform="A", listing_id="other", price_paise=110),
                        ]
                    ),
                )
            },
            "duplicate platforms",
        ),
        (
            {"products": (make_product(listings=[make_listing("A", 100), make_listing("Z", 90)]),)},
            "unknown platforms",
        ),
        (
            {"sections": (Section(id="s1", name="One"), Section(id="s2", name="Two"))},
            "sections with no products",
        ),
        (
            {
                "products": (
                    make_product("p1"),
                    make_product(
                        "p2",
                        listings=[
                            make_listing("A", 100, product="p1"),
                            make_listing("B", 100, product="p2"),
                        ],
                    ),
                )
            },
            "duplicate listing ids",
        ),
    ],
)
def test_a_broken_catalog_is_refused(changes: dict, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        make_catalog(**changes)


def test_loading_reports_every_problem_as_a_catalog_error(tmp_path) -> None:
    with pytest.raises(CatalogError, match="cannot read"):
        load_catalog(tmp_path / "missing.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{nope", encoding="utf-8")
    with pytest.raises(CatalogError, match="not valid JSON"):
        load_catalog(broken)
    unlabelled = tmp_path / "unlabelled.json"
    unlabelled.write_text(json.dumps({"synthetic": False}), encoding="utf-8")
    with pytest.raises(CatalogError, match="invalid catalog"):
        load_catalog(unlabelled)


def test_a_catalog_file_round_trips(tmp_path) -> None:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(make_catalog().model_dump(mode="json")), encoding="utf-8")
    assert load_catalog(path) == make_catalog()


def test_queries_rank_what_can_be_bought_and_set_aside_what_cannot() -> None:
    product = make_product(
        listings=[
            make_listing("C", 100),
            make_listing("B", 100),
            make_listing("A", 150),
            make_listing("Z", 90, available=False),
            make_listing("Y", 80, available=False),
        ]
    )
    assert [item.platform for item in available_listings(product)] == ["B", "C", "A"]
    assert [item.platform for item in unavailable_listings(product)] == ["Y", "Z"]
    best = cheapest(product)
    assert best is not None and best.platform == "B"


def test_nothing_is_cheapest_when_nothing_can_be_bought() -> None:
    product = make_product(
        listings=[make_listing("A", 100, available=False), make_listing("B", 90, available=False)]
    )
    assert cheapest(product) is None


def test_find_product_by_id() -> None:
    catalog = make_catalog()
    assert find_product(catalog, "p1") is catalog.products[0]
    assert find_product(catalog, "nope") is None


def test_slugs_are_lowercase_words_joined_by_dashes() -> None:
    assert slug("Lay's Classic Salted 52 g") == "lays-classic-salted-52-g"
    assert slug("Cadbury Dairy Milk Fruit & Nut 40 g") == "cadbury-dairy-milk-fruit-nut-40-g"


def test_generation_is_repeatable_and_depends_on_the_seed() -> None:
    assert build_catalog() == build_catalog()
    assert build_catalog(1) != build_catalog(2)


def test_the_committed_catalog_is_what_the_generator_makes() -> None:
    assert load_catalog() == build_catalog(), (
        "regenerate with: python -c "
        '"from bestcart.catalog.generate import write_catalog; write_catalog()"'
    )


def test_the_catalog_is_big_varied_and_priced_in_whole_numbers() -> None:
    catalog = build_catalog()
    assert len(catalog.products) >= 50
    assert len(catalog.sections) >= 8
    assert all(re.fullmatch(r"[a-z0-9-]+", product.id) for product in catalog.products)
    items = [item for product in catalog.products for item in product.listings]
    assert all(type(item.price_paise) is int and item.price_paise >= 100 for item in items)
    sizes = {len(product.listings) for product in catalog.products}
    assert min(sizes) >= 2 and min(sizes) < len(catalog.platforms) == max(sizes)
    assert any(not item.available for item in items)
    stocked = Counter(item.platform for item in items)
    assert set(stocked) == set(catalog.platforms)
    assert min(stocked.values()) >= 20


def test_prices_differ_between_platforms_for_some_products() -> None:
    catalog = build_catalog()
    assert any(len({item.price_paise for item in p.listings}) > 1 for p in catalog.products)


def test_every_product_is_stocked_by_at_least_two_platforms(monkeypatch) -> None:
    monkeypatch.setattr(generate, "STOCK_PERCENT", dict.fromkeys(generate.PLATFORMS, 0))
    catalog = build_catalog()
    assert {len(product.listings) for product in catalog.products} == {2}


def test_write_catalog_creates_the_folder_and_the_file(tmp_path) -> None:
    target = tmp_path / "nested" / "catalog.json"
    write_catalog(target)
    assert target.read_text(encoding="utf-8").endswith("\n")
    assert load_catalog(target) == build_catalog()
