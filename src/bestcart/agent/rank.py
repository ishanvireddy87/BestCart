"""Pricing and ranking logic: one quote per platform, landed cost from the pricing engine."""

from collections.abc import Sequence
from datetime import date

from bestcart.adapters.base import AdapterError, PlatformAdapter
from bestcart.agent.state import LineMatch, ParsedRequest, PlatformResult, SavedSettings
from bestcart.models import Cart, OrderLine
from bestcart.pricing import landed_cost


def cart_for_request(
    parsed: ParsedRequest, as_of: date, saved: SavedSettings | None = None
) -> Cart:
    """The buyer's context for the pricing engine, with bank and memberships normalised.

    What the request says wins. Saved settings fill only what it left out: a bank, a set of
    memberships, or first-order offers (a request cannot say "not my first order").
    """
    bank = parsed.bank or (saved.bank if saved else None)
    memberships = parsed.memberships or (saved.memberships if saved else frozenset())
    return Cart(
        as_of=as_of,
        bank=bank.strip().casefold() if bank else None,
        is_first_order=parsed.is_first_order or bool(saved and saved.first_order),
        memberships=frozenset(name.strip().casefold() for name in memberships),
    )


def saved_settings_note(parsed: ParsedRequest, saved: SavedSettings | None) -> str | None:
    """A sentence naming the saved settings that were used, or None when none were."""
    if saved is None:
        return None
    used: list[str] = []
    if not parsed.bank and saved.bank:
        used.append(f"{saved.bank.strip()} card")
    if not parsed.memberships and saved.memberships:
        names = ", ".join(sorted(name.strip() for name in saved.memberships))
        used.append(f"{names} membership")
    if not parsed.is_first_order and saved.first_order:
        used.append("first-order offers")
    return f"Used your saved settings: {', '.join(used)}." if used else None


def order_lines(matches: Sequence[LineMatch], platform: str) -> tuple[list[OrderLine], list[str]]:
    """The platform's order lines for the basket, and the names of lines it cannot supply."""
    lines: list[OrderLine] = []
    missing: list[str] = []
    for match in matches:
        found = match.listings.get(platform)
        if found is None:
            missing.append(match.line.name)
        else:
            lines.append(OrderLine(listing_id=found.listing_id, quantity=match.line.quantity))
    return lines, missing


def price_platform(
    platform: str, adapter: PlatformAdapter, matches: Sequence[LineMatch], cart: Cart
) -> PlatformResult:
    """Quote and price the whole basket on one platform, or say why that is not possible."""
    synthetic = adapter.synthetic
    lines, missing = order_lines(matches, platform)
    if missing:
        return PlatformResult(platform=platform, missing=tuple(missing), synthetic=synthetic)
    try:
        breakdown = landed_cost(adapter.get_quote(lines), cart)
    except AdapterError as exc:
        return PlatformResult(platform=platform, problem=str(exc), synthetic=synthetic)
    return PlatformResult(
        platform=platform,
        total_paise=breakdown.total_paise,
        breakdown=breakdown,
        synthetic=synthetic,
    )


def rank_results(results: Sequence[PlatformResult]) -> list[PlatformResult]:
    """Complete platforms cheapest first (ties by name), then the unpriced ones by name."""
    return sorted(
        results,
        key=lambda result: (result.total_paise is None, result.total_paise or 0, result.platform),
    )
