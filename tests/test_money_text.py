"""Exact reading and display of money found in text: no floats, half-up rounding."""

import pytest

from bestcart.agent.explain import rupees as display
from bestcart.money import bps_from_percent, paise_from_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1,299.50", 129950), ("0.07", 7), ("19.99", 1999), ("12", 1200), ("1.005", 101), ("0", 0)],
)
def test_paise_from_text_is_exact(text: str, expected: int) -> None:
    assert paise_from_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("12.5", 1250), ("7", 700), ("0.07", 7), ("100", 10000), ("2.50", 250)],
)
def test_bps_from_percent_is_exact(text: str, expected: int) -> None:
    assert bps_from_percent(text) == expected


@pytest.mark.parametrize("bad", ["", "abc", "NaN", "Infinity"])
def test_unreadable_numbers_raise(bad: str) -> None:
    with pytest.raises(ValueError):
        paise_from_text(bad)


@pytest.mark.parametrize(
    ("paise", "expected"),
    [
        (1999, "Rs 19.99"),
        (5, "Rs 0.05"),
        (0, "Rs 0.00"),
        (123456, "Rs 1234.56"),
        (-150, "Rs -1.50"),
    ],
)
def test_display_uses_integer_arithmetic(paise: int, expected: str) -> None:
    assert display(paise) == expected
