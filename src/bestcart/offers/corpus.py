"""A synthetic corpus of free-text offer terms, each with structured ground truth.

The first documents are the fixture platforms' offers rendered as text; the rest are
generated with a seeded generator. Every fact in the ground truth is stated in the text,
in one of several phrasings, among boilerplate and unrelated numbers. Everything here is
SYNTHETIC. Run: python -m bestcart.offers.corpus
"""

import random
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import Field

from bestcart.adapters import load_adapters
from bestcart.models import DomainModel, Offer

OFFERS_DIR = Path(__file__).resolve().parents[3] / "data" / "offers"
CORPUS_FILE = OFFERS_DIR / "corpus.jsonl"
SEED = 20261207
EXTRA_PER_PLATFORM = 36

BANK_NAMES: dict[str, tuple[str, ...]] = {
    "hdfc": ("HDFC Bank", "HDFC"),
    "icici": ("ICICI Bank", "ICICI"),
    "axis": ("Axis Bank", "Axis"),
    "sbi": ("SBI", "State Bank of India"),
    "kotak": ("Kotak Mahindra Bank", "Kotak"),
    "hsbc": ("HSBC",),
    "yes": ("YES Bank",),
    "idfc": ("IDFC FIRST Bank", "IDFC FIRST"),
    "amex": ("American Express", "Amex"),
}
WAIVER_PHRASES: dict[str, tuple[str, ...]] = {
    "delivery": ("free delivery", "no delivery fee"),
    "platform": ("no platform fee", "platform fee waived"),
    "surge": ("no surge fee", "surge charges waived"),
    "packaging": ("no packaging charges", "packaging fee waived"),
}
FIRST_ORDER_SENTENCES = (
    "Valid on the first order of new users only.",
    "Applicable on your first order only.",
    "Offer for new customers on their first order.",
)
NO_STACK_SENTENCES = (
    "This offer cannot be combined with any other coupon.",
    "Not valid along with other offers.",
    "One offer per order; cannot be clubbed.",
)
STACK_SENTENCES = ("Can be combined with bank offers.", "Can be clubbed with other offers.")
BOILERPLATE = (
    "Terms and conditions apply.",
    "The platform reserves the right to modify or withdraw this offer without prior notice.",
    "Offer subject to availability and to the policies of the participating stores.",
    "For support call 1800 102 5555 (T&C version 2.1).",
    "Reference ID 48213.",
    "Not valid on cash on delivery orders.",
    "Bank terms and conditions also apply.",
)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MIN_ORDERS = (0, 14900, 19900, 24900, 29900, 34900, 39900, 49900, 59900)
WAIVER_SETS = (
    ("delivery",),
    ("delivery", "platform"),
    ("delivery", "surge"),
    ("platform",),
    ("packaging",),
    ("delivery", "packaging"),
)


class OfferDoc(DomainModel):
    """One document: the offer's text, and the structured offer it states (the truth)."""

    doc_id: str
    platform: str
    synthetic: Literal[True] = True
    offer: Offer
    text: str = Field(min_length=1)


def date_text(day: date, style: int) -> str:
    """A date in one of four formats: '31 Dec 2026', '31/12/2026', '2026-12-31', 'December...'."""
    if style == 0:
        return f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    if style == 1:
        return f"{day.day:02d}/{day.month:02d}/{day.year}"
    if style == 2:
        return day.isoformat()
    return f"{MONTHS[day.month - 1]} {day.day}, {day.year}"


def _money_style(rng: random.Random) -> Callable[[int], str]:
    template = rng.choice(("Rs {}", "Rs. {}", "\u20b9{}", "INR {}"))
    return lambda paise: template.format(paise // 100)


def _sentence_case(text: str) -> str:
    return text[0].upper() + text[1:]


def render_text(offer: Offer, platform: str, rng: random.Random) -> str:
    """Write an offer as terms-and-conditions text. Offers have either a discount or waivers."""
    inr = _money_style(rng)
    style = rng.randrange(4)

    def when(day: date) -> str:
        return date_text(day, style)

    if offer.percent_bps is not None:
        percent = offer.percent_bps // 100
        core = rng.choice((f"{percent}% off", f"{percent}% instant discount"))
        if offer.max_discount_paise is not None:
            cap = inr(offer.max_discount_paise)
            core += rng.choice((f" up to {cap}", f", maximum discount {cap}"))
    elif offer.flat_paise is not None:
        amount = inr(offer.flat_paise)
        core = rng.choice((f"{amount} off", f"flat {amount} discount"))
    else:
        fees = sorted(item.value for item in offer.waives_fees)
        core = " and ".join(rng.choice(WAIVER_PHRASES[fee]) for fee in fees)

    kind = offer.kind.value
    if kind == "membership":
        headline = rng.choice(
            (f"{platform} members get {core}.", f"Members of {platform} enjoy {core} on orders.")
        )
    elif kind == "bank":
        bank = rng.choice(BANK_NAMES[offer.bank])
        headline = rng.choice(
            (
                f"Get {core} on {platform} orders when you pay with a {bank} credit or debit card.",
                f"{_sentence_case(core)} on {platform} with {bank} cards.",
            )
        )
    else:
        headline = rng.choice(
            (
                f"Use code {offer.code} to get {core} on your {platform} order.",
                f"Apply {offer.code} at checkout for {core} on {platform}.",
            )
        )

    conditions: list[str] = []
    if offer.min_order_paise:
        minimum = inr(offer.min_order_paise)
        conditions.append(
            rng.choice(
                (
                    f"Valid on orders of {minimum} or more.",
                    f"Minimum order value: {minimum}.",
                    f"Minimum cart value {minimum} required.",
                )
            )
        )
    if offer.first_order_only:
        conditions.append(rng.choice(FIRST_ORDER_SENTENCES))
    if not offer.stackable:
        conditions.append(rng.choice(NO_STACK_SENTENCES))
    elif rng.random() < 0.5:
        conditions.append(rng.choice(STACK_SENTENCES))
    rng.shuffle(conditions)

    if offer.valid_until is None:
        raise ValueError("offers in the corpus must have an end date")
    if offer.valid_from is not None:
        validity = rng.choice(
            (
                f"Valid from {when(offer.valid_from)} to {when(offer.valid_until)}.",
                f"Offer period: {when(offer.valid_from)} - {when(offer.valid_until)}.",
            )
        )
    else:
        validity = rng.choice(
            (f"Valid till {when(offer.valid_until)}.", f"Offer ends on {when(offer.valid_until)}.")
        )

    noise = rng.sample(BOILERPLATE, rng.randrange(0, 4))
    return " ".join([headline, *conditions, f"Offer code: {offer.code}.", validity, *noise])


def _window(rng: random.Random) -> dict[str, date]:
    roll = rng.random()
    if roll < 0.15:  # already expired by early December 2026
        return {"valid_until": date(2026, 10, 1) + timedelta(days=rng.randrange(0, 60))}
    if roll < 0.30:  # starts in the future
        start = date(2026, 12, 20) + timedelta(days=rng.randrange(0, 45))
        return {"valid_from": start, "valid_until": start + timedelta(days=rng.randrange(30, 120))}
    return {"valid_until": date(2026, 12, 10) + timedelta(days=rng.randrange(0, 110))}


def _unique(base: str, used: set[str]) -> str:
    code, number = base, 2
    while code in used:
        code = f"{base}{number}"
        number += 1
    used.add(code)
    return code


def _extra_offer(platform: str, rng: random.Random, used: set[str]) -> Offer:
    kind = rng.choices(("coupon", "bank", "membership"), weights=(4, 4, 2))[0]
    common: dict = {"min_order_paise": rng.choice(MIN_ORDERS), **_window(rng)}
    if kind == "membership":
        suffix = rng.choice(("CLUB", "PASS", "PLUS", "ONE"))
        return Offer(
            code=_unique(f"{platform.upper()}{suffix}", used),
            kind="membership",
            description=f"{platform} member benefit",
            waives_fees=rng.choice(WAIVER_SETS),
            **common,
        )
    if rng.random() < 0.6:
        bps = rng.choice((500, 1000, 1500, 2000, 2500, 3000))
        discount: dict = {
            "percent_bps": bps,
            "max_discount_paise": rng.choice((None, 5000, 7500, 10000, 12500, 15000)),
        }
        value = bps // 100
    else:
        flat = rng.choice((2500, 5000, 7500, 10000, 12500, 15000, 20000))
        discount = {"flat_paise": flat}
        value = flat // 100
    if kind == "bank":
        bank = rng.choice(sorted(BANK_NAMES))
        return Offer(
            code=_unique(f"{bank.upper()}{value}", used),
            kind="bank",
            description=f"{bank.upper()} card offer",
            bank=bank,
            stackable=rng.random() < 0.8,
            **discount,
            **common,
        )
    return Offer(
        code=_unique(f"{rng.choice(('SAVE', 'FLAT', 'DEAL', 'FEAST', 'MEGA'))}{value}", used),
        kind="coupon",
        description=f"{platform} coupon",
        first_order_only=rng.random() < 0.2,
        stackable=rng.random() >= 0.7,
        **discount,
        **common,
    )


def build_corpus(seed: int = SEED, extra_per_platform: int = EXTRA_PER_PLATFORM) -> list[OfferDoc]:
    rng = random.Random(seed)
    entries: list[tuple[str, Offer]] = []
    for name, adapter in sorted(load_adapters().items()):
        base = adapter.get_offers()
        used = {offer.code for offer in base}
        entries += [(name, offer) for offer in base]
        entries += [(name, _extra_offer(name, rng, used)) for _ in range(extra_per_platform)]
    docs = []
    for index, (platform, offer) in enumerate(entries):
        doc_id = f"offer-{index:03d}"
        text = render_text(offer, platform, random.Random(f"{seed}-{doc_id}"))
        docs.append(OfferDoc(doc_id=doc_id, platform=platform, offer=offer, text=text))
    return docs


def write_corpus(path: Path = CORPUS_FILE) -> int:
    docs = build_corpus()
    body = "\n".join(doc.model_dump_json() for doc in docs) + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")
    return len(docs)


def load_corpus(path: Path = CORPUS_FILE) -> list[OfferDoc]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [OfferDoc.model_validate_json(line) for line in lines]


def main(path: Path = CORPUS_FILE) -> int:
    count = write_corpus(path)
    docs = load_corpus(path)
    print(f"{count} documents")
    print("by platform:", dict(sorted(Counter(doc.platform for doc in docs).items())))
    print("by kind:", dict(sorted(Counter(doc.offer.kind.value for doc in docs).items())))
    return count


if __name__ == "__main__":  # pragma: no cover
    main()
