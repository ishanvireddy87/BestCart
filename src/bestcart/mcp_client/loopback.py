"""Sign-in on this machine: a one-shot loopback callback server and the login flow."""

import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Protocol, Self, cast

from bestcart.mcp_client.http import HttpFn
from bestcart.mcp_client.oauth import (
    discover,
    exchange_code,
    parse_callback,
    start_authorization,
)
from bestcart.mcp_client.tokens import TokenStore

DEFAULT_PORT = 8765


def loopback_uri(port: int) -> str:
    return f"http://localhost:{port}/callback"


class _Server(HTTPServer):
    callback_path: str | None = None


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        server = cast("_Server", self.server)
        if self.path.startswith("/callback"):
            server.callback_path = self.path
            status, body = 200, b"Signed in. You can close this tab."
        else:
            status, body = 404, b"Not found."
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: Any) -> None:
        return None


class CallbackServer:
    """Listens on 127.0.0.1 only, until the browser is redirected back with a code."""

    def __init__(self, port: int = DEFAULT_PORT) -> None:
        self._server = _Server(("127.0.0.1", port), _Handler)

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def redirect_uri(self) -> str:
        return loopback_uri(self.port)

    def wait(self, timeout: float = 180.0) -> str:
        """Block until /callback is requested; return its full URL. Raises TimeoutError."""
        deadline = time.monotonic() + timeout
        while self._server.callback_path is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("no sign-in callback arrived in time")
            self._server.timeout = remaining
            self._server.handle_request()
        return f"http://localhost:{self.port}{self._server.callback_path}"

    def close(self) -> None:
        self._server.server_close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class CallbackSource(Protocol):
    @property
    def redirect_uri(self) -> str: ...

    def wait(self, timeout: float = ...) -> str: ...


def sign_in(
    server_url: str,
    client_id: str,
    scope: str | None,
    store: TokenStore,
    key: str,
    http: HttpFn,
    show_url: Callable[[str], object],
    server: CallbackSource,
    now: Callable[[], float] = time.time,
    as_json: bool = False,
) -> None:
    """Run the browser sign-in and save the token. Nothing is saved unless every check passes."""
    meta = discover(server_url, http)
    request = start_authorization(meta, client_id, server.redirect_uri, scope)
    show_url(request.url)
    code = parse_callback(server.wait(), request.state)
    token = exchange_code(
        meta, http, client_id, server.redirect_uri, code, request.verifier, now(), as_json
    )
    store.save(key, token)
