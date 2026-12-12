"""Command line: register a client, then sign in to Instamart.

python -m bestcart.realdata.login_cli register
python -m bestcart.realdata.login_cli login
"""

import argparse
import os
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from bestcart.config import ConfigError
from bestcart.mcp_client.http import HttpFn, urllib_http
from bestcart.mcp_client.loopback import DEFAULT_PORT, CallbackServer, loopback_uri, sign_in
from bestcart.mcp_client.oauth import OAuthError, discover, register_client
from bestcart.mcp_client.pkce import StateMismatch
from bestcart.mcp_client.tokens import TokenStore
from bestcart.realdata.factory import CLIENT_VAR, SCOPE, TOKEN_KEY
from bestcart.realdata.instamart import INSTAMART_URL


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    http: HttpFn = urllib_http,
    store: TokenStore | None = None,
    open_browser: Callable[[str], object] = webbrowser.open,
    server_factory: Callable[[int], Any] = CallbackServer,
    out: Callable[[str], object] = print,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m bestcart.realdata.login_cli")
    parser.add_argument("command", choices=["register", "login"])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    source = os.environ if env is None else env
    try:
        if args.command == "register":
            meta = discover(INSTAMART_URL, http)
            client_id = register_client(
                meta, http, loopback_uri(args.port), "BestCart (personal, local)"
            )
            out(f"Registered. Add this line to your .env:\n{CLIENT_VAR}={client_id}")
            return 0
        client_id = source.get(CLIENT_VAR, "").strip()
        if not client_id:
            raise ConfigError(f"{CLIENT_VAR} is not set; run the register command first")

        def show(url: str) -> None:
            out(f"Opening your browser. If nothing happens, open this URL:\n{url}")
            open_browser(url)

        with server_factory(args.port) as server:
            tokens = TokenStore() if store is None else store
            sign_in(
                INSTAMART_URL,
                client_id,
                SCOPE,
                tokens,
                TOKEN_KEY,
                http,
                show,
                server,
                as_json=True,
            )
        out("Signed in. Token saved.")
        return 0
    except (OAuthError, ConfigError, StateMismatch, OSError) as exc:
        out(f"error: {exc}")
        return 1


if __name__ == "__main__":  # pragma: no cover
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    raise SystemExit(main())
