import io
import urllib.error
import urllib.request
from email.message import Message

import pytest

from bestcart.mcp_client.http import check_url, urllib_http


class _Response:
    status = 200

    def __init__(self, body=b'{"ok": true}'):
        self.headers = Message()
        self.headers["Mcp-Session-Id"] = "S1"
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body


@pytest.mark.parametrize(
    "url", ["https://mcp.example/x", "http://localhost:8765/cb", "http://127.0.0.1/"]
)
def test_check_url_allows(url):
    check_url(url)


@pytest.mark.parametrize(
    "url", ["http://mcp.example/x", "ftp://mcp.example/", "https:///nohost", "x"]
)
def test_check_url_refuses(url):
    with pytest.raises(ValueError):
        check_url(url)


def test_urllib_http_returns_response_with_lowercased_headers(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["request"], seen["timeout"] = request, timeout
        return _Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    response = urllib_http("POST", "https://mcp.example/x", {"X-A": "1"}, b"body", timeout=5.0)
    assert (response.status, response.body) == (200, '{"ok": true}')
    assert response.headers["mcp-session-id"] == "S1"
    assert seen["request"].get_method() == "POST"
    assert seen["request"].data == b"body"
    assert seen["timeout"] == 5.0


def test_urllib_http_turns_http_errors_into_responses(monkeypatch):
    def fake_urlopen(request, timeout):
        headers = Message()
        headers["WWW-Authenticate"] = "Bearer"
        raise urllib.error.HTTPError(
            request.full_url, 401, "Unauthorized", headers, io.BytesIO(b"no")
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    response = urllib_http("GET", "https://mcp.example/x", {}, None)
    assert (response.status, response.body) == (401, "no")
    assert response.headers["www-authenticate"] == "Bearer"


def test_urllib_http_checks_the_url_before_any_request(monkeypatch):
    def boom(request, timeout):
        raise AssertionError("network must not be touched")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(ValueError):
        urllib_http("GET", "http://mcp.example/x", {}, None)
