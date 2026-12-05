"""Fixture-backed adapters: platforms whose data is synthetic JSON in data/fixtures/.

Each fixture file must declare "synthetic": true and a note on how the data was made, so
synthetic data can never be mistaken for a real quote. A platform built on this engine is
only a class with a name; the engine loads data/fixtures/<name>.json:

    class Swiggy(FixtureAdapter):
        name = "Swiggy"
"""

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from bestcart.adapters.base import (
    AdapterError,
    ListingNotFound,
    ListingUnavailable,
    PlatformAdapter,
)
from bestcart.models import Fee, Listing, Offer, OrderLine, PlatformQuote
from bestcart.money import Paise

# src/bestcart/adapters/fixture.py -> repository root -> data/fixtures
FIXTURE_DIR = Path(__file__).resolve().parents[3] / "data" / "fixtures"

_WORD = re.compile(r"[a-z0-9]+")


class FixtureError(AdapterError):
    """A fixture file is missing, malformed or not labeled synthetic."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FixtureListing(_Strict):
    listing_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    size_label: str | None = None
    unit_price_paise: Paise
    store: str | None = None
    available: bool = True


class FixtureFile(_Strict):
    """The schema of a fixture file. `synthetic` must be exactly true."""

    synthetic: Literal[True]
    note: str = Field(min_length=1)  # how the data was made
    platform: str = Field(min_length=1)
    listings: tuple[FixtureListing, ...] = Field(min_length=1)
    fees: tuple[Fee, ...] = ()
    offers: tuple[Offer, ...] = ()

    @model_validator(mode="after")
    def _listing_ids_are_unique(self) -> Self:
        ids = [listing.listing_id for listing in self.listings]
        duplicates = sorted({listing_id for listing_id in ids if ids.count(listing_id) > 1})
        if duplicates:
            raise ValueError(f"duplicate listing ids: {duplicates}")
        return self


def load_fixture(path: Path) -> FixtureFile:
    """Read and validate a fixture file. Any problem raises FixtureError."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise FixtureError(f"cannot read fixture {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise FixtureError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("synthetic") is not True:
        raise FixtureError(f'{path} must declare "synthetic": true')
    try:
        return FixtureFile.model_validate(raw)
    except ValidationError as exc:
        raise FixtureError(f"invalid fixture {path}: {exc}") from exc


class FixtureAdapter(PlatformAdapter):
    """A platform whose data comes from a synthetic fixture file.

    Subclasses set `name`. The file defaults to "<name lowercased>.json" in
    data/fixtures/; set `fixture_file` to override.
    """

    synthetic: ClassVar[bool] = True
    fixture_file: ClassVar[str | None] = None

    def __init__(self, fixture_dir: Path | None = None) -> None:
        file_name = self.fixture_file or f"{self.name.casefold()}.json"
        directory = FIXTURE_DIR if fixture_dir is None else fixture_dir
        data = load_fixture(directory / file_name)
        if data.platform != self.name:
            raise FixtureError(f"{file_name} is for {data.platform!r}, not {self.name!r}")
        self._data = data
        self._listings = tuple(
            Listing(platform=self.name, synthetic=True, **entry.model_dump())
            for entry in data.listings
        )
        self._by_id = {listing.listing_id: listing for listing in self._listings}

    def search(self, query: str, limit: int = 10) -> list[Listing]:
        """Rank listings by how many query words appear in the name or store.

        Ties break by listing id. A blank query browses in listing-id order.
        """
        if limit < 1:
            raise ValueError("limit must be at least 1")
        words = set(_WORD.findall(query.casefold()))
        if not words:
            browse = sorted(self._listings, key=lambda listing: listing.listing_id)
            return browse[:limit]
        scored = []
        for listing in self._listings:
            text = f"{listing.name} {listing.store or ''}".casefold()
            score = sum(1 for word in words if word in text)
            if score > 0:
                scored.append((-score, listing.listing_id, listing))
        scored.sort(key=lambda entry: entry[:2])
        return [listing for _, _, listing in scored[:limit]]

    def get_quote(self, lines: Sequence[OrderLine]) -> PlatformQuote:
        if not lines:
            raise ValueError("an order needs at least one line")
        items = []
        for line in lines:
            listing = self._by_id.get(line.listing_id)
            if listing is None:
                raise ListingNotFound(f"{self.name} has no listing {line.listing_id!r}")
            if not listing.available:
                raise ListingUnavailable(f"{listing.name!r} is not available on {self.name}")
            items.append(listing.to_item(line.quantity))
        return PlatformQuote(
            platform=self.name,
            items=tuple(items),
            fees=self._data.fees,
            offers=tuple(self.get_offers()),
            synthetic=True,
        )

    def get_offers(self) -> list[Offer]:
        return list(self._data.offers)
