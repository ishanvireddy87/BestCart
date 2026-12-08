"""Deterministic landed-cost calculator.

No LLM, no randomness, no clock: the result depends only on the quote and the cart.
Money is integer paise (see bestcart.money).

Offer rules:
- Eligibility: validity window (inclusive), minimum order, bank, first order, membership.
- Discount: percent or flat amount of the items subtotal, capped by max_discount_paise.
- Perks: an offer can waive whole fee kinds. Perk-only offers apply whenever they are
  eligible; offers that also give a discount apply their waiver whenever they are in the
  chosen combination, even if their discount is clamped away.
- Stacking: stackable offers combine; a non-stackable offer applies alone. The valid
  combination with the lowest landed cost wins; ties go to the stackable group.
- Discounts never exceed the items subtotal, and fees are never discounted.
"""

from typing import NamedTuple

from bestcart.models import Cart, DomainModel, Fee, FeeKind, Offer, OfferKind, PlatformQuote
from bestcart.money import Paise, format_inr, percent_of


class FeeLine(DomainModel):
    """One fee as the platform lists it and as it is actually charged."""

    kind: FeeKind
    listed_paise: Paise
    charged_paise: Paise
    waived_reason: str | None = None

    @property
    def waived(self) -> bool:
        return self.waived_reason is not None


class DiscountLine(DomainModel):
    """One offer that was applied, and how much it took off."""

    code: str
    kind: OfferKind
    amount_paise: Paise


class SkippedOffer(DomainModel):
    """An offer that was not applied, with the reason (kept for explanations)."""

    code: str
    reason: str


class CostBreakdown(DomainModel):
    """The landed cost for one platform, with every line kept for explanation."""

    platform: str
    items_subtotal_paise: Paise
    fee_lines: tuple[FeeLine, ...] = ()
    discount_lines: tuple[DiscountLine, ...] = ()
    skipped_offers: tuple[SkippedOffer, ...] = ()

    @property
    def fees_total_paise(self) -> int:
        return sum(line.charged_paise for line in self.fee_lines)

    @property
    def discounts_total_paise(self) -> int:
        return sum(line.amount_paise for line in self.discount_lines)

    @property
    def total_paise(self) -> int:
        return self.items_subtotal_paise + self.fees_total_paise - self.discounts_total_paise


class _OfferOutcome(NamedTuple):
    discounts: tuple[DiscountLine, ...]
    skipped: tuple[SkippedOffer, ...]
    waivers: tuple[Offer, ...]


def _price_fee(fee: Fee, items_subtotal_paise: int) -> FeeLine:
    """Charge the fee unless the items subtotal reaches its free-above threshold."""
    threshold = fee.free_above_paise
    if threshold is not None and items_subtotal_paise >= threshold:
        return FeeLine(
            kind=fee.kind,
            listed_paise=fee.amount_paise,
            charged_paise=0,
            waived_reason=f"free above {format_inr(threshold)}",
        )
    return FeeLine(kind=fee.kind, listed_paise=fee.amount_paise, charged_paise=fee.amount_paise)


def _apply_waivers(line: FeeLine, waivers: tuple[Offer, ...]) -> FeeLine:
    """Zero a still-charged fee if an applied perk waives its kind (first perk wins)."""
    if line.charged_paise == 0:
        return line
    for offer in waivers:
        if line.kind in offer.waives_fees:
            return FeeLine(
                kind=line.kind,
                listed_paise=line.listed_paise,
                charged_paise=0,
                waived_reason=f"waived by {offer.code}",
            )
    return line


def _ineligible_reason(offer: Offer, quote: PlatformQuote, cart: Cart) -> str | None:
    """Return why the offer cannot apply, or None if the buyer is eligible.

    Checks run in a fixed order, so the reported reason is deterministic:
    validity window, minimum order, bank, first order, membership.
    """
    if offer.valid_from is not None and cart.as_of < offer.valid_from:
        return f"not valid until {offer.valid_from.isoformat()}"
    if offer.valid_until is not None and cart.as_of > offer.valid_until:
        return f"expired on {offer.valid_until.isoformat()}"
    if quote.items_subtotal_paise < offer.min_order_paise:
        return f"minimum order {format_inr(offer.min_order_paise)} not met"
    if offer.kind is OfferKind.BANK and cart.bank != offer.bank:
        return f"requires a {offer.bank} card"
    if offer.first_order_only and not cart.is_first_order:
        return "first order only"
    is_member = quote.platform.strip().casefold() in cart.memberships
    if offer.kind is OfferKind.MEMBERSHIP and not is_member:
        return f"requires {quote.platform} membership"
    return None


def _raw_discount(offer: Offer, items_subtotal_paise: int) -> int:
    """The offer's discount before clamping; 0 for an offer that only waives fees."""
    if offer.percent_bps is not None:
        amount = percent_of(items_subtotal_paise, offer.percent_bps)
    else:
        amount = offer.flat_paise or 0
    if offer.max_discount_paise is not None:
        amount = min(amount, offer.max_discount_paise)
    return amount


def _apply(offers: tuple[Offer, ...], indices: list[int], subtotal: int) -> dict[int, int]:
    """Apply offers in quote order; never discount more than the items subtotal.

    Offers that end up with nothing to discount are left out of the result.
    """
    remaining = subtotal
    applied: dict[int, int] = {}
    for index in indices:
        amount = min(_raw_discount(offers[index], subtotal), remaining)
        if amount > 0:
            applied[index] = amount
            remaining -= amount
    return applied


def _used_waivers(
    offers: tuple[Offer, ...], perks: list[int], chosen: list[int]
) -> tuple[Offer, ...]:
    """Offers whose waivers count: eligible perk-only offers plus every chosen offer."""
    used = sorted([*perks, *(index for index in chosen if offers[index].waives_fees)])
    return tuple(offers[index] for index in used)


def _best_combination(
    quote: PlatformQuote,
    candidates: list[int],
    perks: list[int],
    base_fee_lines: tuple[FeeLine, ...],
) -> list[int]:
    """Pick the valid combination with the lowest landed cost (fees minus discounts).

    Options: all stackable offers together, or any one non-stackable offer alone.
    On a tie the earlier option wins, so the stackable group beats a single offer.
    """
    offers = quote.offers
    subtotal = quote.items_subtotal_paise
    stackable = [i for i in candidates if offers[i].stackable]
    options = [stackable] + [[i] for i in candidates if not offers[i].stackable]
    best: list[int] = []
    best_cost: int | None = None
    for option in options:
        discount = sum(_apply(offers, option, subtotal).values())
        waivers = _used_waivers(offers, perks, option)
        fees = sum(_apply_waivers(line, waivers).charged_paise for line in base_fee_lines)
        cost = fees - discount
        if best_cost is None or cost < best_cost:
            best, best_cost = option, cost
    return best


def _price_offers(
    quote: PlatformQuote, cart: Cart, base_fee_lines: tuple[FeeLine, ...]
) -> _OfferOutcome:
    subtotal = quote.items_subtotal_paise
    reasons: dict[int, str] = {}
    candidates: list[int] = []  # eligible offers that give a discount
    perks: list[int] = []  # eligible offers that only waive fees
    for index, offer in enumerate(quote.offers):
        reason = _ineligible_reason(offer, quote, cart)
        discount = _raw_discount(offer, subtotal)
        if reason is None and discount == 0 and not offer.waives_fees:
            reason = "gives no discount on this order"
        if reason is not None:
            reasons[index] = reason
        elif discount > 0:
            candidates.append(index)
        else:
            perks.append(index)

    chosen = _best_combination(quote, candidates, perks, base_fee_lines)
    applied = _apply(quote.offers, chosen, subtotal)
    for index in candidates:
        if index not in chosen:
            reasons[index] = "not in the best valid combination"
        elif index not in applied and not quote.offers[index].waives_fees:
            reasons[index] = "no discount left on this order"

    discount_lines = tuple(
        DiscountLine(
            code=quote.offers[index].code,
            kind=quote.offers[index].kind,
            amount_paise=amount,
        )
        for index, amount in sorted(applied.items())
    )
    skipped = tuple(
        SkippedOffer(code=quote.offers[index].code, reason=reasons[index])
        for index in sorted(reasons)
    )
    return _OfferOutcome(discount_lines, skipped, _used_waivers(quote.offers, perks, chosen))


def landed_cost(quote: PlatformQuote, cart: Cart) -> CostBreakdown:
    """Price one platform's quote for one buyer: items + fees - eligible discounts."""
    subtotal = quote.items_subtotal_paise
    base_fee_lines = tuple(_price_fee(fee, subtotal) for fee in quote.fees)
    outcome = _price_offers(quote, cart, base_fee_lines)
    return CostBreakdown(
        platform=quote.platform,
        items_subtotal_paise=subtotal,
        fee_lines=tuple(_apply_waivers(line, outcome.waivers) for line in base_fee_lines),
        discount_lines=outcome.discounts,
        skipped_offers=outcome.skipped,
    )


def ineligibility_reason(offer: Offer, quote: PlatformQuote, cart: Cart) -> str | None:
    """Why the offer cannot apply to this buyer, or None if they are eligible."""
    return _ineligible_reason(offer, quote, cart)
