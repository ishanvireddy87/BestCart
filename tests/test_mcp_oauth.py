import json
from urllib.parse import parse_qs, urlparse

import pytest

from bestcart.mcp_client.http import HttpResponse
from bestcart.mcp_client.oauth import (
    OAuthError,
    ServerMetadata,
    bearer_provider,
    discover,
    exchange_code,
    parse_callback,
    refresh,
    start_authorization,
)
from bestcart.mcp_client.pkce import StateMismatch, challenge_s256
from bestcart.mcp_client.tokens import Token, TokenStore

DOC = {
    "authorization_endpoint": "https://auth.example/authorize",
    "token_endpoint": "https://auth.example/token",
    "code_challenge_methods_supported": ["S256"],
}
META = ServerMetadata("https://auth.example/authorize", "https://auth.example/token")
REDIRECT = "http://localhost:8765/callback"


class Script:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        return self.responses.pop(0)


def ok(doc, status=200):
    return HttpResponse(status, {}, json.dumps(doc))


def test_discover_reads_the_origin_well_known_document():
    http = Script(ok(DOC))
    assert discover("https://mcp.example/food", http) == META
    assert http.calls[0][:2] == (
        "GET",
        "https://mcp.example/.well-known/oauth-authorization-server",
    )


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (HttpResponse(500, {}, ""), "HTTP 500"),
        (HttpResponse(200, {}, "not json"), "not valid JSON"),
        (ok([]), "not a JSON object"),
        (ok({**DOC, "code_challenge_methods_supported": ["plain"]}), "S256"),
        (ok({k: v for k, v in DOC.items() if k != "code_challenge_methods_supported"}), "S256"),
        (ok({**DOC, "token_endpoint": None}), "missing an endpoint"),
    ],
)
def test_discover_rejects_bad_metadata(response, message):
    with pytest.raises(OAuthError, match=message):
        discover("https://mcp.example/food", Script(response))


def test_discover_rejects_an_insecure_endpoint():
    bad = ok({**DOC, "token_endpoint": "http://auth.example/token"})
    with pytest.raises(ValueError):
        discover("https://mcp.example/food", Script(bad))


def test_start_authorization_builds_a_pkce_url():
    request = start_authorization(META, "cid", REDIRECT, "food")
    query = parse_qs(urlparse(request.url).query)
    assert request.url.startswith("https://auth.example/authorize?")
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["cid"]
    assert query["redirect_uri"] == [REDIRECT]
    assert query["scope"] == ["food"]
    assert query["state"] == [request.state]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] == [challenge_s256(request.verifier)]


def test_start_authorization_without_scope_omits_it():
    query = parse_qs(urlparse(start_authorization(META, "cid", REDIRECT).url).query)
    assert "scope" not in query


def test_parse_callback_returns_the_code():
    assert parse_callback(f"{REDIRECT}?code=XYZ&state=S", "S") == "XYZ"


def test_parse_callback_checks_state_first():
    with pytest.raises(StateMismatch):
        parse_callback(f"{REDIRECT}?code=XYZ&state=other", "S")
    with pytest.raises(StateMismatch):
        parse_callback(f"{REDIRECT}?error=access_denied", "S")


def test_parse_callback_error_and_missing_code():
    with pytest.raises(OAuthError, match="access_denied"):
        parse_callback(f"{REDIRECT}?error=access_denied&state=S", "S")
    with pytest.raises(OAuthError, match="no authorization code"):
        parse_callback(f"{REDIRECT}?state=S", "S")


def test_exchange_code_sends_the_verifier_and_computes_expiry():
    http = Script(ok({"access_token": "AT", "refresh_token": "RT", "expires_in": 3600}))
    token = exchange_code(META, http, "cid", REDIRECT, "CODE", "V" * 43, now=1000.0)
    assert token == Token("AT", "RT", 4600.0)
    method, url, headers, body = http.calls[0]
    form = parse_qs(body.decode("utf-8"))
    assert (method, url) == ("POST", META.token_endpoint)
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert form["grant_type"] == ["authorization_code"]
    assert form["code"] == ["CODE"]
    assert form["code_verifier"] == ["V" * 43]


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (HttpResponse(400, {}, "{}"), "HTTP 400"),
        (HttpResponse(200, {}, "nope"), "not valid JSON"),
        (ok({}), "no access_token"),
    ],
)
def test_exchange_code_failures(response, message):
    with pytest.raises(OAuthError, match=message):
        exchange_code(META, Script(response), "cid", REDIRECT, "C", "V" * 43, now=0.0)


def test_refresh_keeps_the_old_refresh_token_when_none_is_returned():
    http = Script(ok({"access_token": "AT2"}))
    token = refresh(META, http, "cid", Token("AT", "RT", 1.0), now=10.0)
    assert token == Token("AT2", "RT", None)
    assert parse_qs(http.calls[0][3].decode("utf-8"))["grant_type"] == ["refresh_token"]


def test_refresh_without_a_refresh_token_fails():
    with pytest.raises(OAuthError, match="no refresh token"):
        refresh(META, Script(), "cid", Token("AT"), now=0.0)


def test_bearer_provider_paths(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    http = Script(ok({"access_token": "AT2", "refresh_token": "RT2", "expires_in": 100}))
    provide = bearer_provider(store, "im", META, http, "cid", clock=lambda: 1000.0)

    with pytest.raises(OAuthError, match="not signed in"):
        provide()

    store.save("im", Token("AT", "RT", 5000.0))
    assert provide() == "AT"
    assert http.calls == []

    store.save("im", Token("AT", "RT", 1010.0))
    assert provide() == "AT2"
    assert store.load("im") == Token("AT2", "RT2", 1100.0)

    store.save("im", Token("AT", None, 1010.0))
    with pytest.raises(OAuthError, match="no refresh token"):
        provide()
