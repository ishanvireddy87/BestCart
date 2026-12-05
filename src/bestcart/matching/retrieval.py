"""Top-k retrieval: given a listing, can we find the same product on another platform?"""

from collections.abc import Mapping, Sequence
from typing import Protocol

from bestcart.matching.baseline import jaccard, tokens
from bestcart.matching.embed import Embedder, listing_text
from bestcart.matching.index import ListingIndex
from bestcart.models import DomainModel, Listing

KS = (1, 3, 5)


class Retriever(Protocol):
    def retrieve(self, query: Listing, k: int) -> list[str]:
        """Listing ids from other platforms, best match first."""
        ...


class ChromaRetriever:
    """Embeds every listing into a Chroma index and answers queries by vector search."""

    def __init__(self, embedder: Embedder, catalog: Sequence[Listing]) -> None:
        self._index = ListingIndex(embedder)
        self._index.add(catalog)

    def retrieve(self, query: Listing, k: int) -> list[str]:
        return [listing_id for listing_id, _ in self._index.search(query, k)]


class TokenRetriever:
    """Brute-force Jaccard ranking over the same catalog. The no-model comparison."""

    def __init__(self, catalog: Sequence[Listing]) -> None:
        self._catalog = list(catalog)
        self._tokens = {
            item.listing_id: tokens(listing_text(item.name, item.size_label))
            for item in self._catalog
        }

    def retrieve(self, query: Listing, k: int) -> list[str]:
        mine = self._tokens[query.listing_id]
        ranked = sorted(
            (-jaccard(mine, self._tokens[item.listing_id]), item.listing_id)
            for item in self._catalog
            if item.platform != query.platform
        )
        return [listing_id for _, listing_id in ranked[:k]]


class RetrievalMetrics(DomainModel):
    queries: int
    hit_at_1: float
    hit_at_3: float
    hit_at_5: float
    mrr_at_5: float


def evaluate_retrieval(
    retriever: Retriever, queries: Sequence[Listing], product_of: Mapping[str, str]
) -> RetrievalMetrics:
    """hit@k: a correct listing is in the top k. Queries whose product exists on no other
    platform have no right answer and are skipped."""
    hits = dict.fromkeys(KS, 0)
    reciprocal = 0.0
    count = 0
    for query in queries:
        product = product_of[query.listing_id]
        relevant = {lid for lid, p in product_of.items() if p == product} - {query.listing_id}
        if not relevant:
            continue
        count += 1
        ranked = retriever.retrieve(query, max(KS))
        first = next((rank for rank, lid in enumerate(ranked, 1) if lid in relevant), None)
        for k in KS:
            hits[k] += first is not None and first <= k
        reciprocal += 1 / first if first else 0.0
    if count == 0:
        raise ValueError("no query has a correct answer on another platform")
    return RetrievalMetrics(
        queries=count,
        hit_at_1=hits[1] / count,
        hit_at_3=hits[3] / count,
        hit_at_5=hits[5] / count,
        mrr_at_5=reciprocal / count,
    )
