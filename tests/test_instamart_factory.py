import json

import pytest

from bestcart.config import ConfigError
from bestcart.mcp_client.http import HttpResponse
from bestcart.mcp_client.oauth import OAuthError
from bestcart.mcp_client.tokens import Token, TokenStore
from bestcart.realdata.factory import build_instamart
from bestcart.realdata.instamart import InstamartAdapter
from bestcart.sources import REAL_FACTORIES

DOC = {
    "authorization_endpoint": "https://auth.example/authorize",
    "token_endpoint": "https://auth.example/token",
    "code_challenge_methods_supported": ["S256"],
}
ENV = {
    "BESTCART_INSTAMART_PRICE_UNIT": "paise",
    "BESTCART_INSTAMART_ADDRESS_ID": "addr_1",
    "BESTCART_INSTAMART_CLIENT_ID": "cid",
}


def rpc(result):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": result})


def search_payload():
    variation = {
        "spinId": "s1",
        "skuId": "k1",
        "quantityDescription": "1 L",
        "displayName": "Milk",
        "price": {"mrp": 6000, "offerPrice": 5400},
        "isInStockAndAvailable": True,
    }
    product = {"displayName": "Milk", "variations": [variation]}
    return {"success": True, "data": {"products": [product]}}


class FakeHttp:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        if method == "GET":
            return HttpResponse(200, {}, json.dumps(DOC))
        name = json.loads(body)["method"]
        if name == "initialize":
            return HttpResponse(200, {"mcp-session-id": "S1"}, rpc({}))
        if name == "notifications/initialized":
            return HttpResponse(202, {}, "")
        return HttpResponse(200, {}, rpc({"structuredContent": search_payload()}))


def test_search_goes_through_the_real_mcp_client(tmp_path):
    store = TokenStore(tmp_path / "t.json")
    store.save("instamart", Token("AT"))
    http = FakeHttp()
    adapter = build_instamart(ENV, http, store)
    [listing] = adapter.search("milk")
    posts = [c for c in http.calls if c[0] == "POST"]
    assert isinstance(adapter, InstamartAdapter)
    assert (listing.listing_id, listing.unit_price_paise) == ("s1", 5400)
    assert http.calls[0][:2] == (
        "GET",
        "https://mcp.swiggy.com/.well-known/oauth-authorization-server",
    )
    assert all(call[2]["Authorization"] == "Bearer AT" for call in posts)
    assert json.loads(posts[-1][3])["params"]["name"] == "search_products"


def test_build_needs_a_client_id(tmp_path):
    env = {k: v for k, v in ENV.items() if k != "BESTCART_INSTAMART_CLIENT_ID"}
    with pytest.raises(ConfigError, match="CLIENT_ID"):
        build_instamart(env, FakeHttp(), TokenStore(tmp_path / "t.json"))


def test_build_needs_the_other_settings(tmp_path):
    with pytest.raises(ConfigError, match="PRICE_UNIT"):
        build_instamart({"BESTCART_INSTAMART_CLIENT_ID": "cid"}, FakeHttp())


def test_search_fails_clearly_when_not_signed_in(tmp_path):
    adapter = build_instamart(ENV, FakeHttp(), TokenStore(tmp_path / "t.json"))
    with pytest.raises(OAuthError, match="not signed in"):
        adapter.search("milk")


def test_factory_is_registered_for_instamart_only():
    assert {"Instamart": build_instamart} == REAL_FACTORIES
