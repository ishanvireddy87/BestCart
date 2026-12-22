"""Estimate a saved list's landed cost on every platform.

An order comes from one app, so each platform is priced for the whole list: its own prices,
its own fee schedule and offers, and the buyer's bank, memberships and first-order status.
All arithmetic is the pricing engine's; this module only gathers the inputs and ranks.
"""

from collections.abc import Mapping, Sequence

from pydantic import Field

from bestcart.catalog.models import Product
from bestcart.catalog.queries import available_listings
from bestcart.models import Cart, DomainModel, Fee, Item, Offer, PlatformQuote
from bestcart.money import format_inr
from bestcart.pricing import CostBreakdown, landed_cost

ALERT = "Add items from the same platform"


class PlatformTerms(DomainModel):
    """A platform's fee schedule and standing offers."""

    fees: tuple[Fee, ...] = ()
    offers: tuple[Offer, ...] = ()


class ListEntry(DomainModel):
    """A saved item: the product, how many, and the app it was added for."""

    product: Product
    quantity: int = Field(ge=1)
    platform: str


class Estimate(DomainModel):
    """One platform priced for the whole list, or the reason it cannot be."""

    platform: str
    complete: bool
    missing: tuple[str, ...] = ()
    problem: str | None = None
    total_paise: int | None = None
    breakdown: CostBreakdown | None = None


class Checkout(DomainModel):
    platforms_in_list: tuple[str, ...]
    same_platform: bool
    alert: str | None
    message: str
    estimates: tuple[Estimate, ...]
    best_platform: str | None = None
    best_total_paise: int | None = None


def _label(product: Product) -> str:
    return f"{product.name} {product.size_label}"


def estimate_platform(
    platform: str, entries: Sequence[ListEntry], terms: PlatformTerms | None, cart: Cart
) -> Estimate:
    """Price every entry on this platform at its current price, or say what is in the way."""
    if terms is None:
        return Estimate(
            platform=platform, complete=False, problem="no fee schedule for this platform"
        )
    items: list[Item] = []
    missing: list[str] = []
    for entry in entries:
        found = next(
            (item for item in available_listings(entry.product) if item.platform == platform),
            None,
        )
        if found is None:
            missing.append(_label(entry.product))
            continue
        items.append(
            Item(
                name=entry.product.name,
                size_label=entry.product.size_label,
                unit_price_paise=found.price_paise,
                quantity=entry.quantity,
            )
        )
    if missing:
        return Estimate(platform=platform, complete=False, missing=tuple(missing))
    quote = PlatformQuote(
        platform=platform,
        items=tuple(items),
        fees=terms.fees,
        offers=terms.offers,
        synthetic=True,
    )
    breakdown = landed_cost(quote, cart)
    return Estimate(
        platform=platform, complete=True, total_paise=breakdown.total_paise, breakdown=breakdown
    )


def _message(listed: tuple[str, ...], estimates: Sequence[Estimate], best: Estimate | None) -> str:
    if len(listed) == 1:
        where = listed[0]
        mine = next((estimate for estimate in estimates if estimate.platform == where), None)
        if mine is not None and mine.total_paise is not None:
            return f"All items are on {where}. Estimated total: {format_inr(mine.total_paise)}."
        return f"{where} cannot supply the whole list right now, so there is no estimate."
    if best is None or best.total_paise is None:
        return (
            "No single app has every item. "
            "Remove or swap items so the whole list can come from one app."
        )
    return (
        f"The cheapest single app with every item is {best.platform}, "
        f"an estimated {format_inr(best.total_paise)}."
    )


def check_list(
    entries: Sequence[ListEntry],
    platforms: Sequence[str],
    terms: Mapping[str, PlatformTerms],
    cart: Cart,
) -> Checkout:
    """Price the list on every platform; warn when its items sit on different apps."""
    if not entries:
        return Checkout(
            platforms_in_list=(),
            same_platform=True,
            alert=None,
            message="Your list is empty.",
            estimates=(),
        )
    listed = tuple(sorted({entry.platform for entry in entries}))
    estimates = sorted(
        (estimate_platform(name, entries, terms.get(name), cart) for name in platforms),
        key=lambda estimate: (
            estimate.total_paise is None,
            estimate.total_paise or 0,
            estimate.platform,
        ),
    )
    best = estimates[0] if estimates and estimates[0].total_paise is not None else None
    same = len(listed) == 1
    return Checkout(
        platforms_in_list=listed,
        same_platform=same,
        alert=None if same else ALERT,
        message=_message(listed, estimates, best),
        estimates=tuple(estimates),
        best_platform=None if best is None else best.platform,
        best_total_paise=None if best is None else best.total_paise,
    )
