"""Exact money helpers.

Amounts are integer paise (1 INR = 100 paise) and rates are integer basis points
(1 bp = 0.01%), so every price calculation is exact and reproducible. No floats.
"""

from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import Field

# A non-negative amount in paise.
Paise = Annotated[int, Field(ge=0)]

# A rate in basis points: 0 to 10,000 (0% to 100%).
BasisPoints = Annotated[int, Field(ge=0, le=10_000)]


def rupees(amount: str | int) -> int:
    """Convert a rupee amount such as "249.50" to integer paise (24950).

    Floats are rejected on purpose: 0.1 + 0.2 style errors must never reach a price.
    More than two decimal places is an error, not a silent rounding.
    """
    if isinstance(amount, float | bool):
        raise TypeError(f"amount must be str or int, got {type(amount).__name__}")
    try:
        paise = Decimal(amount) * 100
    except InvalidOperation:
        raise ValueError(f"not a valid amount: {amount!r}") from None
    if not paise.is_finite():
        raise ValueError(f"not a finite amount: {amount!r}")
    if paise != paise.to_integral_value():
        raise ValueError(f"{amount!r} has more than 2 decimal places")
    return int(paise)


def percent_of(amount_paise: int, rate_bps: int) -> int:
    """Return amount * rate in whole paise, rounded half up.

    Example: 5% (500 bps) of 10,000 paise is 500 paise.
    """
    if amount_paise < 0 or rate_bps < 0:
        raise ValueError("amount and rate must be non-negative")
    return (amount_paise * rate_bps + 5_000) // 10_000


def _group_indian(n: int) -> str:
    """Format a non-negative integer with Indian digit grouping: 1234567 -> 12,34,567."""
    digits = str(n)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.append(head[-2:])
        head = head[:-2]
    groups.append(head)
    return ",".join([*reversed(groups), tail])


def format_inr(amount_paise: int) -> str:
    """Display paise as rupees, e.g. 24950 -> "₹249.50" (Indian digit grouping)."""
    whole, fraction = divmod(abs(amount_paise), 100)
    sign = "-" if amount_paise < 0 else ""
    return f"{sign}\u20b9{_group_indian(whole)}.{fraction:02d}"
