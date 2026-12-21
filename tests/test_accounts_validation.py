"""Input checks for accounts."""

import pytest

from bestcart.accounts.validation import (
    check_password,
    clean_bank,
    clean_memberships,
    clean_name,
    normalise_email,
)


def test_emails_are_trimmed_and_lowercased() -> None:
    assert normalise_email("  Asha@Example.COM ") == "asha@example.com"


BAD_EMAILS = ["", "no-at-sign", "a@b", "a b@example.com", "x@" + "y" * 260 + ".com"]


@pytest.mark.parametrize("raw", BAD_EMAILS)
def test_bad_emails_are_refused(raw: str) -> None:
    with pytest.raises(ValueError, match="valid email"):
        normalise_email(raw)


def test_a_good_password_passes() -> None:
    check_password("correct horse battery", "asha@example.com")


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("short", "at least 10"),
        ("x" * 129, "at most 128"),
        ("Password123", "too easy"),
        ("asha@example.com", "too easy"),
    ],
)
def test_weak_passwords_are_refused(password: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        check_password(password, "asha@example.com")


def test_names_and_banks_are_tidied() -> None:
    assert clean_name("  Asha    K ") == "Asha K"
    assert clean_bank(None) is None
    assert clean_bank("   ") is None
    assert clean_bank(" HDFC ") == "hdfc"


def test_memberships_are_lowercased_deduplicated_and_ordered() -> None:
    assert clean_memberships(["Swiggy", " swiggy ", "", "Zepto"]) == ("swiggy", "zepto")


def test_too_many_or_too_long_memberships_are_refused() -> None:
    with pytest.raises(ValueError, match="at most 10"):
        clean_memberships([f"plan{n}" for n in range(11)])
    with pytest.raises(ValueError, match="too long"):
        clean_memberships(["x" * 31])
