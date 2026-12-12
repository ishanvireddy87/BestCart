import contextlib
import json
import threading
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlparse

import pytest

from bestcart.mcp_client.http import HttpResponse
from bestcart.mcp_client.loopback import CallbackServer, loopback_uri, sign_in
from bestcart.mcp_client.oauth import (
    OAuthError,
    ServerMetadata,
    bearer_provider,
    discover,
    exchange_code,
    refresh,
    register_client,
)
from bestcart.mcp_client.pkce import StateMismatch
from bestcart.mcp_client.tokens import Token, TokenStore

DOC = {
    "authorization_endpoint": "https://auth.example/authorize",
    "token_endpoint": "https://auth.example/token",
    "registration_endpoint": "https://auth.example/register",
    "code_challenge_methods_supported": ["S256"],
}
META = ServerMetadata("https://auth.example/authorize", "https://auth.example/token")
WITH_REG = ServerMetadata(
    META.authorization_endpoint, META.token_endpoint, DOC["registration_endpoint"]
)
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


class FakeServer:
    redirect_uri = REDIRECT

    def __init__(self, opened, state=None):
        self.opened = opened
        self.state = state

    def wait(self, timeout=0.0):
        state = self.state or parse_qs(urlparse(self.opened[0]).query)["state"][0]
        return f"{REDIRECT}?code=CODE&state={state}"


# --- oauth additions -------------------------------------------------------------------


def test_discover_reads_the_registration_endpoint():
    assert discover("https://mcp.example/im", Script(ok(DOC))) == WITH_REG


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"registration_endpoint": 5}, OAuthError),
        ({"registration_endpoint": "http://x/r"}, ValueError),
    ],
)
def test_discover_rejects_a_bad_registration_endpoint(change, error):
    with pytest.raises(error):
        discover("https://mcp.example/im", Script(ok({**DOC, **change})))


def test_register_client_posts_a_public_client_request():
    http = Script(ok({"client_id": "cid-1"}, status=201))
    assert register_client(WITH_REG, http, REDIRECT, "BestCart") == "cid-1"
    method, url, headers, body = http.calls[0]
    sent = json.loads(body)
    assert (method, url) == ("POST", "https://auth.example/register")
    assert headers["Content-Type"] == "application/json"
    assert sent["redirect_uris"] == [REDIRECT]
    assert sent["token_endpoint_auth_method"] == "none"
    assert sent["client_name"] == "BestCart"


@pytest.mark.parametrize(
    ("meta", "response", "message"),
    [
        (META, None, "no registration endpoint"),
        (WITH_REG, HttpResponse(400, {}, "{}"), "HTTP 400"),
        (WITH_REG, ok({}), "no client_id"),
        (WITH_REG, ok({"client_id": ""}), "no client_id"),
    ],
)
def test_register_client_failures(meta, response, message):
    http = Script(*([response] if response else []))
    with pytest.raises(OAuthError, match=message):
        register_client(meta, http, REDIRECT, "BestCart")


def test_exchange_code_can_send_json():
    http = Script(ok({"access_token": "AT", "expires_in": 10}))
    token = exchange_code(META, http, "cid", REDIRECT, "CODE", "V" * 43, 0.0, as_json=True)
    _, _, headers, body = http.calls[0]
    assert token == Token("AT", None, 10.0)
    assert headers["Content-Type"] == "application/json"
    assert json.loads(body)["code_verifier"] == "V" * 43


def test_refresh_can_send_json():
    http = Script(ok({"access_token": "AT2"}))
    refresh(META, http, "cid", Token("AT", "RT", 1.0), 0.0, as_json=True)
    assert json.loads(http.calls[0][3]) == {
        "grant_type": "refresh_token",
        "refresh_token": "RT",
        "client_id": "cid",
    }


def test_bearer_provider_refreshes_with_json_when_asked(tmp_path):
    store = TokenStore(tmp_path / "t.json")
    store.save("im", Token("AT", "RT", 1010.0))
    http = Script(ok({"access_token": "AT2", "expires_in": 100}))
    provide = bearer_provider(store, "im", META, http, "cid", lambda: 1000.0, as_json=True)
    assert provide() == "AT2"
    assert http.calls[0][2]["Content-Type"] == "application/json"


# --- callback server -------------------------------------------------------------------


def hit(url):
    with contextlib.suppress(urllib.error.HTTPError):
        urllib.request.urlopen(url, timeout=5).read()


def test_loopback_uri():
    assert loopback_uri(8765) == REDIRECT


def test_callback_server_ignores_other_paths_then_returns_the_callback():
    with CallbackServer(0) as server:
        port = server.port
        base = f"http://127.0.0.1:{port}"
        urls = [f"{base}/favicon.ico", f"{base}/callback?code=C&state=S"]

        def run():
            for url in urls:
                hit(url)

        thread = threading.Thread(target=run)
        thread.start()
        result = server.wait(timeout=5)
        thread.join(5)
        assert server.redirect_uri == f"http://localhost:{port}/callback"
    assert result == f"http://localhost:{port}/callback?code=C&state=S"


def test_callback_server_times_out():
    with CallbackServer(0) as server, pytest.raises(TimeoutError):
        server.wait(timeout=0.05)


# --- sign in ---------------------------------------------------------------------------


def run_sign_in(store, http, server, opened):
    sign_in(
        "https://mcp.example/im",
        "cid",
        "mcp:tools",
        store,
        "instamart",
        http,
        opened.append,
        server,
        now=lambda: 1000.0,
        as_json=True,
    )


def test_sign_in_saves_the_token(tmp_path):
    store = TokenStore(tmp_path / "t.json")
    http = Script(ok(DOC), ok({"access_token": "AT", "refresh_token": "RT", "expires_in": 100}))
    opened = []
    run_sign_in(store, http, FakeServer(opened), opened)
    query = parse_qs(urlparse(opened[0]).query)
    sent = json.loads(http.calls[1][3])
    assert query["scope"] == ["mcp:tools"]
    assert query["client_id"] == ["cid"]
    assert query["redirect_uri"] == [REDIRECT]
    assert (sent["code"], sent["client_id"]) == ("CODE", "cid")
    assert store.load("instamart") == Token("AT", "RT", 1100.0)


def test_sign_in_saves_nothing_when_the_state_is_wrong(tmp_path):
    store = TokenStore(tmp_path / "t.json")
    http = Script(ok(DOC))
    opened = []
    with pytest.raises(StateMismatch):
        run_sign_in(store, http, FakeServer(opened, state="evil"), opened)
    assert store.load("instamart") is None
    assert len(http.calls) == 1
