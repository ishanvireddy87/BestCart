"""Request and response shapes for the saved list and the checkout check."""

from pydantic import Field

from bestcart.api.schemas import DiscountOut, FeeOut, SkippedOut
from bestcart.db.lists import MAX_QUANTITY
from bestcart.models import DomainModel


class AddItemRequest(DomainModel):
    product_id: str = Field(min_length=1, max_length=120)
    platform: str = Field(min_length=1, max_length=50)
    quantity: int = Field(default=1, ge=1, le=MAX_QUANTITY)


class ChangeItemRequest(DomainModel):
    quantity: int | None = Field(default=None, ge=1, le=MAX_QUANTITY)
    platform: str | None = Field(default=None, min_length=1, max_length=50)


class ListItemOut(DomainModel):
    id: int
    product_id: str
    name: str
    size_label: str
    platform: str
    price_paise: int  # the price when it was added
    quantity: int
    line_total_paise: int  # price when added times quantity
    current_price_paise: int | None = None  # today's price on that app
    available: bool = False  # can be ordered on that app today


class ListOut(DomainModel):
    synthetic: bool
    items: tuple[ListItemOut, ...] = ()
    count: int = 0  # units in the list, for the cart icon
    saved_total_paise: int = 0


class EstimateOut(DomainModel):
    platform: str
    complete: bool
    missing: tuple[str, ...] = ()
    problem: str | None = None
    total_paise: int | None = None
    items_subtotal_paise: int | None = None
    fees_total_paise: int | None = None
    discounts_total_paise: int | None = None
    fees: tuple[FeeOut, ...] = ()
    discounts: tuple[DiscountOut, ...] = ()
    skipped_offers: tuple[SkippedOut, ...] = ()
    cheapest: bool = False
    extra_paise: int | None = None  # more than the cheapest complete app


class CheckoutSettingsOut(DomainModel):
    bank: str | None = None
    memberships: tuple[str, ...] = ()
    first_order: bool = False


class CheckoutOut(DomainModel):
    synthetic: bool
    note: str
    alert: str | None = None
    same_platform: bool
    message: str
    list_platforms: tuple[str, ...] = ()
    estimates: tuple[EstimateOut, ...] = ()
    best_platform: str | None = None
    best_total_paise: int | None = None
    settings: CheckoutSettingsOut
    warnings: tuple[str, ...] = ()
