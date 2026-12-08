"""Synthetic shopper situations written as search queries, labelled by the pricing engine.

A query describes one buyer (platform, cart value, card, first order, membership, date) in
plain language. Its relevant documents are the platform's offers that the pricing engine says
this buyer is eligible for, so labels come from deterministic code, not hand-labelling.
Everything here is SYNTHETIC. Run: python -m bestcart.offers.queries
"""

import random
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import Field

from bestcart.models import Cart, DomainModel, Item, PlatformQuote
from bestcart.offers.corpus import BANK_NAMES, OFFERS_DIR, OfferDoc, date_text, load_corpus
from bestcart.pricing import ineligibility_reason

QUERIES_FILE = OFFERS_DIR / "queries.jsonl"
SEED = 20261208
QUERIES_PER_PLATFORM = 30
AS_OF_DATES = (date(2026, 12, 3), date(2026, 12, 28), date(2027, 1, 20))

OPENINGS = (
    "I am ordering from {platform}.",
    "Placing an order on {platform}.",
    "Which offers can I use on {platform}?",
)
CART_LINES = ("My cart is {amount}.", "The cart value is {amount}.", "Order total: {amount}.")
BANK_LINES = ("I will pay with a {bank} card.", "Paying by {bank} credit card.")
OTHER_PAYMENT = ("I will pay by UPI.", "Paying with a wallet.")
FIRST_LINES = ("This is my first order.", "I am a new user.")
MEMBER_LINES = ("I have a {platform} membership.", "I am a {platform} member.")
CLOSINGS = ("Which offers apply?", "What offers can I get?")


class Query(DomainModel):
    """One shopper situation as text, plus the offers the engine says apply to it."""

    query_id: str
    split: Literal["dev", "test"]
    synthetic: Literal[True] = True
    platform: str
    as_of: date
    cart_paise: int = Field(gt=0)
    bank: str | None = None
    is_first_order: bool = False
    is_member: bool = False
    text: str = Field(min_length=1)
    relevant: tuple[str, ...]


def eligible_doc_ids(
    docs: list[OfferDoc], platform: str, cart_paise: int, cart: Cart
) -> tuple[str, ...]:
    """The platform's documents whose offer this buyer is eligible for, per the engine."""
    basket = Item(name="basket", unit_price_paise=cart_paise)
    quote = PlatformQuote(platform=platform, items=(basket,), synthetic=True)
    return tuple(
        doc.doc_id
        for doc in docs
        if doc.platform == platform and ineligibility_reason(doc.offer, quote, cart) is None
    )


def render_query(
    platform: str,
    cart_paise: int,
    bank: str | None,
    is_first_order: bool,
    is_member: bool,
    as_of: date,
    rng: random.Random,
) -> str:
    template = rng.choice(("Rs {}", "Rs. {}", "\u20b9{}", "INR {}"))
    amount = template.format(cart_paise // 100)
    middle = [rng.choice(CART_LINES).format(amount=amount)]
    if bank is not None:
        middle.append(rng.choice(BANK_LINES).format(bank=rng.choice(BANK_NAMES[bank])))
    elif rng.random() < 0.5:
        middle.append(rng.choice(OTHER_PAYMENT))
    if is_first_order:
        middle.append(rng.choice(FIRST_LINES))
    if is_member:
        middle.append(rng.choice(MEMBER_LINES).format(platform=platform))
    middle.append(f"Today is {date_text(as_of, rng.randrange(4))}.")
    rng.shuffle(middle)
    opening = rng.choice(OPENINGS).format(platform=platform)
    return " ".join([opening, *middle, rng.choice(CLOSINGS)])


def build_queries(
    docs: list[OfferDoc], seed: int = SEED, per_platform: int = QUERIES_PER_PLATFORM
) -> list[Query]:
    """Draw random situations per platform; a situation where no offer applies is redrawn."""
    rng = random.Random(seed)
    queries: list[Query] = []
    for platform in sorted({doc.platform for doc in docs}):
        accepted = 0
        while accepted < per_platform:
            cart_paise = rng.randrange(99, 800) * 100
            bank = rng.choice(sorted(BANK_NAMES)) if rng.random() < 0.6 else None
            is_first_order = rng.random() < 0.3
            is_member = rng.random() < 0.35
            as_of = rng.choice(AS_OF_DATES)
            cart = Cart(
                as_of=as_of,
                bank=bank,
                is_first_order=is_first_order,
                memberships=frozenset({platform.casefold()}) if is_member else frozenset(),
            )
            relevant = eligible_doc_ids(docs, platform, cart_paise, cart)
            if not relevant:
                continue
            queries.append(
                Query(
                    query_id=f"q-{len(queries):03d}",
                    split="dev" if accepted % 2 == 0 else "test",
                    platform=platform,
                    as_of=as_of,
                    cart_paise=cart_paise,
                    bank=bank,
                    is_first_order=is_first_order,
                    is_member=is_member,
                    text=render_query(
                        platform, cart_paise, bank, is_first_order, is_member, as_of, rng
                    ),
                    relevant=relevant,
                )
            )
            accepted += 1
    return queries


def write_queries(queries: list[Query], path: Path = QUERIES_FILE) -> None:
    body = "\n".join(query.model_dump_json() for query in queries) + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")


def load_queries(path: Path = QUERIES_FILE) -> list[Query]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Query.model_validate_json(line) for line in lines]


def main(path: Path = QUERIES_FILE) -> int:
    docs = load_corpus()
    queries = build_queries(docs)
    write_queries(queries, path)
    sizes = [len(query.relevant) for query in queries]
    print(f"{len(queries)} queries")
    print("by split:", {s: sum(q.split == s for q in queries) for s in ("dev", "test")})
    print(
        f"relevant offers per query: min {min(sizes)}, max {max(sizes)}, "
        f"mean {sum(sizes) / len(sizes):.1f} (of ~40 offers per platform)"
    )
    return len(queries)


if __name__ == "__main__":  # pragma: no cover
    main()
