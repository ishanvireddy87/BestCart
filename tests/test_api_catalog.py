"""The catalog endpoints."""

from fastapi.testclient import TestClient

from bestcart.api import app as api
from bestcart.api import catalog as catalog_api
from bestcart.catalog.models import Catalog, CatalogListing, Product, Section
from bestcart.catalog.store import CatalogError
from bestcart.matching.embed import HashingEmbedder


def listing(platform: str, product: str, price: int, available: bool = True) -> CatalogListing:
    return CatalogListing(
        platform=platform,
        listing_id=f"{product}-{platform}",
        price_paise=price,
        available=available,
    )


def product(product_id: str, section: str, listings: list[CatalogListing]) -> Product:
    return Product(
        id=product_id,
        name=product_id.upper(),
        brand="Brand",
        size_label="1 kg",
        section=section,
        listings=tuple(listings),
    )


SMALL = Catalog(
    synthetic=True,
    note="test data",
    seed=1,
    platforms=("A", "B", "C"),
    sections=(Section(id="s1", name="One"), Section(id="s2", name="Two")),
    products=(
        product("p1", "s1", [listing("A", "p1", 100), listing("B", "p1", 120)]),
        product(
            "p2",
            "s1",
            [listing("B", "p2", 100), listing("A", "p2", 100), listing("C", "p2", 90, False)],
        ),
        product("p3", "s2", [listing("A", "p3", 100, False), listing("B", "p3", 100, False)]),
    ),
)


def client_for(catalog: Catalog | None) -> TestClient:
    deps = api.Deps(adapters={}, embedder=HashingEmbedder(), catalog=catalog)
    return TestClient(api.create_app(deps))


def test_the_sections_list_their_products_with_the_cheapest_price() -> None:
    body = client_for(SMALL).get("/catalog").json()
    assert body["synthetic"] is True
    assert body["note"] == "test data"
    assert [section["id"] for section in body["sections"]] == ["s1", "s2"]
    first, second = body["sections"]
    assert [item["id"] for item in first["products"]] == ["p1", "p2"]
    assert first["products"][0] == {
        "id": "p1",
        "name": "P1",
        "brand": "Brand",
        "size_label": "1 kg",
        "section": "s1",
        "from_price_paise": 100,
        "cheapest_platform": "A",
        "available_on": 2,
    }
    assert second["products"][0]["from_price_paise"] is None
    assert second["products"][0]["cheapest_platform"] is None
    assert second["products"][0]["available_on"] == 0


def test_comparing_a_product_ranks_platforms_and_marks_the_cheapest() -> None:
    body = client_for(SMALL).get("/catalog/products/p1/compare").json()
    assert body["product"]["id"] == "p1"
    assert [(p["platform"], p["price_paise"], p["extra_paise"]) for p in body["prices"]] == [
        ("A", 100, 0),
        ("B", 120, 20),
    ]
    assert [p["cheapest"] for p in body["prices"]] == [True, False]
    assert all(p["synthetic"] is True for p in body["prices"])


def test_ties_are_both_cheapest_and_unavailable_platforms_come_last() -> None:
    prices = client_for(SMALL).get("/catalog/products/p2/compare").json()["prices"]
    assert [p["platform"] for p in prices] == ["A", "B", "C"]
    assert [p["cheapest"] for p in prices] == [True, True, False]
    assert [p["available"] for p in prices] == [True, True, False]
    assert prices[2]["extra_paise"] is None


def test_a_product_nobody_can_deliver_still_compares() -> None:
    body = client_for(SMALL).get("/catalog/products/p3/compare").json()
    assert [p["available"] for p in body["prices"]] == [False, False]
    assert body["product"]["from_price_paise"] is None


def test_an_unknown_product_is_not_found() -> None:
    assert client_for(SMALL).get("/catalog/products/nope/compare").status_code == 404


def test_the_committed_catalog_is_served_by_default() -> None:
    client = client_for(None)
    body = client.get("/catalog").json()
    assert body["synthetic"] is True
    assert len(body["sections"]) >= 8
    first = body["sections"][0]["products"][0]["id"]
    assert client.get(f"/catalog/products/{first}/compare").status_code == 200


def test_a_missing_catalog_file_is_a_clear_503(monkeypatch) -> None:
    def broken():
        raise CatalogError("gone")

    monkeypatch.setattr(catalog_api, "load_catalog", broken)
    client = client_for(None)
    for _ in range(2):
        response = client.get("/catalog")
        assert response.status_code == 503
        assert "catalog not available" in response.json()["detail"]
