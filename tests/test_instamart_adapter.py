import pytest

from bestcart.adapters import ListingNotFound, ListingUnavailable, discover_adapters
from bestcart.config import ConfigError
from bestcart.mcp_client.client import INSTAMART_TOOLS
from bestcart.models import FeeKind, OrderLine
from bestcart.realdata.instamart import (
    BillParseError,
    CartWriteNotAllowed,
    InstamartAdapter,
    InstamartError,
    InstamartSettings,
    PriceUnit,
    QuoteMismatch,
    settings_from_env,
    to_paise,
)

# Fake responses below follow Swiggy's published schema. None was captured from a live call.
RS = "\u20b9"
MINUS = "\u2212"
SETTINGS = InstamartSettings(PriceUnit.PAISE, "addr_1", allow_cart_writes=True)
ORDER = [OrderLine(listing_id="s1", quantity=2)]


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        return self.responses[name]


def ok(data):
    return {"success": True, "data": data}


def product(spin="s1", sku="k1", name="Amul Taaza Milk", size="1 L", price=5400, stock=True):
    variation = {
        "spinId": spin,
        "skuId": sku,
        "quantityDescription": size,
        "displayName": name,
        "brandName": "Amul",
        "price": {"mrp": price + 200, "offerPrice": price},
        "isInStockAndAvailable": stock,
    }
    return {"displayName": name, "brand": "Amul", "inStock": stock, "variations": [variation]}


def with_variation(**changes):
    item = product()
    item["variations"][0].update(changes)
    return item


def search_data(*products):
    return {"nextOffset": "10", "products": list(products)}


def cart_item(spin="s1", qty=2, price=5400):
    return {
        "spinId": spin,
        "skuId": "k1",
        "productId": "p1",
        "itemName": "Amul Taaza Milk",
        "itemVariant": "1 L",
        "quantity": qty,
        "isInStockAndAvailable": True,
        "mrp": price + 200,
        "discountedFinalPrice": price,
    }


def line(label, value):
    return {"label": label, "value": value}


def default_lines():
    return [
        line("Item Total", f"{RS}108"),
        line("Delivery Fee", f"{RS}25"),
        line("Handling Fee", f"{RS}5"),
    ]


def make_cart(items=None, lines=None, to_pay=f"{RS}138", **extra):
    data = {
        "cartTotalAmount": to_pay,
        "items": [cart_item()] if items is None else items,
        "billBreakdown": {
            "lineItems": default_lines() if lines is None else lines,
            "toPay": line("To Pay", to_pay),
        },
    }
    data.update(extra)
    return data


def build(responses=None, settings=SETTINGS):
    data = {
        "search_products": ok(search_data(product())),
        "update_cart": ok(make_cart()),
        "get_cart": ok(make_cart()),
    }
    data.update(responses or {})
    client = FakeClient(data)
    return InstamartAdapter(client, settings), client


def ready(responses=None, settings=SETTINGS):
    """An adapter that has already searched, with the call log cleared."""
    adapter, client = build(responses, settings)
    adapter.search("milk")
    client.calls.clear()
    return adapter, client


# --- prices ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("unit", "value", "expected"),
    [
        (PriceUnit.PAISE, 5400, 5400),
        (PriceUnit.RUPEES, 54, 5400),
        (PriceUnit.RUPEES, 54.5, 5450),
        (PriceUnit.PAISE, "5400", 5400),
        (PriceUnit.RUPEES, "54", 5400),
        (PriceUnit.PAISE, f"{RS}54", 5400),
        (PriceUnit.PAISE, "Rs. 1,234.50", 123450),
        (PriceUnit.PAISE, "FREE", 0),
        (PriceUnit.PAISE, "free", 0),
        (PriceUnit.PAISE, f"-{RS}10", -1000),
        (PriceUnit.PAISE, f"{MINUS}{RS}10", -1000),
        (PriceUnit.PAISE, f"({RS}10)", -1000),
    ],
)
def test_to_paise(unit, value, expected):
    assert to_paise(value, unit) == expected


@pytest.mark.parametrize(
    "value",
    [True, None, [], "abc", "", RS, "1.2.3", 12.5, f"{RS}0.001", float("inf"), float("nan")],
)
def test_to_paise_rejects_bad_values(value):
    with pytest.raises(InstamartError):
        to_paise(value, PriceUnit.PAISE)


# --- settings -------------------------------------------------------------------------

ENV = {"BESTCART_INSTAMART_PRICE_UNIT": "paise", "BESTCART_INSTAMART_ADDRESS_ID": "addr_9"}


def test_settings_default_to_no_cart_writes():
    assert settings_from_env(ENV) == InstamartSettings(PriceUnit.PAISE, "addr_9", False)


@pytest.mark.parametrize(("raw", "expected"), [("true", True), ("on", True), ("off", False)])
def test_settings_read_the_writes_flag(raw, expected):
    env = {**ENV, "BESTCART_INSTAMART_ALLOW_CART_WRITES": raw}
    assert settings_from_env(env).allow_cart_writes is expected


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"BESTCART_INSTAMART_ADDRESS_ID": "a"}, "PRICE_UNIT"),
        ({**ENV, "BESTCART_INSTAMART_PRICE_UNIT": "dollars"}, "PRICE_UNIT"),
        ({"BESTCART_INSTAMART_PRICE_UNIT": "rupees"}, "ADDRESS_ID"),
        ({**ENV, "BESTCART_INSTAMART_ALLOW_CART_WRITES": "maybe"}, "ALLOW_CART_WRITES"),
    ],
)
def test_settings_fail_loudly(env, message):
    with pytest.raises(ConfigError, match=message):
        settings_from_env(env)


def test_settings_read_os_environ(monkeypatch):
    for var, value in ENV.items():
        monkeypatch.setenv(var, value)
    monkeypatch.delenv("BESTCART_INSTAMART_ALLOW_CART_WRITES", raising=False)
    assert settings_from_env() == InstamartSettings(PriceUnit.PAISE, "addr_9", False)


# --- search ---------------------------------------------------------------------------


def test_search_maps_a_variation_to_a_listing():
    adapter, client = build()
    [listing] = adapter.search("  milk ")
    assert client.calls == [("search_products", {"query": "milk", "addressId": "addr_1"})]
    assert (listing.platform, listing.listing_id) == ("Instamart", "s1")
    assert (listing.name, listing.size_label) == ("Amul Taaza Milk", "1 L")
    assert (listing.unit_price_paise, listing.available, listing.synthetic) == (5400, True, False)


def test_search_accepts_a_payload_without_the_envelope():
    adapter, _ = build({"search_products": search_data(product())})
    assert [x.listing_id for x in adapter.search("milk")] == ["s1"]


def test_search_rupee_numbers_become_paise():
    settings = InstamartSettings(PriceUnit.RUPEES, "addr_1")
    adapter, _ = build({"search_products": ok(search_data(product(price=54)))}, settings)
    assert adapter.search("milk")[0].unit_price_paise == 5400


def test_search_keeps_order_dedupes_and_limits():
    products = [product("s1"), product("s2", "k2"), product("s1"), product("s3", "k3")]
    adapter, _ = build({"search_products": ok(search_data(*products))})
    assert [x.listing_id for x in adapter.search("milk")] == ["s1", "s2", "s3"]
    assert [x.listing_id for x in adapter.search("milk", limit=2)] == ["s1", "s2"]


def test_search_marks_out_of_stock_listings_unavailable():
    adapter, _ = build({"search_products": ok(search_data(product(stock=False)))})
    assert adapter.search("milk")[0].available is False


def test_search_size_label_is_optional():
    adapter, _ = build({"search_products": ok(search_data(with_variation(quantityDescription="")))})
    assert adapter.search("milk")[0].size_label is None


@pytest.mark.parametrize("query", ["", "   "])
def test_search_needs_text(query):
    adapter, client = build()
    with pytest.raises(ValueError, match="non-empty"):
        adapter.search(query)
    assert client.calls == []


def test_search_limit_must_be_positive():
    with pytest.raises(ValueError, match="limit"):
        build()[0].search("milk", limit=0)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        ({"success": False, "error": {"message": "nope"}}, "nope"),
        ({"success": False}, "no detail"),
        (ok({"products": None}), "products list"),
        (ok(search_data("text")), "not an object"),
        (ok(search_data({"displayName": "x"})), "variations"),
        (ok(search_data({"variations": ["x"]})), "not an object"),
        (ok(search_data(with_variation(spinId=""))), "spinId"),
        (ok(search_data(with_variation(price=None))), "price"),
        (ok(search_data(with_variation(isInStockAndAvailable="yes"))), "isInStockAndAvailable"),
        (ok(search_data(with_variation(price={"offerPrice": "abc"}))), "not a price"),
        (ok(search_data(with_variation(price={"offerPrice": -5}))), "valid listing"),
        (ok(search_data(product(name=""))), "valid listing"),
    ],
)
def test_search_rejects_bad_responses(response, message):
    adapter, _ = build({"search_products": response})
    with pytest.raises(InstamartError, match=message):
        adapter.search("milk")


# --- quotes ---------------------------------------------------------------------------


def test_quote_replaces_the_cart_then_reads_the_bill_back():
    adapter, client = build()
    adapter.search("milk")
    quote = adapter.get_quote(ORDER)
    names = [name for name, _ in client.calls]
    assert names == ["search_products", "update_cart", "get_cart"]
    assert set(names) <= INSTAMART_TOOLS
    assert client.calls[1][1] == {
        "items": [{"spinId": "s1", "skuId": "k1", "quantity": 2}],
        "selectedAddressId": "addr_1",
    }
    assert (quote.platform, quote.synthetic, quote.offers) == ("Instamart", False, ())
    assert quote.items_subtotal_paise == 10800
    assert [(f.kind, f.amount_paise) for f in quote.fees] == [
        (FeeKind.DELIVERY, 2500),
        (FeeKind.PLATFORM, 500),
    ]


def test_quote_merges_duplicate_lines():
    adapter, client = ready()
    adapter.get_quote([OrderLine(listing_id="s1"), OrderLine(listing_id="s1")])
    assert client.calls[0][1]["items"][0]["quantity"] == 2


def test_quote_in_rupee_units():
    settings = InstamartSettings(PriceUnit.RUPEES, "addr_1", allow_cart_writes=True)
    responses = {
        "search_products": ok(search_data(product(price=54))),
        "get_cart": ok(make_cart(items=[cart_item(price=54)])),
    }
    adapter, _ = ready(responses, settings)
    assert adapter.get_quote(ORDER).items_subtotal_paise == 10800


def test_quote_recognises_each_fee_kind():
    lines = [
        line("Item Total", f"{RS}108"),
        line("Delivery Fee", "FREE"),
        line("GST and Charges", f"{RS}1"),
        line("Surge Fee", f"{RS}2"),
        line("Packaging Charge", f"{RS}3"),
        line("Rain Fee", f"{RS}4"),
    ]
    adapter, _ = ready({"get_cart": ok(make_cart(lines=lines, to_pay=f"{RS}118"))})
    kinds = [f.kind for f in adapter.get_quote(ORDER).fees]
    assert kinds == [
        FeeKind.DELIVERY,
        FeeKind.TAX,
        FeeKind.SURGE,
        FeeKind.PACKAGING,
        FeeKind.SURGE,
    ]


def test_quote_refuses_without_cart_write_permission():
    adapter, client = ready(settings=InstamartSettings(PriceUnit.PAISE, "addr_1"))
    with pytest.raises(CartWriteNotAllowed, match="ALLOW_CART_WRITES"):
        adapter.get_quote(ORDER)
    assert client.calls == []


def test_quote_needs_lines():
    with pytest.raises(ValueError, match="at least one line"):
        ready()[0].get_quote([])


def test_quote_unknown_listing_never_reaches_the_network():
    adapter, client = ready()
    with pytest.raises(ListingNotFound):
        adapter.get_quote([OrderLine(listing_id="nope")])
    assert client.calls == []


def test_quote_only_knows_listings_that_search_returned():
    two = [product("s1"), product("s2", "k2")]
    adapter, _ = build({"search_products": ok(search_data(*two))})
    adapter.search("milk", limit=1)
    with pytest.raises(ListingNotFound):
        adapter.get_quote([OrderLine(listing_id="s2")])


def test_quote_unavailable_listing():
    adapter, client = ready({"search_products": ok(search_data(product(stock=False)))})
    adapter.search("milk")
    client.calls.clear()
    with pytest.raises(ListingUnavailable):
        adapter.get_quote(ORDER)
    assert client.calls == []


@pytest.mark.parametrize(
    ("changes", "error", "message"),
    [
        ({"removedOutOfStockItems": [{"itemName": "Milk"}]}, ListingUnavailable, "Milk"),
        ({"reducedQuantityItems": [{"itemName": "Milk"}]}, ListingUnavailable, "capped"),
    ],
)
def test_quote_refuses_a_changed_basket(changes, error, message):
    adapter, _ = ready({"update_cart": ok(make_cart(**changes))})
    with pytest.raises(error, match=message):
        adapter.get_quote(ORDER)


@pytest.mark.parametrize(
    ("cart", "error", "message"),
    [
        (make_cart(cartAbsent=True, cartAbsentReason="empty"), InstamartError, "empty"),
        (make_cart(cartAbsent=True), InstamartError, "no reason"),
        (make_cart(unserviceableItems=[{"itemName": "Milk"}]), ListingUnavailable, "Milk"),
        (make_cart(items=[]), InstamartError, "no items"),
        (make_cart(items=["x"]), InstamartError, "not an object"),
        (make_cart(items=[cart_item(qty=0)]), InstamartError, "quantity"),
        (make_cart(items=[cart_item(qty=True)]), InstamartError, "quantity"),
        (make_cart(items=[cart_item(price=-100)]), InstamartError, "not valid"),
        (make_cart(items=[cart_item(qty=1)]), QuoteMismatch, "requested"),
        (make_cart(to_pay=f"{RS}140"), QuoteMismatch, "paise"),
    ],
)
def test_quote_rejects_a_cart_that_does_not_match(cart, error, message):
    adapter, _ = ready({"get_cart": ok(cart)})
    with pytest.raises(error, match=message):
        adapter.get_quote(ORDER)


def broken_bill(bill):
    cart = make_cart()
    cart["billBreakdown"] = bill
    return cart


@pytest.mark.parametrize(
    "cart",
    [
        broken_bill(None),
        broken_bill({"lineItems": None, "toPay": line("To Pay", "1")}),
        broken_bill({"lineItems": [], "toPay": None}),
        broken_bill({"lineItems": ["x"], "toPay": line("To Pay", "1")}),
        broken_bill({"lineItems": [{"value": "5"}], "toPay": line("To Pay", "1")}),
    ],
)
def test_quote_rejects_a_malformed_bill(cart):
    adapter, _ = ready({"get_cart": ok(cart)})
    with pytest.raises(BillParseError, match="expected shape"):
        adapter.get_quote(ORDER)


@pytest.mark.parametrize(
    ("extra_line", "message"),
    [
        (line("Small Cart Fee", f"{RS}20"), "Small Cart Fee"),
        (line("Delivery Partner Tip", f"{RS}20"), "tip"),
        (line("Delivery Fee", f"-{RS}10"), "negative"),
    ],
)
def test_quote_refuses_bill_lines_it_cannot_price(extra_line, message):
    lines = [*default_lines(), extra_line]
    adapter, _ = ready({"get_cart": ok(make_cart(lines=lines))})
    with pytest.raises(BillParseError, match=message):
        adapter.get_quote(ORDER)


# --- guards ---------------------------------------------------------------------------


def test_get_offers_is_empty():
    assert build()[0].get_offers() == []


def test_adapter_is_real_and_not_auto_discovered():
    assert InstamartAdapter.synthetic is False
    assert InstamartAdapter not in discover_adapters().values()
