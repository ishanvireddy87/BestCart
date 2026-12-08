"""Tests for the synthetic offer-text corpus: coverage, truth stated in text, freshness."""

import random
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from bestcart.adapters import load_adapters
from bestcart.models import Offer
from bestcart.offers.corpus import (
    BANK_NAMES,
    EXTRA_PER_PLATFORM,
    FIRST_ORDER_SENTENCES,
    NO_STACK_SENTENCES,
    WAIVER_PHRASES,
    OfferDoc,
    build_corpus,
    date_text,
    load_corpus,
    main,
    render_text,
)

TODAY = date(2026, 12, 3)


@pytest.fixture(scope="module")
def corpus() -> list[OfferDoc]:
    return build_corpus()


def test_the_corpus_has_the_expected_size_and_unique_ids(corpus: list[OfferDoc]) -> None:
    adapters = load_adapters()
    base = sum(len(adapter.get_offers()) for adapter in adapters.values())
    assert len(corpus) == base + EXTRA_PER_PLATFORM * len(adapters)
    assert len(corpus) >= 190
    assert len({doc.doc_id for doc in corpus}) == len(corpus)
    assert {doc.platform for doc in corpus} == set(adapters)


def test_offer_codes_are_unique_within_a_platform(corpus: list[OfferDoc]) -> None:
    codes = Counter((doc.platform, doc.offer.code) for doc in corpus)
    assert max(codes.values()) == 1


def test_generation_is_deterministic_and_depends_on_the_seed(corpus: list[OfferDoc]) -> None:
    assert build_corpus() == corpus
    assert build_corpus(seed=1) != corpus


def test_the_corpus_covers_every_kind_of_offer(corpus: list[OfferDoc]) -> None:
    offers = [doc.offer for doc in corpus]
    assert {offer.kind.value for offer in offers} == {"coupon", "bank", "membership"}
    assert len({offer.bank for offer in offers if offer.bank}) >= 8
    assert sum(offer.valid_until < TODAY for offer in offers) >= 10  # already expired
    assert sum(offer.valid_from is not None for offer in offers) >= 10  # start in the future
    assert sum(not offer.stackable for offer in offers) >= 10
    assert sum(offer.first_order_only for offer in offers) >= 5
    assert any(offer.percent_bps and offer.max_discount_paise is None for offer in offers)
    assert any(offer.percent_bps and offer.max_discount_paise for offer in offers)
    assert any(offer.flat_paise for offer in offers)
    assert any(offer.waives_fees for offer in offers)
    assert any(offer.min_order_paise == 0 for offer in offers)
    assert any(offer.min_order_paise > 0 for offer in offers)


def test_the_text_states_every_fact_the_truth_records(corpus: list[OfferDoc]) -> None:
    for doc in corpus:
        offer, text = doc.offer, doc.text
        assert offer.code in text
        assert doc.platform in text
        if offer.bank:
            assert any(name in text for name in BANK_NAMES[offer.bank])
        else:
            assert not any(name in text for names in BANK_NAMES.values() for name in names)
        if offer.percent_bps is not None:
            assert f"{offer.percent_bps // 100}%" in text
        if offer.flat_paise is not None:
            assert str(offer.flat_paise // 100) in text
        if offer.max_discount_paise is not None:
            assert str(offer.max_discount_paise // 100) in text
        else:
            assert "up to" not in text
            assert "maximum discount" not in text
        if offer.min_order_paise:
            assert str(offer.min_order_paise // 100) in text
        else:
            assert "Minimum" not in text
            assert "or more" not in text
        assert any(s in text for s in FIRST_ORDER_SENTENCES) == offer.first_order_only
        assert any(s in text for s in NO_STACK_SENTENCES) == (not offer.stackable)
        waived = {fee.value for fee in offer.waives_fees}
        for fee, phrases in WAIVER_PHRASES.items():
            assert any(p in text for p in phrases) == (fee in waived)
        assert any(date_text(offer.valid_until, style) in text for style in range(4))
        if offer.valid_from:
            assert any(date_text(offer.valid_from, style) in text for style in range(4))


def test_formats_and_lengths_vary_like_real_text(corpus: list[OfferDoc]) -> None:
    for marker in ("Rs ", "Rs. ", "\u20b9", "INR "):
        assert any(marker in doc.text for doc in corpus)
    for style in range(4):
        assert any(date_text(doc.offer.valid_until, style) in doc.text for doc in corpus)
    assert all(100 <= len(doc.text) <= 1200 for doc in corpus)
    assert len({doc.text for doc in corpus}) == len(corpus)


def test_an_offer_without_an_end_date_cannot_be_rendered() -> None:
    open_ended = Offer(code="OPEN", kind="coupon", description="x", flat_paise=5000)
    with pytest.raises(ValueError, match="end date"):
        render_text(open_ended, "Swiggy", random.Random(0))


def test_every_document_is_marked_synthetic(corpus: list[OfferDoc]) -> None:
    assert all(doc.synthetic for doc in corpus)


def test_the_committed_file_is_current(corpus: list[OfferDoc]) -> None:
    assert load_corpus() == corpus


def test_main_writes_the_file_and_reports_counts(
    tmp_path: Path, corpus: list[OfferDoc], capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "corpus.jsonl"
    assert main(out) == len(corpus)
    assert load_corpus(out) == corpus
    assert "by platform" in capsys.readouterr().out
