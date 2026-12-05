r"""Evaluate MiniLM embeddings (with and without the rule layer) against the string baselines.

Run from the project root: python evals\embed_eval.py
Needs the 'ml' extra and a first-time model download. Writes evals/results/embed_baseline.json.
"""

import json
from collections import Counter
from pathlib import Path

from match_eval import scores

from bestcart.matching.baseline import SCORERS, error_cases
from bestcart.matching.compare import run_scorers, with_rules
from bestcart.matching.embed import EmbeddingScorer, SentenceTransformerEmbedder, listing_text
from bestcart.matching.pairs import load_catalog, load_pairs, load_products
from bestcart.matching.retrieval import (
    ChromaRetriever,
    RetrievalMetrics,
    TokenRetriever,
    evaluate_retrieval,
)

RESULTS = Path(__file__).resolve().parent / "results" / "embed_baseline.json"


def retrieval_row(name: str, split: str, metrics: RetrievalMetrics) -> str:
    return (
        f"| {name} | {split} | {metrics.queries} | {metrics.hit_at_1:.3f} | "
        f"{metrics.hit_at_3:.3f} | {metrics.hit_at_5:.3f} | {metrics.mrr_at_5:.3f} |"
    )


def main() -> None:
    pairs = load_pairs()
    test = [pair for pair in pairs if pair.split == "test"]
    catalog = load_catalog()
    listings = list(catalog.values())
    products = load_products().products

    embedder = SentenceTransformerEmbedder()
    minilm = EmbeddingScorer(embedder)
    minilm.warm(
        [listing_text(p.left_name, p.left_size) for p in pairs]
        + [listing_text(p.right_name, p.right_size) for p in pairs]
    )
    scorers = {**SCORERS, "minilm": minilm, "minilm_plus_rules": with_rules(minilm)}
    results = run_scorers(pairs, scorers)

    print("PAIR CLASSIFICATION (threshold tuned on train only)")
    print("| matcher | split | threshold | precision | recall | F1 |")
    print("|---|---|---|---|---|---|")
    for result in results:
        for split, metrics in (("train", result.train), ("test", result.test)):
            print(
                f"| {result.matcher} | {split} | {result.threshold:.3f} | "
                f"{metrics.precision:.3f} | {metrics.recall:.3f} | {metrics.f1:.3f} |"
            )

    for result in results[2:]:
        cases = error_cases(test, scorers[result.matcher], result.threshold)
        print(f"\n{result.matcher}: {len(cases)} test errors")
        for (outcome, kind), count in sorted(Counter((c.outcome, c.kind) for c in cases).items()):
            print(f"  {outcome} on {kind}: {count}")
        for case in cases[:6]:
            print(f"  {case.outcome} score={case.score:.2f}")
            print(f"    {case.left}")
            print(f"    {case.right}")

    product_of = {lid: name for name, label in products.items() for lid in label.listings}
    split_of = {lid: label.split for label in products.values() for lid in label.listings}
    retrievers = {
        "token_jaccard": TokenRetriever(listings),
        "minilm_chroma": ChromaRetriever(embedder, listings),
    }
    print("\nTOP-K RETRIEVAL (query = a listing, target = same product on another platform)")
    print("| retriever | query split | queries | hit@1 | hit@3 | hit@5 | MRR@5 |")
    print("|---|---|---|---|---|---|---|")
    retrieval: dict[str, dict[str, dict[str, float | int]]] = {}
    for name, retriever in retrievers.items():
        retrieval[name] = {}
        for split in ("train", "test"):
            queries = [item for item in listings if split_of[item.listing_id] == split]
            metrics = evaluate_retrieval(retriever, queries, product_of)
            print(retrieval_row(name, split, metrics))
            retrieval[name][split] = metrics.model_dump()

    RESULTS.write_text(
        json.dumps(
            {
                "pairs": [
                    {
                        "matcher": r.matcher,
                        "threshold": r.threshold,
                        "train": scores(r.train),
                        "test": scores(r.test),
                    }
                    for r in results
                ],
                "retrieval": retrieval,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nsaved {RESULTS}")


if __name__ == "__main__":
    main()
