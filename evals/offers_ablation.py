r"""Ablation of the offer-retrieval pipeline: filter, hybrid fusion, cross-encoder rerank.

RRF parameters are tuned on dev queries only; the table reports dev and test.
Writes evals/results/offers_ablation.json. Run: python evals\offers_ablation.py
"""

import functools
import json
from pathlib import Path

import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from bestcart.matching.embed import MODEL_NAME
from bestcart.offers.corpus import load_corpus
from bestcart.offers.hybrid import hybrid_ranker, tune, with_reranker
from bestcart.offers.metrics import evaluate_queries
from bestcart.offers.queries import load_queries
from bestcart.offers.retrieval import (
    Bm25Index,
    DenseIndex,
    ignore_platform,
    random_ranker,
    with_platform_filter,
)

RESULTS = Path(__file__).resolve().parent / "results" / "offers_ablation.json"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RERANK_TOP_N = 20


def main() -> None:
    docs = load_corpus()
    queries = load_queries()
    dev = [q for q in queries if q.split == "dev"]
    model = SentenceTransformer(MODEL_NAME)
    cross = CrossEncoder(RERANK_MODEL)

    def encode(texts: list[str]) -> np.ndarray:
        return model.encode(texts, normalize_embeddings=True)

    def score_pairs(query: str, passages: list[str]) -> list[float]:
        return cross.predict([(query, passage) for passage in passages]).tolist()

    bm25 = functools.cache(Bm25Index(docs).rank)
    dense = functools.cache(DenseIndex(docs, encode).rank)
    bm25_f = with_platform_filter(bm25, docs)
    dense_f = with_platform_filter(dense, docs)

    best, grid = tune(bm25_f, dense_f, dev)
    print(f"RRF tuned on dev only: k={best.k}, dense_weight={best.dense_weight}")
    for params, ndcg in grid:
        print(f"  dev grid  k={params.k:<4} w={params.dense_weight:<4} nDCG@10={ndcg:.3f}")

    texts = {doc.doc_id: doc.text for doc in docs}
    hybrid_f = hybrid_ranker(bm25_f, dense_f, best)
    rows = {
        "random (all docs)": ignore_platform(random_ranker(docs, seed=0)),
        "random + platform": with_platform_filter(random_ranker(docs, seed=0), docs),
        "bm25 + platform": bm25_f,
        "dense + platform": dense_f,
        "hybrid, no filter": hybrid_ranker(ignore_platform(bm25), ignore_platform(dense), best),
        "hybrid + platform": hybrid_f,
        "hybrid + platform + rerank": with_reranker(hybrid_f, texts, score_pairs, RERANK_TOP_N),
    }

    results: dict[str, object] = {
        "rrf_params": best.model_dump(),
        "dev_grid": [{**params.model_dump(), "dev_ndcg_at_10": ndcg} for params, ndcg in grid],
        "rerank_model": RERANK_MODEL,
        "rerank_top_n": RERANK_TOP_N,
        "note": "SYNTHETIC corpus and queries; RRF tuned on dev only; reranker not tuned",
    }
    print(f"\n{'row':<28}{'split':<6}{'R@10':>7}{'R@20':>7}{'MRR':>7}{'nDCG@10':>9}")
    for name, ranker in rows.items():
        for split in ("dev", "test"):
            subset = [q for q in queries if q.split == split]
            metrics = evaluate_queries(lambda q, r=ranker: r(q.text, q.platform), subset)
            results[f"{name}/{split}"] = metrics.model_dump()
            print(
                f"{name:<28}{split:<6}{metrics.recall_at_10:>7.3f}{metrics.recall_at_20:>7.3f}"
                f"{metrics.mrr:>7.3f}{metrics.ndcg_at_10:>9.3f}"
            )
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
