import json

import pytest

from bestcart.config import ConfigError
from bestcart.mcp_client.http import HttpResponse
from bestcart.mcp_client.tokens import Token, TokenStore
from bestcart.realdata.login_cli import main

DOC = {
    "authorization_endpoint": "https://auth.example/authorize",
    "token_endpoint": "https://auth.example/token",
    "registration_endpoint": "https://auth.example/register",
    "code_challenge_methods_supported": ["S256"],
}
ENV = {"BESTCART_INSTAMART_CLIENT_ID": "cid"}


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
    redirect_uri = "http://localhost:8765/callback"

    def __init__(self, state_source, fail=None):
        self.state_source = state_source
        self.fail = fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def wait(self, timeout=0.0):
        if self.fail:
            raise self.fail
        state = self.state_source[0].split("state=")[1].split("&")[0]
        return f"{self.redirect_uri}?code=CODE&state={state}"


def test_register_prints_the_client_id():
    http = Script(ok(DOC), ok({"client_id": "cid-1"}, status=201))
    lines = []
    assert main(["register"], env={}, http=http, out=lines.append) == 0
    assert "BESTCART_INSTAMART_CLIENT_ID=cid-1" in lines[0]
    sent = json.loads(http.calls[1][3])
    assert sent["redirect_uris"] == ["http://localhost:8765/callback"]


def test_register_uses_the_port_option():
    http = Script(ok(DOC), ok({"client_id": "cid-1"}))
    main(["register", "--port", "9000"], env={}, http=http, out=lambda line: None)
    assert json.loads(http.calls[1][3])["redirect_uris"] == ["http://localhost:9000/callback"]


def test_register_reports_a_server_without_registration():
    without = {k: v for k, v in DOC.items() if k != "registration_endpoint"}
    lines = []
    assert main(["register"], env={}, http=Script(ok(without)), out=lines.append) == 1
    assert "no registration endpoint" in lines[0]


def test_login_saves_a_token(tmp_path):
    store = TokenStore(tmp_path / "t.json")
    http = Script(ok(DOC), ok({"access_token": "AT", "refresh_token": "RT"}))
    opened, lines, ports = [], [], []

    def factory(port):
        ports.append(port)
        return FakeServer(opened)

    code = main(
        ["login", "--port", "9000"],
        env=ENV,
        http=http,
        store=store,
        open_browser=opened.append,
        server_factory=factory,
        out=lines.append,
    )
    assert code == 0
    assert ports == [9000]
    assert store.load("instamart") == Token("AT", "RT", None)
    assert "Opening your browser" in lines[0]
    assert lines[-1] == "Signed in. Token saved."


def test_login_needs_a_client_id(tmp_path):
    lines = []
    code = main(["login"], env={}, store=TokenStore(tmp_path / "t.json"), out=lines.append)
    assert code == 1
    assert "register" in lines[0]


@pytest.mark.parametrize(
    ("failure", "message"),
    [(TimeoutError("no callback"), "no callback"), (ConfigError("bad"), "bad")],
)
def test_login_reports_failures_and_saves_nothing(tmp_path, failure, message):
    store = TokenStore(tmp_path / "t.json")
    opened, lines = [], []
    code = main(
        ["login"],
        env=ENV,
        http=Script(ok(DOC)),
        store=store,
        open_browser=opened.append,
        server_factory=lambda port: FakeServer(opened, fail=failure),
        out=lines.append,
    )
    assert code == 1
    assert message in lines[-1]
    assert store.load("instamart") is None


def test_unknown_command_is_rejected():
    with pytest.raises(SystemExit):
        main(["bogus"])
