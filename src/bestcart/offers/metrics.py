"""Ranking metrics for offer retrieval, with binary relevance."""

import math
from collections.abc import Callable, Sequence

from bestcart.models import DomainModel
from bestcart.offers.queries import Query
from bestcart.offers.retrieval import Ranker


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Share of the relevant documents found in the top k."""
    return len(set(ranked[:k]) & relevant) / len(relevant)


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    """1 / rank of the first relevant document; 0 if none is ranked."""
    for position, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return 1 / position
    return 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Normalised discounted cumulative gain at k (1.0 = all relevant ranked first)."""
    gain = sum(
        1 / math.log2(position + 1)
        for position, doc_id in enumerate(ranked[:k], start=1)
        if doc_id in relevant
    )
    ideal = sum(1 / math.log2(position + 1) for position in range(1, min(k, len(relevant)) + 1))
    return gain / ideal


class Metrics(DomainModel):
    """Per-query metrics averaged over a set of queries."""

    n: int
    recall_at_10: float
    recall_at_20: float
    mrr: float
    ndcg_at_10: float


QueryRanker = Callable[[Query], list[str]]


def evaluate_queries(rank: QueryRanker, queries: Sequence[Query]) -> Metrics:
    """Average the metrics over queries; the ranker sees the whole query (text, platform)."""
    r10 = r20 = rr = ndcg = 0.0
    for query in queries:
        ranked = rank(query)
        relevant = set(query.relevant)
        r10 += recall_at_k(ranked, relevant, 10)
        r20 += recall_at_k(ranked, relevant, 20)
        rr += reciprocal_rank(ranked, relevant)
        ndcg += ndcg_at_k(ranked, relevant, 10)
    n = len(queries)
    return Metrics(n=n, recall_at_10=r10 / n, recall_at_20=r20 / n, mrr=rr / n, ndcg_at_10=ndcg / n)


def evaluate(ranker: Ranker, queries: Sequence[Query]) -> Metrics:
    """Evaluate a text-only ranker."""
    return evaluate_queries(lambda query: ranker(query.text), queries)
