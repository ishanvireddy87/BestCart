r"""Baselines for finding the offers that apply to a shopper: random, BM25 and dense MiniLM.

Writes evals/results/offers_baselines.json. Run: python evals\offers_baselines.py
"""

import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from bestcart.matching.embed import MODEL_NAME
from bestcart.offers.corpus import load_corpus
from bestcart.offers.metrics import evaluate
from bestcart.offers.queries import load_queries
from bestcart.offers.retrieval import Bm25Index, DenseIndex, random_ranker

RESULTS = Path(__file__).resolve().parent / "results" / "offers_baselines.json"


def main() -> None:
    docs = load_corpus()
    queries = load_queries()
    model = SentenceTransformer(MODEL_NAME)

    def encode(texts: list[str]) -> np.ndarray:
        return model.encode(texts, normalize_embeddings=True)

    rankers = {
        "random": random_ranker(docs, seed=0),
        "bm25": Bm25Index(docs).rank,
        "dense_minilm": DenseIndex(docs, encode).rank,
    }
    results: dict[str, dict] = {}
    print(f"{'ranker':<14}{'split':<6}{'n':>4}{'R@10':>8}{'R@20':>8}{'MRR':>8}{'nDCG@10':>9}")
    for name, ranker in rankers.items():
        for split in ("dev", "test"):
            subset = [query for query in queries if query.split == split]
            metrics = evaluate(ranker, subset)
            results[f"{name}/{split}"] = metrics.model_dump()
            print(
                f"{name:<14}{split:<6}{metrics.n:>4}{metrics.recall_at_10:>8.3f}"
                f"{metrics.recall_at_20:>8.3f}{metrics.mrr:>8.3f}{metrics.ndcg_at_10:>9.3f}"
            )
    mean_relevant = sum(len(q.relevant) for q in queries) / len(queries)
    results["context"] = {
        "documents": len(docs),
        "queries": len(queries),
        "mean_relevant_per_query": round(mean_relevant, 2),
        "note": "SYNTHETIC corpus and queries; labels come from the pricing engine",
    }
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"\nmean relevant offers per query: {mean_relevant:.1f} (of {len(docs)} documents)")


if __name__ == "__main__":
    main()
