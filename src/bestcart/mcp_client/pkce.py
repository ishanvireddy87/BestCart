"""PKCE (RFC 7636) helpers: code verifier, S256 challenge and the OAuth state check."""

import base64
import hashlib
import hmac
import re
import secrets

_VERIFIER = re.compile(r"[A-Za-z0-9\-._~]{43,128}")


class StateMismatch(Exception):
    """The OAuth state in the callback is not the one we sent."""


def new_verifier() -> str:
    """A random 86-character code verifier."""
    return secrets.token_urlsafe(64)


def challenge_s256(verifier: str) -> str:
    """BASE64URL(SHA256(verifier)) without padding."""
    if not _VERIFIER.fullmatch(verifier):
        raise ValueError("code verifier must be 43-128 characters of A-Z a-z 0-9 - . _ ~")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def new_state() -> str:
    """A random value that ties the callback to this sign-in attempt."""
    return secrets.token_urlsafe(32)


def check_state(expected: str, received: str) -> None:
    """Raise StateMismatch unless the two values are equal and non-empty."""
    same = hmac.compare_digest(expected.encode("utf-8"), received.encode("utf-8"))
    if not expected or not same:
        raise StateMismatch("OAuth state does not match; the response may be forged")
