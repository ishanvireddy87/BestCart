"""Tests for the retrievers (random, BM25, dense) and the ranking metrics."""

import math
import zlib

import numpy as np
import pytest

from bestcart.offers.corpus import OfferDoc, build_corpus
from bestcart.offers.metrics import evaluate, ndcg_at_k, recall_at_k, reciprocal_rank
from bestcart.offers.queries import Query, build_queries
from bestcart.offers.retrieval import Bm25Index, DenseIndex, random_ranker, tokenize


def hashing_encoder(texts: list[str]) -> np.ndarray:
    """A test double for MiniLM: hashed bag of tokens, 256 dimensions."""
    out = np.zeros((len(texts), 256))
    for row, text in enumerate(texts):
        for token in tokenize(text):
            out[row, zlib.crc32(token.encode()) % 256] += 1.0
    return out


@pytest.fixture(scope="module")
def docs() -> list[OfferDoc]:
    return build_corpus()


@pytest.fixture(scope="module")
def queries(docs: list[OfferDoc]) -> list[Query]:
    return build_queries(docs)


def test_tokenize_lowercases_and_splits_on_punctuation() -> None:
    assert tokenize("Rs. 100 off, 20% OFF!") == ["rs", "100", "off", "20", "off"]


def test_bm25_ranks_every_document_and_finds_a_document_from_its_own_text(
    docs: list[OfferDoc],
) -> None:
    index = Bm25Index(docs)
    ids = {doc.doc_id for doc in docs}
    for doc in docs:
        ranked = index.rank(doc.text)
        assert set(ranked) == ids
        assert len(ranked) == len(docs)
        assert ranked.index(doc.doc_id) < 10


def test_bm25_with_no_matching_terms_keeps_corpus_order(docs: list[OfferDoc]) -> None:
    index = Bm25Index(docs)
    assert index.rank("zzzz qqqq") == [doc.doc_id for doc in docs]
    assert set(index.scores("zzzz qqqq")) == {0.0}


def test_bm25_rewards_rarer_terms_and_matching_documents(docs: list[OfferDoc]) -> None:
    index = Bm25Index(docs)
    common = max(index.idf, key=lambda term: -index.idf[term])
    rare = max(index.idf, key=lambda term: index.idf[term])
    assert index.idf[rare] > index.idf[common] > 0
    holder = next(i for i, freqs in enumerate(index.term_freqs) if rare in freqs)
    scores = index.scores(rare)
    assert scores[holder] == max(scores) > 0


def test_dense_ranks_every_document_and_finds_a_document_from_its_own_text(
    docs: list[OfferDoc],
) -> None:
    index = DenseIndex(docs, hashing_encoder)
    for doc in docs[:40]:
        ranked = index.rank(doc.text)
        assert len(ranked) == len(docs)
        assert ranked.index(doc.doc_id) < 3


def test_dense_scores_are_cosines_and_survive_a_zero_vector(docs: list[OfferDoc]) -> None:
    index = DenseIndex(docs, hashing_encoder)
    assert all(-1.0001 <= s <= 1.0001 for s in index.scores(docs[0].text))
    assert set(index.scores("!!!")) == {0.0}
    assert index.rank("!!!") == [doc.doc_id for doc in docs]


def test_random_ranker_is_seeded_and_a_permutation(docs: list[OfferDoc]) -> None:
    first = random_ranker(docs, seed=3)("q")
    again = random_ranker(docs, seed=3)("q")
    other = random_ranker(docs, seed=4)("q")
    assert first == again
    assert first != other
    assert sorted(first) == sorted(doc.doc_id for doc in docs)


def test_metrics_match_hand_computed_values() -> None:
    ranked = ["a", "b", "c", "d"]
    relevant = {"b", "d"}
    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert recall_at_k(ranked, relevant, 4) == 1.0
    assert reciprocal_rank(ranked, relevant) == 0.5
    expected = (1 / math.log2(3) + 1 / math.log2(5)) / (1 + 1 / math.log2(3))
    assert ndcg_at_k(ranked, relevant, 4) == pytest.approx(expected)


def test_metrics_edge_cases() -> None:
    assert reciprocal_rank(["x", "y"], {"b"}) == 0.0
    assert ndcg_at_k(["x", "y"], {"b"}, 10) == 0.0
    assert ndcg_at_k(["b", "d", "x"], {"b", "d"}, 10) == pytest.approx(1.0)


def test_evaluate_scores_a_perfect_ranker_above_a_random_one(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    unique = list({query.text: query for query in queries}.values())
    by_text = {
        q.text: list(q.relevant) + [d.doc_id for d in docs if d.doc_id not in q.relevant]
        for q in unique
    }
    perfect = evaluate(lambda text: by_text[text], unique)
    floor = evaluate(random_ranker(docs, seed=0), unique)
    assert perfect.n == len(unique)
    assert perfect.mrr == pytest.approx(1.0)
    assert perfect.ndcg_at_10 == pytest.approx(1.0)
    assert perfect.recall_at_10 > 0.5
    assert perfect.recall_at_20 >= perfect.recall_at_10
    assert floor.mrr < perfect.mrr
    assert floor.ndcg_at_10 < perfect.ndcg_at_10
    assert floor.recall_at_20 < perfect.recall_at_20
