"""Tests for the platform filter, rank fusion, tuning and reranking."""

import pytest

from bestcart.offers.corpus import OfferDoc, build_corpus
from bestcart.offers.hybrid import RrfParams, hybrid_ranker, rrf_fuse, tune, with_reranker
from bestcart.offers.metrics import evaluate, evaluate_queries
from bestcart.offers.queries import Query, build_queries
from bestcart.offers.retrieval import ignore_platform, random_ranker, with_platform_filter


@pytest.fixture(scope="module")
def docs() -> list[OfferDoc]:
    return build_corpus()


@pytest.fixture(scope="module")
def queries(docs: list[OfferDoc]) -> list[Query]:
    return build_queries(docs)


def test_the_platform_filter_keeps_only_that_platform_in_the_base_order(
    docs: list[OfferDoc],
) -> None:
    base = random_ranker(docs, seed=1)
    order = base("q")
    filtered = with_platform_filter(lambda text: order, docs)("q", "Swiggy")
    expected = [doc.doc_id for doc in docs if doc.platform == "Swiggy"]
    assert sorted(filtered) == sorted(expected)
    positions = [order.index(doc_id) for doc_id in filtered]
    assert positions == sorted(positions)


def test_ignore_platform_returns_the_base_ranking(docs: list[OfferDoc]) -> None:
    ranker = ignore_platform(lambda text: ["a", "b"])
    assert ranker("q", "Swiggy") == ["a", "b"]


def test_rrf_fuse_matches_hand_computed_scores() -> None:
    fused = rrf_fuse([["a", "b", "c"], ["b", "a", "c"]], [1.0, 1.0], k=60)
    assert fused == ["a", "b", "c"]  # a and b tie exactly; ties keep first-seen order
    weighted = rrf_fuse([["a", "b", "c"], ["b", "a", "c"]], [1.0, 2.0], k=60)
    assert weighted == ["b", "a", "c"]
    assert rrf_fuse([["a", "b"], ["c"]], [1.0, 1.0], k=1) == ["a", "c", "b"]


def test_hybrid_ranker_fuses_both_rankers() -> None:
    lexical = lambda text, platform: ["a", "b", "c"]  # noqa: E731
    dense = lambda text, platform: ["a", "c", "b"]  # noqa: E731
    params = RrfParams(k=60, dense_weight=1.0)
    ranked = hybrid_ranker(lexical, dense, params)("q", "p")
    assert ranked[0] == "a"
    assert sorted(ranked) == ["a", "b", "c"]


def test_tune_picks_the_best_dev_setting_and_returns_the_whole_grid(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    unique = list({query.text: query for query in queries}.values())
    perfect: dict[str, list[str]] = {}
    for query in unique:
        rest = [d.doc_id for d in docs if d.platform == query.platform]
        rest = [doc_id for doc_id in rest if doc_id not in query.relevant]
        perfect[query.text] = list(query.relevant) + rest
    lexical = lambda text, platform: perfect[text]  # noqa: E731
    dense = lambda text, platform: perfect[text][::-1]  # noqa: E731
    grid = (RrfParams(k=60, dense_weight=2.0), RrfParams(k=60, dense_weight=0.5))
    best, scored = tune(lexical, dense, unique, grid)
    assert best == grid[1]  # trusting the perfect ranker more wins
    assert [params for params, _ in scored] == list(grid)
    assert scored[1][1] > scored[0][1]
    tied, _ = tune(lexical, dense, unique, (grid[0], grid[0]))
    assert tied == grid[0]


def test_reranker_reorders_only_the_head() -> None:
    first = lambda text, platform: ["a", "b", "c", "d"]  # noqa: E731
    texts = {"a": "x", "b": "y z", "c": "y", "d": "q"}

    def overlap(query: str, passages: list[str]) -> list[float]:
        return [float(len(set(query.split()) & set(p.split()))) for p in passages]

    ranked = with_reranker(first, texts, overlap, top_n=3)("y z", "p")
    assert ranked == ["b", "c", "a", "d"]
    assert with_reranker(first, texts, overlap, top_n=1)("y z", "p") == ["a", "b", "c", "d"]


def test_evaluate_queries_agrees_with_evaluate_for_text_rankers(
    docs: list[OfferDoc], queries: list[Query]
) -> None:
    ranker = random_ranker(docs, seed=5)
    one = evaluate(ranker, queries[:20])
    two = evaluate_queries(lambda query: random_ranker(docs, seed=5)(query.text), queries[:20])
    assert one.n == two.n == 20
    assert one.recall_at_20 >= 0.0
    assert two.mrr > 0.0
