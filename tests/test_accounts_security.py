"""Password hashing and session tokens."""

import pytest

from bestcart.accounts.security import (
    hash_password,
    hash_token,
    new_token,
    spend_time_like_a_check,
    verify_password,
)


def test_a_password_round_trips_and_a_wrong_one_fails() -> None:
    stored = hash_password("correct horse battery")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("correct horse batterz", stored)


def test_hashes_are_salted_and_never_contain_the_password() -> None:
    first = hash_password("the same password")
    second = hash_password("the same password")
    assert first != second
    assert "the same password" not in first
    assert first.startswith("scrypt$")


def test_a_chosen_salt_makes_the_hash_repeatable() -> None:
    salt = b"0123456789abcdef"
    assert hash_password("repeatable one", salt) == hash_password("repeatable one", salt)


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "plain text",
        "bcrypt$1$2$3$4$5",
        "scrypt$x$8$1$AAAA$AAAA",
        "scrypt$16384$8$1$!!!$AAAA",
        "scrypt$16384$8$1$AAAA$",
        "scrypt$1073741824$8$1$AAAA$AAAA",
    ],
)
def test_a_malformed_stored_hash_is_a_no_not_a_crash(stored: str) -> None:
    assert verify_password("anything at all", stored) is False


def test_the_decoy_check_runs_without_error() -> None:
    assert spend_time_like_a_check("whatever") is None


def test_tokens_are_long_unique_and_stored_only_as_a_hash() -> None:
    first, second = new_token(), new_token()
    assert first != second
    assert len(first) >= 40
    digest = hash_token(first)
    assert digest == hash_token(first)
    assert digest != first
    assert len(digest) == 64
