"""Tests for the exact money helpers."""

import pytest

from bestcart.money import format_inr, percent_of, rupees


def test_rupees_parses_whole_and_decimal_amounts() -> None:
    assert rupees(249) == 24_900
    assert rupees("249") == 24_900
    assert rupees("249.5") == 24_950
    assert rupees("0.05") == 5


def test_rupees_rejects_more_than_two_decimals() -> None:
    with pytest.raises(ValueError, match="decimal places"):
        rupees("1.005")


@pytest.mark.parametrize("bad", ["abc", "", "NaN", "Infinity"])
def test_rupees_rejects_invalid_strings(bad: str) -> None:
    with pytest.raises(ValueError):
        rupees(bad)


@pytest.mark.parametrize("bad", [1.5, True])
def test_rupees_rejects_floats_and_bools(bad: object) -> None:
    with pytest.raises(TypeError):
        rupees(bad)


@pytest.mark.parametrize(
    ("amount", "bps", "expected"),
    [
        (10_000, 500, 500),  # 5% of Rs 100
        (100, 250, 3),  # 2.5 paise rounds half up
        (99, 250, 2),  # 2.475 paise rounds down
        (0, 1_000, 0),
        (12_345, 0, 0),
        (12_345, 10_000, 12_345),
    ],
)
def test_percent_of_rounds_half_up(amount: int, bps: int, expected: int) -> None:
    assert percent_of(amount, bps) == expected


def test_percent_of_rejects_negative_inputs() -> None:
    with pytest.raises(ValueError):
        percent_of(-1, 100)
    with pytest.raises(ValueError):
        percent_of(100, -1)


@pytest.mark.parametrize(
    ("paise", "text"),
    [
        (0, "\u20b90.00"),
        (5, "\u20b90.05"),
        (24_950, "\u20b9249.50"),
        (99_900, "\u20b9999.00"),
        (100_000, "\u20b91,000.00"),
        (10_000_000, "\u20b91,00,000.00"),
        (123_456_700, "\u20b912,34,567.00"),
        (-2_500, "-\u20b925.00"),
    ],
)
def test_format_inr_uses_indian_grouping(paise: int, text: str) -> None:
    assert format_inr(paise) == text
