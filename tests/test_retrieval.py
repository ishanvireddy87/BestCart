"""Tests for the Chroma index, the retrievers and the top-k metrics."""

import pytest

from bestcart.matching.embed import HashingEmbedder, cosine, listing_text
from bestcart.matching.index import ListingIndex
from bestcart.matching.pairs import load_catalog, load_products
from bestcart.matching.retrieval import (
    ChromaRetriever,
    TokenRetriever,
    evaluate_retrieval,
)
from bestcart.models import Listing


@pytest.fixture(scope="module")
def catalog() -> dict[str, Listing]:
    return load_catalog()


@pytest.fixture(scope="module")
def product_of() -> dict[str, str]:
    products = load_products().products
    return {lid: name for name, label in products.items() for lid in label.listings}


@pytest.fixture(scope="module")
def index(catalog: dict[str, Listing]) -> ListingIndex:
    built = ListingIndex(HashingEmbedder())
    built.add(list(catalog.values()))
    return built


def test_the_index_holds_every_listing(index: ListingIndex, catalog: dict[str, Listing]) -> None:
    assert len(index) == len(catalog)


def test_search_returns_other_platforms_best_first(
    index: ListingIndex, catalog: dict[str, Listing]
) -> None:
    for query in catalog.values():
        hits = index.search(query, 5)
        assert len(hits) == 5
        assert all(catalog[lid].platform != query.platform for lid, _ in hits)
        scores = [score for _, score in hits]
        assert scores == sorted(scores, reverse=True)


def test_search_top_score_matches_brute_force_cosine(
    index: ListingIndex, catalog: dict[str, Listing]
) -> None:
    embedder = HashingEmbedder()
    texts = {lid: listing_text(item.name, item.size_label) for lid, item in catalog.items()}
    vectors = dict(zip(texts, embedder.embed(list(texts.values())), strict=True))
    for query in catalog.values():
        best = max(
            cosine(vectors[query.listing_id], vectors[lid])
            for lid, item in catalog.items()
            if item.platform != query.platform
        )
        assert index.search(query, 1)[0][1] == pytest.approx(best, abs=1e-4)


def test_token_retriever_is_deterministic_and_skips_the_query_platform(
    catalog: dict[str, Listing],
) -> None:
    retriever = TokenRetriever(list(catalog.values()))
    query = catalog["swg-001"]
    ranked = retriever.retrieve(query, 5)
    assert ranked == retriever.retrieve(query, 5)
    assert len(ranked) == 5
    assert all(catalog[lid].platform != "Swiggy" for lid in ranked)


class Scripted:
    def __init__(self, results: dict[str, list[str]]) -> None:
        self.results = results

    def retrieve(self, query: Listing, k: int) -> list[str]:
        return self.results[query.listing_id][:k]


def test_retrieval_metrics_by_hand(catalog: dict[str, Listing], product_of: dict[str, str]) -> None:
    retriever = Scripted(
        {
            "swg-001": ["zpt-a02", "zmt-1001", "imt-501"],  # Wonka found at rank 2
            "swg-002": ["zmt-1002"],  # Amul 1 L found at rank 1
            "swg-003": ["zpt-a01", "zpt-a02"],  # Amul 500 ml missed
        }
    )
    queries = [catalog[lid] for lid in ("swg-001", "swg-002", "swg-013", "swg-003")]
    metrics = evaluate_retrieval(retriever, queries, product_of)  # swg-013 has no match: skipped
    assert metrics.queries == 3
    assert metrics.hit_at_1 == pytest.approx(1 / 3)
    assert metrics.hit_at_3 == pytest.approx(2 / 3)
    assert metrics.hit_at_5 == pytest.approx(2 / 3)
    assert metrics.mrr_at_5 == pytest.approx((0.5 + 1 + 0) / 3)


def test_retrieval_needs_at_least_one_answerable_query(
    catalog: dict[str, Listing], product_of: dict[str, str]
) -> None:
    with pytest.raises(ValueError, match="no query"):
        evaluate_retrieval(Scripted({}), [catalog["swg-013"]], product_of)


def test_both_retrievers_give_sane_metrics_on_the_real_catalog(
    catalog: dict[str, Listing], product_of: dict[str, str]
) -> None:
    listings = list(catalog.values())
    retrievers = [TokenRetriever(listings), ChromaRetriever(HashingEmbedder(), listings)]
    for retriever in retrievers:
        metrics = evaluate_retrieval(retriever, listings, product_of)
        assert metrics.queries > 0
        assert 0.0 <= metrics.hit_at_1 <= metrics.hit_at_3 <= metrics.hit_at_5 <= 1.0
        assert 0.0 <= metrics.mrr_at_5 <= metrics.hit_at_5
