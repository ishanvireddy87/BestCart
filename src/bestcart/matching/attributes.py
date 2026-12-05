"""Rule-based extraction of brand, size and pack count from a product listing.

Sizes are normalised to integer base units (ml or g) so that "1 L", "1000ml" and
"1 Ltr" compare equal. Brand detection uses a small lexicon, so unknown brands are
returned as None rather than guessed.
"""

import re
from decimal import Decimal
from typing import Literal

from pydantic import Field

from bestcart.models import DomainModel

# alias (normalised text) -> canonical brand
BRANDS: dict[str, str] = {
    "willy wonka": "wonka",
    "wonka": "wonka",
    "amul": "amul",
    "coca cola": "coca cola",
    "cocacola": "coca cola",
    "lays": "lays",
    "cadbury": "cadbury",
    "maggi": "maggi",
    "mother dairy": "mother dairy",
    "kwality walls": "kwality walls",
    "britannia": "britannia",
    "real fruit power": "real fruit power",
    "tropicana": "tropicana",
}

_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|grams?|gm|g|ml|litres?|liters?|ltrs?|l)\b")
_PACK_OF = re.compile(r"\bpack of (\d+)\b")
_N_PACK = re.compile(r"\b(\d+)\s*pack\b")


class Attributes(DomainModel):
    """What can be read from a listing's text. None means 'not found', never a guess."""

    brand: str | None = None
    quantity: int | None = Field(default=None, ge=0)
    unit: Literal["ml", "g"] | None = None
    pack_count: int = Field(default=1, ge=1)


def normalize(text: str) -> str:
    """Lowercase, drop apostrophes, turn other punctuation into spaces."""
    text = text.casefold().replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9.]+", " ", text).strip()


def _to_base(value: str, unit: str) -> tuple[int, Literal["ml", "g"]]:
    amount = Decimal(value)
    if unit == "ml":
        return round(amount), "ml"
    if unit[0] == "l":
        return round(amount * 1000), "ml"
    if unit == "kg":
        return round(amount * 1000), "g"
    return round(amount), "g"


def _find_brand(text: str) -> str | None:
    best: tuple[tuple[int, int], str] | None = None
    for alias, canonical in BRANDS.items():
        match = re.search(rf"\b{re.escape(alias)}\b", text)
        if match and (best is None or (match.start(), -len(alias)) < best[0]):
            best = ((match.start(), -len(alias)), canonical)
    return best[1] if best else None


def extract_attributes(name: str, size_label: str | None = None) -> Attributes:
    """Extract brand, size (in ml or g) and pack count from a listing's name and size label."""
    text = normalize(f"{name} {size_label or ''}")
    size = _SIZE.search(text)
    quantity, unit = _to_base(size.group(1), size.group(2)) if size else (None, None)
    pack = _PACK_OF.search(text) or _N_PACK.search(text)
    return Attributes(
        brand=_find_brand(text),
        quantity=quantity,
        unit=unit,
        pack_count=int(pack.group(1)) if pack else 1,
    )
