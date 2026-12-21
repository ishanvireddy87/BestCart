"""Input checks for accounts. Each raises ValueError with a message that is safe to show."""

import re
from collections.abc import Iterable

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 10
MAX_PASSWORD = 128
MAX_MEMBERSHIPS = 10
MAX_MEMBERSHIP_NAME = 30
COMMON_PASSWORDS = frozenset(
    {"password", "password123", "1234567890", "qwertyuiop", "iloveyou123", "letmein1234"}
)


def normalise_email(raw: str) -> str:
    email = raw.strip().lower()
    if len(email) > 254 or not EMAIL_PATTERN.match(email):
        raise ValueError("enter a valid email address")
    return email


def check_password(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"use at least {MIN_PASSWORD} characters")
    if len(password) > MAX_PASSWORD:
        raise ValueError(f"use at most {MAX_PASSWORD} characters")
    if password.lower() in COMMON_PASSWORDS or password.lower() == email:
        raise ValueError("that password is too easy to guess")


def clean_name(raw: str) -> str:
    return " ".join(raw.split())


def clean_bank(raw: str | None) -> str | None:
    if raw is None:
        return None
    return raw.strip().lower() or None


def clean_memberships(raw: Iterable[str]) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for item in raw:
        name = item.strip().lower()
        if len(name) > MAX_MEMBERSHIP_NAME:
            raise ValueError("a membership name is too long")
        if name:
            seen[name] = None
    if len(seen) > MAX_MEMBERSHIPS:
        raise ValueError(f"choose at most {MAX_MEMBERSHIPS} memberships")
    return tuple(seen)
