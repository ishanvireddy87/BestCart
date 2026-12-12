"""OAuth 2.1 authorization-code flow with PKCE for a remote MCP server.

Every step takes an injected HTTP callable, so it is testable offline.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from bestcart.mcp_client.http import HttpFn, check_url
from bestcart.mcp_client.pkce import challenge_s256, check_state, new_state, new_verifier
from bestcart.mcp_client.tokens import Token, TokenStore


class OAuthError(Exception):
    """Sign-in failed or the server's answer was not acceptable."""


@dataclass(frozen=True)
class ServerMetadata:
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: str | None = None


@dataclass(frozen=True)
class AuthRequest:
    url: str  # open this in the browser
    state: str  # keep: checked against the callback
    verifier: str  # keep: sent when exchanging the code


def _json_object(text: str, what: str) -> dict[str, Any]:
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OAuthError(f"{what} was not valid JSON") from exc
    if not isinstance(doc, dict):
        raise OAuthError(f"{what} was not a JSON object")
    return doc


def discover(server_url: str, http: HttpFn) -> ServerMetadata:
    """Read the server's OAuth metadata. Refuses a server that does not advertise PKCE S256."""
    parts = urlparse(server_url)
    url = f"{parts.scheme}://{parts.netloc}/.well-known/oauth-authorization-server"
    response = http("GET", url, {"Accept": "application/json"}, None)
    if response.status != 200:
        raise OAuthError(f"metadata request returned HTTP {response.status}")
    doc = _json_object(response.body, "server metadata")
    methods = doc.get("code_challenge_methods_supported")
    if not isinstance(methods, list) or "S256" not in methods:
        raise OAuthError("server does not advertise PKCE S256; refusing to sign in")
    authorize, token = doc.get("authorization_endpoint"), doc.get("token_endpoint")
    if not isinstance(authorize, str) or not isinstance(token, str):
        raise OAuthError("server metadata is missing an endpoint")
    check_url(authorize)
    check_url(token)
    registration = doc.get("registration_endpoint")
    if registration is not None:
        if not isinstance(registration, str):
            raise OAuthError("server metadata has an invalid registration_endpoint")
        check_url(registration)
    return ServerMetadata(authorize, token, registration)


def register_client(meta: ServerMetadata, http: HttpFn, redirect_uri: str, client_name: str) -> str:
    """Dynamic Client Registration (RFC 7591) as a public client. Returns the client_id."""
    if not meta.registration_endpoint:
        raise OAuthError("server advertises no registration endpoint; set the client id by hand")
    body = {
        "client_name": client_name,
        "redirect_uris": [redirect_uri],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    response = http("POST", meta.registration_endpoint, headers, json.dumps(body).encode("utf-8"))
    if response.status not in (200, 201):
        raise OAuthError(f"registration returned HTTP {response.status}")
    client_id = _json_object(response.body, "registration response").get("client_id")
    if not isinstance(client_id, str) or not client_id:
        raise OAuthError("registration response had no client_id")
    return client_id


def start_authorization(
    meta: ServerMetadata, client_id: str, redirect_uri: str, scope: str | None = None
) -> AuthRequest:
    verifier, state = new_verifier(), new_state()
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": challenge_s256(verifier),
        "code_challenge_method": "S256",
    }
    if scope:
        params["scope"] = scope
    return AuthRequest(f"{meta.authorization_endpoint}?{urlencode(params)}", state, verifier)


def parse_callback(callback_url: str, expected_state: str) -> str:
    """Return the authorization code from the redirect URL, after checking the state."""
    query = parse_qs(urlparse(callback_url).query)
    check_state(expected_state, query.get("state", [""])[0])
    if "error" in query:
        raise OAuthError(f"authorization failed: {query['error'][0]}")
    code = query.get("code", [""])[0]
    if not code:
        raise OAuthError("callback had no authorization code")
    return code


def _token_request(
    meta: ServerMetadata, http: HttpFn, fields: dict[str, str], as_json: bool
) -> dict[str, Any]:
    if as_json:
        content_type, body = "application/json", json.dumps(fields)
    else:
        content_type, body = "application/x-www-form-urlencoded", urlencode(fields)
    headers = {"Content-Type": content_type, "Accept": "application/json"}
    response = http("POST", meta.token_endpoint, headers, body.encode("utf-8"))
    if response.status != 200:
        raise OAuthError(f"token endpoint returned HTTP {response.status}")
    return _json_object(response.body, "token response")


def _to_token(doc: dict[str, Any], now: float, fallback_refresh: str | None) -> Token:
    access = doc.get("access_token")
    if not isinstance(access, str) or not access:
        raise OAuthError("token response had no access_token")
    refresh_token = doc.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        refresh_token = fallback_refresh
    expires_in = doc.get("expires_in")
    expires_at = now + float(expires_in) if isinstance(expires_in, int | float) else None
    return Token(access, refresh_token, expires_at)


def exchange_code(
    meta: ServerMetadata,
    http: HttpFn,
    client_id: str,
    redirect_uri: str,
    code: str,
    verifier: str,
    now: float,
    as_json: bool = False,
) -> Token:
    doc = _token_request(
        meta,
        http,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": verifier,
        },
        as_json,
    )
    return _to_token(doc, now, None)


def refresh(
    meta: ServerMetadata,
    http: HttpFn,
    client_id: str,
    token: Token,
    now: float,
    as_json: bool = False,
) -> Token:
    if not token.refresh_token:
        raise OAuthError("token expired and there is no refresh token; sign in again")
    doc = _token_request(
        meta,
        http,
        {
            "grant_type": "refresh_token",
            "refresh_token": token.refresh_token,
            "client_id": client_id,
        },
        as_json,
    )
    return _to_token(doc, now, token.refresh_token)


def bearer_provider(
    store: TokenStore,
    key: str,
    meta: ServerMetadata,
    http: HttpFn,
    client_id: str,
    clock: Callable[[], float] = time.time,
    as_json: bool = False,
) -> Callable[[], str]:
    """A function that returns a valid access token, refreshing and saving it when needed."""

    def provide() -> str:
        token = store.load(key)
        if token is None:
            raise OAuthError("not signed in")
        now = clock()
        if token.expired(now):
            token = refresh(meta, http, client_id, token, now, as_json)
            store.save(key, token)
        return token.access_token

    return provide
