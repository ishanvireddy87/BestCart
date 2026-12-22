"""The saved list and the checkout check, through the HTTP API."""

from datetime import date

from fastapi.testclient import TestClient

from accounts_helpers import Clock, sign_up
from bestcart.api import app as api
from bestcart.api.shopping import TermsSource, load_terms
from bestcart.catalog.models import Catalog, CatalogListing, Product, Section
from bestcart.catalog.queries import cheapest
from bestcart.catalog.store import load_catalog
from bestcart.checkout.estimate import PlatformTerms
from bestcart.db import lists as lists_module
from bestcart.db.lists import ListStore
from bestcart.db.store import HistoryStore
from bestcart.db.users import AccountStore
from bestcart.matching.embed import HashingEmbedder
from bestcart.models import Fee, FeeKind, Offer, OfferKind
from bestcart.money import format_inr
from db_helpers import migrate

ALERT = "Add items from the same platform"


def stock(platform: str, product: str, price: int, available: bool = True) -> CatalogListing:
    return CatalogListing(
        platform=platform,
        listing_id=f"{product}-{platform}",
        price_paise=price,
        available=available,
    )


def make_product(product_id: str, name: str, size: str, listings: list[CatalogListing]) -> Product:
    return Product(
        id=product_id,
        name=name,
        brand="Brand",
        size_label=size,
        section="s1",
        listings=tuple(listings),
    )


SMALL = Catalog(
    synthetic=True,
    note="test data",
    seed=1,
    platforms=("A", "B", "C"),
    sections=(Section(id="s1", name="One"),),
    products=(
        make_product(
            "p1",
            "Chips",
            "52 g",
            [stock("A", "p1", 2000), stock("B", "p1", 2200), stock("C", "p1", 2100)],
        ),
        make_product(
            "p2",
            "Cola",
            "750 ml",
            [stock("A", "p2", 3800), stock("B", "p2", 3600), stock("C", "p2", 3700, False)],
        ),
    ),
)
HDFC20 = Offer(
    code="HDFC20",
    kind=OfferKind.BANK,
    percent_bps=2000,
    max_discount_paise=1500,
    bank="hdfc",
)
TERMS = {
    "A": PlatformTerms(
        fees=(
            Fee(kind=FeeKind.DELIVERY, amount_paise=3000, free_above_paise=10000),
            Fee(kind=FeeKind.PLATFORM, amount_paise=500),
        ),
        offers=(HDFC20,),
    ),
    "B": PlatformTerms(fees=(Fee(kind=FeeKind.DELIVERY, amount_paise=2500),)),
    "C": PlatformTerms(),
}
ADD = {"product_id": "p1", "platform": "A", "quantity": 2}
SETTINGS = {
    "display_name": "Asha",
    "theme": "system",
    "bank": "hdfc",
    "memberships": [],
    "first_order": False,
}


def build_client(
    url: str,
    catalog: Catalog | None = SMALL,
    terms: dict | None = TERMS,
    with_accounts: bool = True,
    with_lists: bool = True,
) -> TestClient:
    clock = Clock()
    deps = api.Deps(
        adapters={},
        embedder=HashingEmbedder(),
        today=lambda: date(2026, 12, 9),
        store=HistoryStore(url, now=clock),
        accounts=AccountStore(url, now=clock) if with_accounts else None,
        lists=ListStore(url, now=clock) if with_lists else None,
        catalog=catalog,
        terms=terms,
    )
    return TestClient(api.create_app(deps))


def signed_in(tmp_path, **kwargs) -> TestClient:
    client = build_client(migrate(tmp_path), **kwargs)
    assert sign_up(client).status_code == 201
    return client


# ---------- who may use the list ----------


def test_guests_cannot_use_the_list(tmp_path) -> None:
    client = build_client(migrate(tmp_path))
    assert client.get("/list").status_code == 401
    assert client.get("/list/checkout").status_code == 401
    assert client.post("/list/items", json=ADD).status_code == 401
    assert client.patch("/list/items/1", json={"quantity": 2}).status_code == 401
    assert client.delete("/list/items/1").status_code == 401


def test_the_list_needs_accounts_to_be_on(tmp_path) -> None:
    client = build_client(migrate(tmp_path), with_accounts=False)
    response = client.get("/list")
    assert response.status_code == 503
    assert "accounts are not set up" in response.json()["detail"]


def test_the_list_needs_its_migration(tmp_path) -> None:
    client = signed_in(tmp_path, with_lists=False)
    response = client.get("/list")
    assert response.status_code == 503
    assert "list is not set up" in response.json()["detail"]


# ---------- adding and showing ----------


def test_adding_saves_the_app_and_price_and_the_list_shows_it(tmp_path) -> None:
    client = signed_in(tmp_path)
    response = client.post("/list/items", json=ADD)
    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "product_id": "p1",
        "name": "Chips",
        "size_label": "52 g",
        "platform": "A",
        "price_paise": 2000,
        "quantity": 2,
        "line_total_paise": 4000,
        "current_price_paise": 2000,
        "available": True,
    }
    body = client.get("/list").json()
    assert body["items"] == [response.json()]
    assert (body["count"], body["saved_total_paise"], body["synthetic"]) == (2, 4000, True)


def test_adding_the_same_product_again_merges_and_follows_the_newest_app(tmp_path) -> None:
    client = signed_in(tmp_path)
    client.post("/list/items", json=ADD)
    again = client.post("/list/items", json={"product_id": "p1", "platform": " b ", "quantity": 3})
    assert again.status_code == 201
    item = again.json()
    assert (item["platform"], item["price_paise"], item["quantity"]) == ("B", 2200, 5)
    assert len(client.get("/list").json()["items"]) == 1


def test_adding_is_refused_for_bad_requests(tmp_path) -> None:
    client = signed_in(tmp_path)
    assert client.post("/list/items", json={**ADD, "product_id": "nope"}).status_code == 404
    unknown = client.post("/list/items", json={**ADD, "platform": "Z"})
    assert unknown.status_code == 409
    gone = client.post("/list/items", json={"product_id": "p2", "platform": "C"})
    assert gone.status_code == 409
    assert "not available on C" in gone.json()["detail"]
    for quantity in (0, 21):
        assert client.post("/list/items", json={**ADD, "quantity": quantity}).status_code == 422
    assert client.post("/list/items", json={**ADD, "colour": "red"}).status_code == 422
    assert client.post("/list/items", json={"product_id": "p1"}).status_code == 422
    assert client.get("/list").json()["items"] == []


def test_a_full_list_refuses_new_products(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(lists_module, "MAX_ITEMS", 1)
    client = signed_in(tmp_path)
    assert client.post("/list/items", json=ADD).status_code == 201
    full = client.post("/list/items", json={"product_id": "p2", "platform": "A"})
    assert full.status_code == 409
    assert "full" in full.json()["detail"]


# ---------- changing and removing ----------


def test_changing_the_quantity(tmp_path) -> None:
    client = signed_in(tmp_path)
    client.post("/list/items", json=ADD)
    item = client.patch("/list/items/1", json={"quantity": 5}).json()
    assert (item["quantity"], item["line_total_paise"]) == (5, 10000)


def test_moving_an_item_to_another_app_takes_that_apps_price(tmp_path) -> None:
    client = signed_in(tmp_path)
    client.post("/list/items", json=ADD)
    item = client.patch("/list/items/1", json={"platform": "B"}).json()
    assert (item["platform"], item["price_paise"], item["current_price_paise"]) == ("B", 2200, 2200)
    assert item["quantity"] == 2


def test_changes_are_refused_when_they_make_no_sense(tmp_path) -> None:
    client = signed_in(tmp_path)
    client.post("/list/items", json={"product_id": "p2", "platform": "A"})
    nothing = client.patch("/list/items/1", json={})
    assert (nothing.status_code, nothing.json()["detail"]) == (422, "nothing to change")
    assert client.patch("/list/items/1", json={"quantity": 0}).status_code == 422
    assert client.patch("/list/items/99", json={"quantity": 2}).status_code == 404
    assert client.patch("/list/items/1", json={"platform": "C"}).status_code == 409


def test_removing_an_item(tmp_path) -> None:
    client = signed_in(tmp_path)
    client.post("/list/items", json=ADD)
    assert client.delete("/list/items/1").json() == {"status": "removed"}
    assert client.get("/list").json()["items"] == []
    assert client.delete("/list/items/1").status_code == 404


def test_nobody_can_see_or_change_someone_elses_list(tmp_path) -> None:
    client = signed_in(tmp_path)
    client.post("/list/items", json=ADD)
    other = TestClient(client.app)
    assert sign_up(other, email="ben@example.com").status_code == 201
    assert other.get("/list").json()["items"] == []
    assert other.patch("/list/items/1", json={"quantity": 9}).status_code == 404
    assert other.delete("/list/items/1").status_code == 404
    assert client.get("/list").json()["items"][0]["quantity"] == 2


def test_a_product_that_left_the_catalog_is_flagged_and_left_out_of_the_estimate(tmp_path) -> None:
    url = migrate(tmp_path)
    client = build_client(url)
    assert sign_up(client).status_code == 201
    client.post("/list/items", json={"product_id": "p1", "platform": "A"})
    client.post("/list/items", json={"product_id": "p2", "platform": "B"})
    shrunk = SMALL.model_copy(update={"products": tuple(p for p in SMALL.products if p.id != "p1")})
    later = build_client(url, catalog=shrunk)
    later.cookies.update(client.cookies)
    gone = next(i for i in later.get("/list").json()["items"] if i["product_id"] == "p1")
    assert gone["current_price_paise"] is None and gone["available"] is False
    assert later.patch(f"/list/items/{gone['id']}", json={"platform": "B"}).status_code == 409
    checkout = later.get("/list/checkout").json()
    assert "no longer in the catalog" in checkout["warnings"][0]
    assert checkout["list_platforms"] == ["B"] and checkout["same_platform"] is True


# ---------- the checkout check ----------


def fill_mixed(client: TestClient) -> None:
    client.post("/list/items", json=ADD)
    client.post("/list/items", json={"product_id": "p2", "platform": "B"})


def test_an_empty_list_has_nothing_to_estimate(tmp_path) -> None:
    body = signed_in(tmp_path).get("/list/checkout").json()
    assert body["alert"] is None and body["estimates"] == []
    assert body["message"] == "Your list is empty."


def test_items_on_different_apps_raise_the_alert_and_estimate_each_app(tmp_path) -> None:
    client = signed_in(tmp_path)
    fill_mixed(client)
    body = client.get("/list/checkout").json()
    assert body["alert"] == ALERT
    assert (body["same_platform"], body["list_platforms"]) == (False, ["A", "B"])
    assert [(e["platform"], e["total_paise"]) for e in body["estimates"]] == [
        ("B", 10500),
        ("A", 11300),
        ("C", None),
    ]
    assert (body["best_platform"], body["best_total_paise"]) == ("B", 10500)
    assert body["settings"] == {"bank": None, "memberships": [], "first_order": False}
    assert body["synthetic"] is True and body["warnings"] == []
    b, a, c = body["estimates"]
    assert (b["cheapest"], a["cheapest"], a["extra_paise"]) == (True, False, 800)
    assert (a["items_subtotal_paise"], a["fees_total_paise"], a["discounts_total_paise"]) == (
        7800,
        3500,
        0,
    )
    assert a["skipped_offers"] == [{"code": "HDFC20", "reason": "requires a hdfc card"}]
    assert (c["complete"], c["missing"]) == (False, ["Cola 750 ml"])


def test_saved_settings_decide_which_offers_apply(tmp_path) -> None:
    client = signed_in(tmp_path)
    fill_mixed(client)
    assert client.put("/auth/settings", json=SETTINGS).status_code == 200
    body = client.get("/list/checkout").json()
    assert body["settings"]["bank"].casefold() == "hdfc"
    assert (body["best_platform"], body["best_total_paise"]) == ("A", 9800)
    assert body["estimates"][0]["discounts"] == [
        {"code": "HDFC20", "kind": "bank", "amount_paise": 1500}
    ]


def test_moving_everything_to_one_app_clears_the_alert(tmp_path) -> None:
    client = signed_in(tmp_path)
    fill_mixed(client)
    assert client.patch("/list/items/2", json={"platform": "A"}).status_code == 200
    body = client.get("/list/checkout").json()
    assert body["alert"] is None and body["same_platform"] is True
    assert body["message"] == f"All items are on A. Estimated total: {format_inr(11300)}."


def test_estimates_on_the_real_catalog_and_fixtures_add_up(tmp_path) -> None:
    client = signed_in(tmp_path, catalog=None, terms=None)
    product = load_catalog().products[0]
    best = cheapest(product)
    assert best is not None
    added = client.post(
        "/list/items", json={"product_id": product.id, "platform": best.platform, "quantity": 2}
    )
    assert added.status_code == 201
    body = client.get("/list/checkout").json()
    assert len(body["estimates"]) == 5
    complete = [e for e in body["estimates"] if e["complete"]]
    assert complete
    for estimate in complete:
        assert estimate["total_paise"] == (
            estimate["items_subtotal_paise"]
            + estimate["fees_total_paise"]
            - estimate["discounts_total_paise"]
        )
    mine = next(e for e in body["estimates"] if e["platform"] == best.platform)
    assert mine["items_subtotal_paise"] == 2 * best.price_paise


# ---------- fee schedules ----------


def test_the_default_fee_schedules_come_from_the_platform_fixtures() -> None:
    terms = load_terms()
    assert {"Instamart", "Swiggy", "Toing", "Zepto", "Zomato"} <= set(terms)
    assert any(fee.kind is FeeKind.DELIVERY for fee in terms["Swiggy"].fees)


def test_an_unreadable_fixture_is_skipped_rather_than_guessed(tmp_path) -> None:
    (tmp_path / "bad.json").write_text("{}", encoding="utf-8")
    assert load_terms(tmp_path) == {}


def test_fee_schedules_are_loaded_once_or_taken_as_given() -> None:
    source = TermsSource()
    assert source.get() is source.get()
    given = {"A": PlatformTerms()}
    assert TermsSource(given).get() is given
