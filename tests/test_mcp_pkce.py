import pytest

from bestcart.mcp_client.pkce import (
    StateMismatch,
    challenge_s256,
    check_state,
    new_state,
    new_verifier,
)


def test_rfc7636_appendix_b_vector():
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert challenge_s256(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_new_verifier_is_valid_and_unique():
    first, second = new_verifier(), new_verifier()
    assert first != second
    assert 43 <= len(first) <= 128
    challenge_s256(first)


@pytest.mark.parametrize("bad", ["", "short", "a" * 129, "a" * 42 + " "])
def test_bad_verifier_is_rejected(bad):
    with pytest.raises(ValueError):
        challenge_s256(bad)


def test_state_is_random():
    assert new_state() != new_state()


def test_check_state_accepts_equal_values():
    check_state("abc", "abc")


@pytest.mark.parametrize(("expected", "received"), [("abc", "abd"), ("abc", ""), ("", "")])
def test_check_state_rejects_mismatch_and_empty(expected, received):
    with pytest.raises(StateMismatch):
        check_state(expected, received)
