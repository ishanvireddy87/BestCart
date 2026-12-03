"""Randomized invariant tests for the pricing engine.

300 baskets are generated from fixed seeds, so any failure is reproducible: the
assertion message names the case index.
"""

import random
from datetime import date, timedelta

from bestcart.models import Cart, Fee, FeeKind, Item, Offer, OfferKind, PlatformQuote
from bestcart.pricing import landed_cost

TODAY = date(2026, 12, 3)


def random_offer(rng: random.Random, index: int) -> Offer:
    kind = rng.choice(list(OfferKind))
    fields: dict[str, object] = {
        "code": f"O{index}",
        "kind": kind,
        "stackable": rng.random() < 0.6,
    }
    if kind is OfferKind.BANK:
        fields["bank"] = rng.choice(["hdfc", "icici"])
    style = rng.choice(["percent", "flat", "waive", "percent+waive"])
    if style.startswith("percent"):
        fields["percent_bps"] = rng.randrange(0, 3_001, 50)
    elif style == "flat":
        fields["flat_paise"] = rng.randrange(0, 20_001, 100)
    if style.endswith("waive"):
        fields["waives_fees"] = tuple(rng.sample(list(FeeKind), k=rng.randint(1, 2)))
    if rng.random() < 0.3:
        fields["max_discount_paise"] = rng.randrange(0, 10_001, 100)
    if rng.random() < 0.3:
        fields["min_order_paise"] = rng.randrange(0, 40_001, 100)
    if rng.random() < 0.2:
        fields["valid_until"] = TODAY - timedelta(days=1)
    if rng.random() < 0.2:
        fields["first_order_only"] = True
    return Offer(**fields)


def random_case(seed: int) -> tuple[PlatformQuote, Cart]:
    rng = random.Random(seed)
    items = tuple(
        Item(
            name=f"Item {n}",
            unit_price_paise=rng.randrange(100, 30_001, 100),
            quantity=rng.randint(1, 3),
        )
        for n in range(rng.randint(1, 3))
    )
    fees = tuple(
        Fee(
            kind=kind,
            amount_paise=rng.randrange(0, 8_001, 100),
            free_above_paise=rng.randrange(0, 40_001, 100) if rng.random() < 0.3 else None,
        )
        for kind in rng.sample(list(FeeKind), k=rng.randint(0, 4))
    )
    offers = tuple(random_offer(rng, index) for index in range(rng.randint(0, 5)))
    quote = PlatformQuote(platform="Swiggy", items=items, fees=fees, offers=offers)
    cart = Cart(
        as_of=TODAY,
        bank=rng.choice([None, "hdfc", "icici"]),
        is_first_order=rng.random() < 0.5,
        memberships=rng.choice([frozenset(), frozenset({"swiggy"})]),
    )
    return quote, cart


CASES = [random_case(seed) for seed in range(300)]


def test_generator_exercises_the_interesting_paths() -> None:
    results = [landed_cost(quote, cart) for quote, cart in CASES]
    reasons = [line.waived_reason or "" for result in results for line in result.fee_lines]
    assert any(result.discount_lines for result in results)
    assert any(result.skipped_offers for result in results)
    assert any(reason.startswith("waived by") for reason in reasons)
    assert any(reason.startswith("free above") for reason in reasons)


def test_total_is_never_negative_and_never_above_the_sticker_price() -> None:
    for index, (quote, cart) in enumerate(CASES):
        result = landed_cost(quote, cart)
        sticker = quote.items_subtotal_paise + sum(fee.amount_paise for fee in quote.fees)
        assert 0 <= result.total_paise <= sticker, f"case {index}"


def test_discounts_stay_within_the_items_and_fees_within_their_listed_amount() -> None:
    for index, (quote, cart) in enumerate(CASES):
        result = landed_cost(quote, cart)
        assert result.discounts_total_paise <= quote.items_subtotal_paise, f"case {index}"
        assert all(line.charged_paise <= line.listed_paise for line in result.fee_lines), (
            f"case {index}"
        )


def test_no_offer_is_both_applied_and_skipped() -> None:
    for index, (quote, cart) in enumerate(CASES):
        result = landed_cost(quote, cart)
        applied = {line.code for line in result.discount_lines}
        skipped = {entry.code for entry in result.skipped_offers}
        assert not applied & skipped, f"case {index}"


def test_total_does_not_depend_on_offer_order() -> None:
    for index, (quote, cart) in enumerate(CASES):
        shuffled = list(quote.offers)
        random.Random(index).shuffle(shuffled)
        reordered = quote.model_copy(update={"offers": tuple(shuffled)})
        assert landed_cost(reordered, cart).total_paise == landed_cost(quote, cart).total_paise, (
            f"case {index}"
        )


def test_removing_an_offer_never_makes_the_price_lower() -> None:
    for index, (quote, cart) in enumerate(CASES):
        with_all = landed_cost(quote, cart).total_paise
        for position in range(len(quote.offers)):
            remaining = quote.offers[:position] + quote.offers[position + 1 :]
            without = quote.model_copy(update={"offers": remaining})
            assert landed_cost(without, cart).total_paise >= with_all, (
                f"case {index}, dropping offer {position}"
            )
