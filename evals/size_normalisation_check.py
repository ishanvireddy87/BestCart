"""Does comparing sizes by value help the string baseline? Tuned on train, scored on test.

Reports the plain string score, the size-normalised one and the rules score side by side.
Data is the synthetic labelled pairs from Step 3.
"""

import json
from pathlib import Path

from bestcart.matching.baseline import evaluate, rules_score, string_score, tune_threshold
from bestcart.matching.pairs import load_pairs
from bestcart.matching.sizenorm import string_size_score

RESULTS = Path(__file__).resolve().parents[1] / "evals" / "results" / "size_normalisation.json"
SCORERS = {
    "string_only": string_score,
    "string_size_normalised": string_size_score,
    "string_plus_rules": rules_score,
}


def number(metrics, name: str) -> float:
    value = getattr(metrics, name)
    return value() if callable(value) else value


def main() -> None:
    pairs = load_pairs()
    train = [p for p in pairs if p.split == "train"]
    test = [p for p in pairs if p.split == "test"]
    results: dict[str, object] = {}
    print(f"{'scorer':<24}{'thr':>6}{'prec':>8}{'recall':>8}{'f1':>8}   (test, n={len(test)})")
    for name, scorer in SCORERS.items():
        threshold = tune_threshold(train, scorer)
        metrics = evaluate(test, scorer, threshold)
        row = {
            "threshold": threshold,
            "precision": round(number(metrics, "precision"), 3),
            "recall": round(number(metrics, "recall"), 3),
            "f1": round(number(metrics, "f1"), 3),
            "counts": metrics.model_dump(),
        }
        results[name] = row
        print(
            f"{name:<24}{threshold:>6.2f}{row['precision']:>8.3f}"
            f"{row['recall']:>8.3f}{row['f1']:>8.3f}"
        )
    results["note"] = "SYNTHETIC pairs; threshold tuned on train only, scored once on test"
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
