"""Typed request and response shapes for the HTTP API. Money is integer paise throughout."""

from datetime import date
from typing import Literal

from pydantic import Field

from bestcart.models import DomainModel


class FeeOut(DomainModel):
    kind: str
    listed_paise: int
    charged_paise: int
    waived_reason: str | None = None


class DiscountOut(DomainModel):
    code: str
    kind: str
    amount_paise: int


class SkippedOut(DomainModel):
    code: str
    reason: str


class PlatformOut(DomainModel):
    """One platform's outcome: a full landed-cost breakdown, or why it could not be priced."""

    platform: str
    synthetic: bool
    complete: bool
    total_paise: int | None = None
    items_subtotal_paise: int | None = None
    fees_total_paise: int | None = None
    discounts_total_paise: int | None = None
    fees: tuple[FeeOut, ...] = ()
    discounts: tuple[DiscountOut, ...] = ()
    skipped_offers: tuple[SkippedOut, ...] = ()
    missing: tuple[str, ...] = ()
    problem: str | None = None


class DataOut(DomainModel):
    """Which platforms in a ranking are live and which are synthetic fixtures."""

    live: tuple[str, ...] = ()
    synthetic: tuple[str, ...] = ()


class PlatformInfo(DomainModel):
    platform: str
    synthetic: bool


class CompareRequest(DomainModel):
    request_text: str = Field(min_length=1, max_length=500)
    as_of: date | None = None


class AnswerRequest(DomainModel):
    answer: str = Field(min_length=1, max_length=200)


class CompareResponse(DomainModel):
    status: Literal["done", "needs_clarification", "error"]
    thread_id: str | None = None
    ranking: tuple[PlatformOut, ...] = ()
    explanation: str | None = None
    explanation_source: str | None = None
    warnings: tuple[str, ...] = ()
    data: DataOut = Field(default_factory=DataOut)
    question: str | None = None
    options: tuple[str, ...] = ()
    error: str | None = None
    history_id: int | None = None


class SignupRequest(DomainModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    display_name: str = Field(default="", max_length=80)


class LoginRequest(DomainModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class SettingsRequest(DomainModel):
    display_name: str = Field(default="", max_length=80)
    theme: Literal["system", "light", "dark"] = "system"
    bank: str | None = Field(default=None, max_length=40)
    memberships: tuple[str, ...] = Field(default=(), max_length=50)
    first_order: bool = False


class DeleteAccountRequest(DomainModel):
    password: str = Field(min_length=1, max_length=200)


class UserOut(DomainModel):
    id: int
    email: str
    display_name: str
    theme: Literal["system", "light", "dark"]
    bank: str | None = None
    memberships: tuple[str, ...] = ()
    first_order: bool = False


class MeOut(DomainModel):
    """Who is signed in. `enabled` is false when this server has no accounts set up."""

    enabled: bool
    user: UserOut | None = None


class ProductSummary(DomainModel):
    id: str
    name: str
    brand: str
    size_label: str
    section: str
    from_price_paise: int | None = None
    cheapest_platform: str | None = None
    available_on: int = 0


class SectionOut(DomainModel):
    id: str
    name: str
    products: tuple[ProductSummary, ...] = ()


class CatalogOut(DomainModel):
    synthetic: bool
    note: str
    sections: tuple[SectionOut, ...] = ()


class PlatformPriceOut(DomainModel):
    platform: str
    listing_id: str
    price_paise: int
    available: bool
    extra_paise: int | None = None
    cheapest: bool = False
    synthetic: bool


class ProductCompareOut(DomainModel):
    product: ProductSummary
    prices: tuple[PlatformPriceOut, ...] = ()
