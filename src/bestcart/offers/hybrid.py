"""Hybrid retrieval: reciprocal-rank fusion of two rankers, and a cross-encoder rerank."""

from collections.abc import Sequence

from bestcart.models import DomainModel
from bestcart.offers.metrics import evaluate_queries
from bestcart.offers.queries import Query
from bestcart.offers.retrieval import PairScorer, PlatformRanker, order_by_score


class RrfParams(DomainModel):
    """k damps the head of each ranking; dense_weight scales the second ranking's votes."""

    k: int
    dense_weight: float


RRF_GRID = tuple(RrfParams(k=k, dense_weight=w) for k in (5, 20, 60, 100) for w in (0.5, 1.0, 2.0))


def rrf_fuse(rankings: Sequence[Sequence[str]], weights: Sequence[float], k: int) -> list[str]:
    """Reciprocal-rank fusion: score(doc) = sum over rankings of weight / (k + rank)."""
    scores: dict[str, float] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        for position, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + weight / (k + position)
    ids = list(scores)
    return order_by_score(ids, [scores[doc_id] for doc_id in ids])


def hybrid_ranker(
    lexical: PlatformRanker, dense: PlatformRanker, params: RrfParams
) -> PlatformRanker:
    def rank(text: str, platform: str) -> list[str]:
        return rrf_fuse(
            [lexical(text, platform), dense(text, platform)], [1.0, params.dense_weight], params.k
        )

    return rank


def tune(
    lexical: PlatformRanker,
    dense: PlatformRanker,
    queries: Sequence[Query],
    grid: Sequence[RrfParams] = RRF_GRID,
) -> tuple[RrfParams, list[tuple[RrfParams, float]]]:
    """Pick the grid point with the best nDCG@10 on these (dev) queries; ties go to the first."""

    def score(params: RrfParams) -> float:
        ranker = hybrid_ranker(lexical, dense, params)
        metrics = evaluate_queries(lambda query: ranker(query.text, query.platform), queries)
        return metrics.ndcg_at_10

    scored = [(params, score(params)) for params in grid]
    best = max(scored, key=lambda item: item[1])
    return best[0], scored


def with_reranker(
    first_stage: PlatformRanker, texts: dict[str, str], scorer: PairScorer, top_n: int = 20
) -> PlatformRanker:
    """Rescore the first stage's top_n with a pair scorer; the rest keep their order."""

    def rank(text: str, platform: str) -> list[str]:
        candidates = first_stage(text, platform)
        head, tail = candidates[:top_n], candidates[top_n:]
        scores = scorer(text, [texts[doc_id] for doc_id in head])
        return order_by_score(head, scores) + tail

    return rank
