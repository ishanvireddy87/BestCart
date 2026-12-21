"""Password hashing and session tokens, using only the standard library."""

import base64
import hashlib
import hmac
import os
import secrets
from functools import cache

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
KEY_BYTES = 32
MAX_MEMORY = 64 * 1024 * 1024


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _derive(password: str, salt: bytes, n: int, r: int, p: int, size: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=size, maxmem=MAX_MEMORY
    )


def hash_password(password: str, salt: bytes | None = None) -> str:
    """A self-describing hash: scheme, cost settings, salt and key. A fresh salt by default."""
    salt = os.urandom(16) if salt is None else salt
    key = _derive(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P, KEY_BYTES)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(key)}"


def verify_password(password: str, stored: str) -> bool:
    """True only for the right password. A malformed stored value is a no, never a crash."""
    try:
        scheme, n, r, p, salt, key = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(key, validate=True)
        actual = _derive(
            password, base64.b64decode(salt, validate=True), int(n), int(r), int(p), len(expected)
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


@cache
def _decoy_hash() -> str:
    return hash_password("a decoy so that unknown accounts take as long as wrong passwords")


def spend_time_like_a_check(password: str) -> None:
    """Do the same work as a real check, so timing does not reveal which emails have accounts."""
    verify_password(password, _decoy_hash())


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only this hash is stored, so a copy of the database cannot be used to sign in."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
