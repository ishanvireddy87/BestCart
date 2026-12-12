import json

import pytest

from bestcart.mcp_client.client import (
    INSTAMART_TOOLS,
    McpClient,
    McpError,
    ToolNotAllowed,
)
from bestcart.mcp_client.http import HttpResponse


class Script:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), json.loads(body)))
        return self.responses.pop(0)


def rpc(result):
    return HttpResponse(200, {}, json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}))


INIT = HttpResponse(
    200,
    {"mcp-session-id": "S1"},
    json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}}),
)
ACK = HttpResponse(202, {}, "")


def make(http, allowed=("search_products", "get_cart")):
    return McpClient("https://mcp.example/im", lambda: "TOKEN", http, allowed)


def run(bad):
    return make(Script(INIT, ACK, bad)).call_tool("get_cart")


def test_handshake_then_call_and_session_reuse():
    http = Script(
        INIT, ACK, rpc({"structuredContent": {"items": [1]}}), rpc({"structuredContent": {}})
    )
    client = make(http)
    assert client.call_tool("search_products", {"query": "milk"}) == {"items": [1]}
    assert [c[3]["method"] for c in http.calls] == [
        "initialize",
        "notifications/initialized",
        "tools/call",
    ]
    assert "id" not in http.calls[1][3]
    assert all(c[2]["Authorization"] == "Bearer TOKEN" for c in http.calls)
    assert "Mcp-Session-Id" not in http.calls[0][2]
    assert http.calls[2][2]["Mcp-Session-Id"] == "S1"
    assert http.calls[2][3]["params"] == {"name": "search_products", "arguments": {"query": "milk"}}

    client.call_tool("get_cart")
    assert len(http.calls) == 4
    assert http.calls[3][3]["params"]["arguments"] == {}


def test_text_json_payload_is_parsed():
    result = {"content": [{"type": "text", "text": '{"a": 1}'}]}
    assert run(rpc(result)) == {"a": 1}


def test_sse_response_is_decoded():
    message = '{"jsonrpc":"2.0","id":1,"result":{"structuredContent":{"ok":true}}}'
    body = f"event: message\ndata: {message}\n\n"
    assert run(HttpResponse(200, {}, body)) == {"ok": True}


def test_tool_not_on_allowlist_is_refused_before_any_request():
    http = Script()
    with pytest.raises(ToolNotAllowed):
        make(http).call_tool("checkout")
    assert http.calls == []


def test_allowlist_cannot_contain_money_tools():
    for name in ("checkout", "confirm_order", "place_food_order", "get_payment_options"):
        with pytest.raises(ValueError, match=name):
            make(Script(), allowed=("get_cart", name))


def test_instamart_default_allowlist_is_safe():
    make(Script(), allowed=INSTAMART_TOOLS)


def test_unauthorized_and_http_errors():
    with pytest.raises(McpError, match="unauthorized"):
        make(Script(HttpResponse(401, {}, ""))).call_tool("get_cart")
    with pytest.raises(McpError, match="HTTP 500"):
        run(HttpResponse(500, {}, ""))


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (HttpResponse(200, {}, json.dumps({"error": {"message": "bad"}})), "bad"),
        (HttpResponse(200, {}, json.dumps({"error": "plain"})), "plain"),
        (HttpResponse(200, {}, json.dumps({"id": 1})), "no result"),
        (HttpResponse(200, {}, ""), "no JSON message"),
        (HttpResponse(200, {}, "data: oops"), "not valid JSON"),
        (HttpResponse(200, {}, "data: []"), "not a JSON object"),
        (rpc({"isError": True, "content": [{"type": "text", "text": "boom"}]}), "boom"),
        (rpc({"isError": True}), "no detail"),
        (rpc({}), "no content"),
        (rpc({"content": [{"type": "image"}]}), "no content"),
        (rpc({"content": [{"type": "text", "text": "not json"}]}), "not JSON"),
        (rpc({"content": [{"type": "text", "text": "[1]"}]}), "not a JSON object"),
    ],
)
def test_bad_responses_raise_mcp_error(response, message):
    with pytest.raises(McpError, match=message):
        run(response)
