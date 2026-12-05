r"""The 'before' numbers for Step 4: every Step 3 matcher under 3-fold family-grouped CV.

Run from the project root: python evals\cv_baselines.py
Writes evals/results/cv_baselines.json.
"""

import json
from pathlib import Path

from match_eval import scores

from bestcart.matching.baseline import SCORERS
from bestcart.matching.compare import with_rules
from bestcart.matching.cv import cross_validate
from bestcart.matching.embed import EmbeddingScorer, SentenceTransformerEmbedder, listing_text
from bestcart.matching.folds import build_folds, load_folds
from bestcart.matching.pairs import load_catalog, load_products

RESULTS = Path(__file__).resolve().parent / "results" / "cv_baselines.json"


def main() -> None:
    catalog = load_catalog()
    folds = build_folds(load_folds(), load_products(), catalog)
    for fold in folds:
        kinds = {k: sum(p.kind == k for p in fold.test) for k in ("positive", "hard_negative")}
        print(
            f"fold {fold.index} holds out {'+'.join(fold.families)}: "
            f"{len(fold.train)} train pairs, {len(fold.test)} test pairs, {kinds}"
        )

    minilm = EmbeddingScorer(SentenceTransformerEmbedder())
    minilm.warm([listing_text(item.name, item.size_label) for item in catalog.values()])
    scorers = {**SCORERS, "minilm": minilm, "minilm_plus_rules": with_rules(minilm)}
    results = cross_validate(folds, scorers)

    print("\nPER FOLD (threshold tuned on that fold's train pairs only)")
    print("| matcher | fold | held-out families | threshold | precision | recall | F1 |")
    print("|---|---|---|---|---|---|---|")
    for result in results:
        for fold in result.folds:
            m = fold.metrics
            print(
                f"| {result.matcher} | {fold.fold} | {'+'.join(fold.families)} | "
                f"{fold.threshold:.3f} | {m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} |"
            )

    print("\nPOOLED OVER ALL FOLDS")
    print("| matcher | precision | recall | F1 | macro F1 |")
    print("|---|---|---|---|---|")
    for result in results:
        m = result.pooled
        print(
            f"| {result.matcher} | {m.precision:.3f} | {m.recall:.3f} | {m.f1:.3f} | "
            f"{result.macro_f1:.3f} |"
        )

    RESULTS.write_text(
        json.dumps(
            [
                {
                    "matcher": result.matcher,
                    "pooled": scores(result.pooled),
                    "macro_f1": round(result.macro_f1, 4),
                    "folds": [
                        {
                            "fold": fold.fold,
                            "families": list(fold.families),
                            "threshold": fold.threshold,
                            **scores(fold.metrics),
                        }
                        for fold in result.folds
                    ],
                }
                for result in results
            ],
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nsaved {RESULTS}")


if __name__ == "__main__":
    main()
