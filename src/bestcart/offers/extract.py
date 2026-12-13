"""Rule-based extraction of structured offer terms from free text.

Deterministic regexes, case- and whitespace-insensitive. An LLM may later read text the
rules cannot, but it will never price a basket: the pricing engine does that from the Offer
this module returns. Everything it is tested on is SYNTHETIC.
"""

import re
from datetime import date

from bestcart.models import FeeKind, Offer
from bestcart.money import bps_from_percent


class ExtractionError(ValueError):
    """The text does not contain enough to build an offer."""


_FLAGS = re.IGNORECASE
_AMOUNT = r"(?:rs\.?|inr|\u20b9)\s*(\d[\d,]*)"
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
_MONTH_NUMBER = {name: number for number, name in enumerate(_MONTHS.split("|"), start=1)}

_CODE = re.compile(r"offer\s+code:\s*([a-z0-9_-]+)", _FLAGS)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:off|instant\s+discount)", _FLAGS)
_CAP = re.compile(rf"(?:up\s+to|maximum\s+discount)\s*:?\s*{_AMOUNT}", _FLAGS)
_FLAT = re.compile(rf"{_AMOUNT}\s+(?:off|discount)\b", _FLAGS)
_MIN = re.compile(
    rf"(?:orders?\s+of\s+{_AMOUNT}\s+or\s+more"
    rf"|minimum\s+(?:order|cart)\s+value:?\s*{_AMOUNT})",
    _FLAGS,
)
_FIRST_ORDER = re.compile(r"\bfirst\s+order\b", _FLAGS)
_NO_STACK = re.compile(
    r"cannot\s+be\s+(?:combined|clubbed)|not\s+valid\s+along\s+with\s+other\s+offers", _FLAGS
)
_MEMBERS = re.compile(r"\bmembers\b", _FLAGS)

_WAIVERS = {
    fee: re.compile(
        rf"no\s+{fee}\s+(?:fee|charges?)|{fee}\s+(?:fee|charges?)\s+waived"
        + (r"|free\s+delivery" if fee == "delivery" else ""),
        _FLAGS,
    )
    for fee in ("delivery", "platform", "surge", "packaging")
}

BANK_ALIASES: dict[str, tuple[str, ...]] = {
    "hdfc": ("HDFC Bank", "HDFC"),
    "icici": ("ICICI Bank", "ICICI"),
    "axis": ("Axis Bank", "Axis"),
    "sbi": ("State Bank of India", "SBI"),
    "kotak": ("Kotak Mahindra Bank", "Kotak"),
    "hsbc": ("HSBC",),
    "yes": ("YES Bank",),
    "idfc": ("IDFC FIRST Bank", "IDFC FIRST", "IDFC"),
    "amex": ("American Express", "Amex"),
}
_BANK_PATTERNS = [
    (key, re.compile(r"\b" + r"\s+".join(map(re.escape, alias.split())) + r"\b", _FLAGS))
    for key, aliases in BANK_ALIASES.items()
    for alias in aliases
]

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DAY_MONTH_YEAR_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_DAY_MONTH_NAME = re.compile(rf"\b(\d{{1,2}})\s+({_MONTHS})[a-z]*\s+(\d{{4}})\b", _FLAGS)
_MONTH_NAME_DAY = re.compile(rf"\b({_MONTHS})[a-z]*\s+(\d{{1,2}}),\s*(\d{{4}})\b", _FLAGS)


def _paise(rupees: str) -> int:
    return int(rupees.replace(",", "")) * 100


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


_DATE_FORMS = (
    (_ISO, lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (_DAY_MONTH_YEAR_SLASH, lambda m: (int(m[3]), int(m[2]), int(m[1]))),
    (_DAY_MONTH_NAME, lambda m: (int(m[3]), _MONTH_NUMBER[m[2].lower()], int(m[1]))),
    (_MONTH_NAME_DAY, lambda m: (int(m[3]), _MONTH_NUMBER[m[1].lower()], int(m[2]))),
)


def find_dates(text: str) -> list[date]:
    """Every valid date in the text, in the order it appears, across four formats."""
    found: list[tuple[int, date]] = []
    for pattern, parse in _DATE_FORMS:
        for match in pattern.finditer(text):
            day = _safe_date(*parse(match))
            if day is not None:
                found.append((match.start(), day))
    return [day for _, day in sorted(found)]


def _find_bank(text: str) -> str | None:
    hits = [(m.start(), key) for key, pattern in _BANK_PATTERNS if (m := pattern.search(text))]
    return min(hits)[1] if hits else None


def extract_offer(text: str) -> Offer:
    """Build an Offer from offer text; ExtractionError if it has no code or no benefit."""
    code = _CODE.search(text)
    if code is None:
        raise ExtractionError("no offer code found")
    percent = _PERCENT.search(text)
    flat = None if percent else _FLAT.search(text)
    cap = _CAP.search(text)
    minimum = _MIN.search(text)
    bank = _find_bank(text)
    dates = find_dates(text)
    if _MEMBERS.search(text):
        kind = "membership"
    elif bank:
        kind = "bank"
    else:
        kind = "coupon"
    waived = sorted(fee for fee, pattern in _WAIVERS.items() if pattern.search(text))
    if not (percent or flat or waived):
        raise ExtractionError("no discount or fee waiver found")
    return Offer(
        code=code[1],
        kind=kind,
        percent_bps=bps_from_percent(percent[1]) if percent else None,
        flat_paise=_paise(flat[1]) if flat else None,
        max_discount_paise=_paise(cap[1]) if cap else None,
        min_order_paise=_paise(minimum[1] or minimum[2]) if minimum else 0,
        valid_from=dates[0] if len(dates) > 1 else None,
        valid_until=dates[-1] if dates else None,
        bank=bank if kind == "bank" else None,
        first_order_only=_FIRST_ORDER.search(text) is not None,
        stackable=_NO_STACK.search(text) is None,
        waives_fees=tuple(FeeKind(fee) for fee in waived),
    )
