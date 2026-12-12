"""Builds the real Instamart adapter from environment settings and a saved sign-in."""

import os
import time
from collections.abc import Callable, Mapping

from bestcart.config import ConfigError
from bestcart.mcp_client.client import INSTAMART_TOOLS, McpClient
from bestcart.mcp_client.http import HttpFn, urllib_http
from bestcart.mcp_client.oauth import bearer_provider, discover
from bestcart.mcp_client.tokens import TokenStore
from bestcart.realdata.instamart import INSTAMART_URL, InstamartAdapter, settings_from_env

CLIENT_VAR = "BESTCART_INSTAMART_CLIENT_ID"
TOKEN_KEY = "instamart"
SCOPE = "mcp:tools"


def build_instamart(
    env: Mapping[str, str] | None = None,
    http: HttpFn = urllib_http,
    store: TokenStore | None = None,
    clock: Callable[[], float] = time.time,
) -> InstamartAdapter:
    """Needs settings, a client id and a saved sign-in. Makes one metadata request."""
    source = os.environ if env is None else env
    settings = settings_from_env(source)
    client_id = source.get(CLIENT_VAR, "").strip()
    if not client_id:
        raise ConfigError(
            f"{CLIENT_VAR} is not set; run: python -m bestcart.realdata.login_cli register"
        )
    meta = discover(INSTAMART_URL, http)
    tokens = TokenStore() if store is None else store
    provider = bearer_provider(tokens, TOKEN_KEY, meta, http, client_id, clock, as_json=True)
    client = McpClient(INSTAMART_URL, provider, http, INSTAMART_TOOLS)
    return InstamartAdapter(client, settings)
