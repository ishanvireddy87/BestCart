"""A guarded MCP tool caller over Streamable HTTP (JSON-RPC 2.0).

Only tools on an explicit allowlist can be called, and no allowlist may contain a tool whose
name suggests spending money (checkout, confirm, place, pay, book, cancel). Both checks run
before any network request.
"""

import json
from collections.abc import Callable, Iterable
from typing import Any

from bestcart.mcp_client.http import HttpFn, HttpResponse

_PROTOCOL_VERSION = "2025-03-26"

FORBIDDEN_FRAGMENTS = ("checkout", "confirm", "place", "pay", "book", "cancel")

# Instamart tools from Swiggy's published reference that read data or edit the cart.
# update_cart and clear_cart change the user's real cart; nothing here places an order.
INSTAMART_TOOLS = frozenset(
    {"search_products", "get_cart", "update_cart", "clear_cart", "get_addresses"}
)


class McpError(Exception):
    """The server refused, failed, or answered in a way we cannot use."""


class ToolNotAllowed(McpError):
    """The tool is not on this client's allowlist."""


def _decode(body: str) -> dict[str, Any]:
    text = body.strip()
    if text.startswith("{"):
        raw = text
    else:
        lines = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        if not lines:
            raise McpError("response contained no JSON message")
        raw = lines[-1]
    try:
        message = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise McpError("response was not valid JSON") from exc
    if not isinstance(message, dict):
        raise McpError("response was not a JSON object")
    return message


def _tool_payload(result: dict[str, Any]) -> dict[str, Any]:
    content = result.get("content")
    texts = (
        [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
        if isinstance(content, list)
        else []
    )
    if result.get("isError"):
        raise McpError("tool failed: " + (texts[0] if texts else "no detail given"))
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    if not texts:
        raise McpError("tool returned no content")
    try:
        parsed = json.loads(texts[0])
    except json.JSONDecodeError as exc:
        raise McpError("tool output was not JSON") from exc
    if not isinstance(parsed, dict):
        raise McpError("tool output was not a JSON object")
    return parsed


class McpClient:
    def __init__(
        self,
        url: str,
        token_provider: Callable[[], str],
        http: HttpFn,
        allowed: Iterable[str],
    ) -> None:
        names = frozenset(allowed)
        unsafe = sorted(n for n in names if any(f in n.lower() for f in FORBIDDEN_FRAGMENTS))
        if unsafe:
            raise ValueError(f"these tools can spend money and may not be allowed: {unsafe}")
        self._url = url
        self._token = token_provider
        self._http = http
        self._allowed = names
        self._next_id = 1
        self._session: str | None = None
        self._ready = False

    def _post(self, payload: dict[str, Any]) -> HttpResponse:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self._token()}",
        }
        if self._session:
            headers["Mcp-Session-Id"] = self._session
        response = self._http("POST", self._url, headers, json.dumps(payload).encode("utf-8"))
        session = response.headers.get("mcp-session-id")
        if session:
            self._session = session
        if response.status == 401:
            raise McpError("unauthorized: sign in again")
        if response.status >= 400:
            raise McpError(f"server returned HTTP {response.status}")
        return response

    def _notify(self, method: str) -> None:
        self._post({"jsonrpc": "2.0", "method": method})

    def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id, self._next_id = self._next_id, self._next_id + 1
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        message = _decode(self._post(payload).body)
        if "error" in message:
            error = message["error"]
            detail = error.get("message", "unknown") if isinstance(error, dict) else str(error)
            raise McpError(f"MCP error: {detail}")
        result = message.get("result")
        if not isinstance(result, dict):
            raise McpError("response had no result")
        return result

    def _ensure_ready(self) -> None:
        if self._ready:
            return
        self._request(
            "initialize",
            {
                "protocolVersion": _PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "bestcart", "version": "0.1"},
            },
        )
        self._notify("notifications/initialized")
        self._ready = True

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call an allowlisted tool and return its JSON payload."""
        if name not in self._allowed:
            raise ToolNotAllowed(f"tool {name!r} is not on this client's allowlist")
        self._ensure_ready()
        result = self._request("tools/call", {"name": name, "arguments": arguments or {}})
        return _tool_payload(result)
