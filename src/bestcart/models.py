"""Domain models: what an app is offering (PlatformQuote) and who is buying (Cart).

All money is integer paise and all rates are basis points; see bestcart.money.
Models are frozen and reject unknown fields, so bad data fails loudly at the edge.
"""

from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bestcart.money import BasisPoints, Paise


def _normalize(text: str | None) -> str | None:
    """Trim and casefold names so "HDFC" and " hdfc " compare equal."""
    return None if text is None else text.strip().casefold()


class DomainModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FeeKind(StrEnum):
    DELIVERY = "delivery"
    PLATFORM = "platform"
    PACKAGING = "packaging"
    SURGE = "surge"
    TAX = "tax"


class OfferKind(StrEnum):
    COUPON = "coupon"
    BANK = "bank"
    MEMBERSHIP = "membership"


class Item(DomainModel):
    """One priced line on a platform: a product, its unit price and a quantity."""

    name: str = Field(min_length=1)
    size_label: str | None = None
    unit_price_paise: Paise
    quantity: int = Field(default=1, ge=1)

    @property
    def line_total_paise(self) -> int:
        return self.unit_price_paise * self.quantity


class Fee(DomainModel):
    """A charge shown by the platform. It is waived once the items subtotal reaches
    free_above_paise (for example, free delivery above Rs 199)."""

    kind: FeeKind
    amount_paise: Paise
    free_above_paise: Paise | None = None


class Offer(DomainModel):
    """A coupon, bank offer or membership perk, with the rules that limit it.

    Benefit: percent_bps or flat_paise (not both), capped by max_discount_paise,
    and/or a list of fee kinds it waives (for example free delivery).
    """

    code: str = Field(min_length=1)
    kind: OfferKind
    description: str = ""
    percent_bps: BasisPoints | None = None
    flat_paise: Paise | None = None
    max_discount_paise: Paise | None = None
    min_order_paise: Paise = 0
    valid_from: date | None = None  # inclusive
    valid_until: date | None = None  # inclusive
    bank: str | None = None
    first_order_only: bool = False
    stackable: bool = True
    waives_fees: tuple[FeeKind, ...] = ()

    @field_validator("bank")
    @classmethod
    def _normalize_bank(cls, value: str | None) -> str | None:
        return _normalize(value)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.percent_bps is not None and self.flat_paise is not None:
            raise ValueError("an offer cannot have both percent_bps and flat_paise")
        if self.percent_bps is None and self.flat_paise is None and not self.waives_fees:
            raise ValueError("an offer must give a discount or waive a fee")
        if self.valid_from and self.valid_until and self.valid_from > self.valid_until:
            raise ValueError("valid_from must not be after valid_until")
        if self.kind is OfferKind.BANK and not self.bank:
            raise ValueError("a bank offer must name its bank")
        return self


class PlatformQuote(DomainModel):
    """Everything one platform shows for the items: prices, fees and offers.

    synthetic marks fixture data so it can never be mistaken for a real quote.
    """

    platform: str = Field(min_length=1)
    items: tuple[Item, ...] = Field(min_length=1)
    fees: tuple[Fee, ...] = ()
    offers: tuple[Offer, ...] = ()
    synthetic: bool = False

    @property
    def items_subtotal_paise(self) -> int:
        return sum(item.line_total_paise for item in self.items)


class Cart(DomainModel):
    """The buyer's context, not a list of items: who is buying, with which card, and when.

    Pricing is a pure function of (PlatformQuote, Cart). as_of is passed in explicitly,
    so results never depend on today's date.
    """

    as_of: date
    bank: str | None = None
    is_first_order: bool = False
    memberships: frozenset[str] = frozenset()

    @field_validator("bank")
    @classmethod
    def _normalize_bank(cls, value: str | None) -> str | None:
        return _normalize(value)

    @field_validator("memberships")
    @classmethod
    def _normalize_memberships(cls, value: frozenset[str]) -> frozenset[str]:
        return frozenset(name.strip().casefold() for name in value)


class Listing(DomainModel):
    """One product as a platform lists it in search results.

    synthetic marks fixture data so it can never be mistaken for a real listing.
    """

    platform: str = Field(min_length=1)
    listing_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    size_label: str | None = None
    unit_price_paise: Paise
    store: str | None = None  # the restaurant or store the item is sold by
    available: bool = True
    synthetic: bool = False

    def to_item(self, quantity: int = 1) -> Item:
        """Turn this listing into a priced line for a quote."""
        return Item(
            name=self.name,
            size_label=self.size_label,
            unit_price_paise=self.unit_price_paise,
            quantity=quantity,
        )


class OrderLine(DomainModel):
    """What the buyer wants priced on one platform: a listing and how many."""

    listing_id: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
