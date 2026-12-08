"""End to end: offer text -> extracted Offer -> quote -> landed cost, versus ground truth.

The extractor only reads text. Every total comes from the deterministic pricing engine.
All baskets and fees here are SYNTHETIC.
"""

from collections.abc import Iterable, Sequence

from bestcart.models import Cart, DomainModel, Fee, Item, Offer, PlatformQuote
from bestcart.offers.corpus import OfferDoc
from bestcart.offers.extract import extract_offer
from bestcart.offers.extract_eval import Extractor
from bestcart.offers.queries import Query
from bestcart.pricing import CostBreakdown, landed_cost

STANDARD_FEES = (
    Fee(kind="delivery", amount_paise=4000, free_above_paise=49900),
    Fee(kind="platform", amount_paise=500),
    Fee(kind="surge", amount_paise=1000),
    Fee(kind="packaging", amount_paise=300),
)


def cart_for(query: Query) -> Cart:
    memberships = frozenset({query.platform.casefold()}) if query.is_member else frozenset()
    return Cart(
        as_of=query.as_of,
        bank=query.bank,
        is_first_order=query.is_first_order,
        memberships=memberships,
    )


def quote_for(query: Query, offers: Iterable[Offer]) -> PlatformQuote:
    basket = Item(name="basket", unit_price_paise=query.cart_paise)
    return PlatformQuote(
        platform=query.platform,
        items=(basket,),
        fees=STANDARD_FEES,
        offers=tuple(offers),
        synthetic=True,
    )


def price(query: Query, offers: Iterable[Offer]) -> CostBreakdown:
    return landed_cost(quote_for(query, offers), cart_for(query))


class EndToEndReport(DomainModel):
    queries: int
    matching: int  # situations where totals, fee totals and discount totals all agree
    mismatched_ids: tuple[str, ...]
    dropped_offers: int  # documents the extractor could not read
    mean_total_paise: float  # landed cost using the extracted offers
    mean_total_without_offers_paise: float
    mean_saving_paise: float


def _same(got: CostBreakdown, expected: CostBreakdown) -> bool:
    return (
        got.total_paise == expected.total_paise
        and got.fees_total_paise == expected.fees_total_paise
        and got.discounts_total_paise == expected.discounts_total_paise
    )


def run_end_to_end(
    docs: Sequence[OfferDoc], queries: Sequence[Query], extractor: Extractor = extract_offer
) -> EndToEndReport:
    truth: dict[str, list[Offer]] = {}
    extracted: dict[str, list[Offer]] = {}
    dropped = 0
    for doc in docs:
        truth.setdefault(doc.platform, []).append(doc.offer)
        try:
            extracted.setdefault(doc.platform, []).append(extractor(doc.text))
        except ValueError:
            dropped += 1
    mismatched: list[str] = []
    totals: list[int] = []
    bare_totals: list[int] = []
    for query in queries:
        expected = price(query, truth[query.platform])
        got = price(query, extracted.get(query.platform, []))
        if not _same(got, expected):
            mismatched.append(query.query_id)
        totals.append(got.total_paise)
        bare_totals.append(price(query, []).total_paise)
    n = len(queries)
    return EndToEndReport(
        queries=n,
        matching=n - len(mismatched),
        mismatched_ids=tuple(mismatched),
        dropped_offers=dropped,
        mean_total_paise=sum(totals) / n,
        mean_total_without_offers_paise=sum(bare_totals) / n,
        mean_saving_paise=(sum(bare_totals) - sum(totals)) / n,
    )
