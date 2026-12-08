"""Tests for shopper queries: coverage, text states the situation, labels follow the rules."""

from collections import Counter
from pathlib import Path

import pytest

from bestcart.offers.corpus import BANK_NAMES, OfferDoc, build_corpus, date_text
from bestcart.offers.queries import (
    QUERIES_PER_PLATFORM,
    Query,
    build_queries,
    load_queries,
    main,
)


@pytest.fixture(scope="module")
def docs() -> list[OfferDoc]:
    return build_corpus()


@pytest.fixture(scope="module")
def queries(docs: list[OfferDoc]) -> list[Query]:
    return build_queries(docs)


def test_there_are_enough_queries_split_evenly_across_platforms(queries: list[Query]) -> None:
    assert len(queries) >= 100
    assert len({q.query_id for q in queries}) == len(queries)
    per_platform = Counter(q.platform for q in queries)
    assert set(per_platform.values()) == {QUERIES_PER_PLATFORM}
    assert len(per_platform) == 5
    splits = Counter(q.split for q in queries)
    assert splits["dev"] == splits["test"]
    for platform in per_platform:
        assert {q.split for q in queries if q.platform == platform} == {"dev", "test"}


def test_every_query_has_relevant_offers_but_not_all_of_them(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    on_platform = Counter(doc.platform for doc in docs)
    for query in queries:
        assert len(query.relevant) >= 1
        assert len(query.relevant) < on_platform[query.platform]
    assert len({len(q.relevant) for q in queries}) > 5


def test_relevant_offers_obey_every_eligibility_rule(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    by_id = {doc.doc_id: doc for doc in docs}
    for query in queries:
        for doc_id in query.relevant:
            doc = by_id[doc_id]
            offer = doc.offer
            assert doc.platform == query.platform
            assert offer.min_order_paise <= query.cart_paise
            assert offer.valid_until is not None
            assert offer.valid_until >= query.as_of
            assert offer.valid_from is None or offer.valid_from <= query.as_of
            if offer.bank:
                assert offer.bank == query.bank
            if offer.first_order_only:
                assert query.is_first_order
            if offer.kind.value == "membership":
                assert query.is_member


def test_every_other_offer_on_the_platform_is_blocked_by_some_rule(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    for query in queries:
        for doc in docs:
            if doc.platform != query.platform or doc.doc_id in query.relevant:
                continue
            offer = doc.offer
            assert offer.valid_until is not None
            assert (
                offer.valid_until < query.as_of
                or (offer.valid_from is not None and offer.valid_from > query.as_of)
                or offer.min_order_paise > query.cart_paise
                or (offer.kind.value == "bank" and offer.bank != query.bank)
                or (offer.first_order_only and not query.is_first_order)
                or (offer.kind.value == "membership" and not query.is_member)
            )


def test_situations_vary(queries: list[Query]) -> None:
    assert {q.as_of for q in queries} == {q.as_of for q in queries[:150]}
    assert len({q.as_of for q in queries}) == 3
    assert any(q.bank is None for q in queries)
    assert len({q.bank for q in queries if q.bank}) >= 8
    assert {q.is_first_order for q in queries} == {True, False}
    assert {q.is_member for q in queries} == {True, False}
    for marker in ("Rs ", "Rs. ", "\u20b9", "INR "):
        assert any(marker in q.text for q in queries)


def test_the_text_states_the_situation_and_nothing_else(queries: list[Query]) -> None:
    for query in queries:
        text = query.text
        assert query.platform in text
        assert str(query.cart_paise // 100) in text
        assert any(date_text(query.as_of, style) in text for style in range(4))
        if query.bank:
            assert any(name in text for name in BANK_NAMES[query.bank])
        else:
            assert not any(n in text for names in BANK_NAMES.values() for n in names)
        has_first = "first order" in text or "new user" in text
        assert has_first == query.is_first_order
        assert ("member" in text.lower()) == query.is_member


def test_generation_is_deterministic_and_depends_on_inputs(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    assert build_queries(docs) == queries
    assert build_queries(docs, seed=1) != queries
    assert len(build_queries(docs, per_platform=2)) == 10


def test_every_query_is_marked_synthetic(queries: list[Query]) -> None:
    assert all(q.synthetic for q in queries)


def test_the_committed_file_is_current(queries: list[Query]) -> None:
    assert load_queries() == queries


def test_main_writes_the_file_and_reports_counts(
    tmp_path: Path, queries: list[Query], capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "queries.jsonl"
    assert main(out) == len(queries)
    assert load_queries(out) == queries
    assert "relevant offers per query" in capsys.readouterr().out
