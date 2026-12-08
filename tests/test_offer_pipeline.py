"""End-to-end tests: text -> extracted offers -> landed cost equals the ground truth."""

import pytest

from bestcart.models import Offer
from bestcart.offers.corpus import OfferDoc, build_corpus
from bestcart.offers.extract import ExtractionError, extract_offer
from bestcart.offers.pipeline import (
    STANDARD_FEES,
    cart_for,
    price,
    quote_for,
    run_end_to_end,
)
from bestcart.offers.queries import Query, build_queries, eligible_doc_ids


@pytest.fixture(scope="module")
def docs() -> list[OfferDoc]:
    return build_corpus()


@pytest.fixture(scope="module")
def queries(docs: list[OfferDoc]) -> list[Query]:
    return build_queries(docs)


def test_the_pipeline_cart_matches_the_cart_the_labels_were_built_from(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    for query in queries:
        relevant = eligible_doc_ids(docs, query.platform, query.cart_paise, cart_for(query))
        assert relevant == query.relevant


def test_a_quote_carries_the_basket_the_standard_fees_and_the_offers(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    query = queries[0]
    offers = [doc.offer for doc in docs if doc.platform == query.platform]
    quote = quote_for(query, offers)
    assert quote.items_subtotal_paise == query.cart_paise
    assert quote.fees == STANDARD_FEES
    assert quote.offers == tuple(offers)
    assert quote.platform == query.platform


def test_extracted_offers_give_the_same_landed_cost_as_the_truth(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    report = run_end_to_end(docs, queries)
    assert report.queries == len(queries)
    assert report.matching == report.queries
    assert report.mismatched_ids == ()
    assert report.dropped_offers == 0


def test_offers_actually_lower_the_bill(docs: list[OfferDoc], queries: list[Query]) -> None:
    report = run_end_to_end(docs, queries)
    assert report.mean_saving_paise > 0
    assert report.mean_total_paise < report.mean_total_without_offers_paise
    by_platform = {
        p: [doc.offer for doc in docs if doc.platform == p] for p in {d.platform for d in docs}
    }
    for query in queries:
        assert price(query, by_platform[query.platform]).total_paise <= price(query, []).total_paise


def _drop_the_cap(text: str) -> Offer:
    return extract_offer(text).model_copy(update={"max_discount_paise": None})


def _ignore_the_minimum(text: str) -> Offer:
    return extract_offer(text).model_copy(update={"min_order_paise": 0})


@pytest.mark.parametrize("broken", [_drop_the_cap, _ignore_the_minimum])
def test_wrong_extractions_are_caught_by_the_totals(
    docs: list[OfferDoc], queries: list[Query], broken
) -> None:
    report = run_end_to_end(docs, queries, broken)
    assert report.matching < report.queries
    assert len(report.mismatched_ids) == report.queries - report.matching


def test_unreadable_offers_are_dropped_and_change_some_totals(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    def skip_members(text: str) -> Offer:
        if "members" in text.lower():
            raise ExtractionError("cannot read")
        return extract_offer(text)

    members = sum("members" in doc.text.lower() for doc in docs)
    report = run_end_to_end(docs, queries, skip_members)
    assert report.dropped_offers == members > 0
    assert report.matching < report.queries
