r"""Evaluate the matching baselines on the synthetic labeled pairs.

Run from the project root: python evals\match_eval.py
Writes evals/results/match_baseline.json. Every number is measured, none is typed by hand.
"""

import json
from collections import Counter
from pathlib import Path

from bestcart.matching.baseline import SCORERS, Metrics, error_cases, run_baselines
from bestcart.matching.pairs import load_pairs

RESULTS = Path(__file__).resolve().parent / "results" / "match_baseline.json"


def scores(metrics: Metrics) -> dict[str, float | int]:
    return {
        **metrics.model_dump(),
        "precision": round(metrics.precision, 4),
        "recall": round(metrics.recall, 4),
        "f1": round(metrics.f1, 4),
        "accuracy": round(metrics.accuracy, 4),
    }


def main() -> None:
    pairs = load_pairs()
    test = [pair for pair in pairs if pair.split == "test"]
    results = run_baselines(pairs)

    print("| matcher | split | threshold | precision | recall | F1 |")
    print("|---|---|---|---|---|---|")
    for result in results:
        for split, metrics in (("train", result.train), ("test", result.test)):
            print(
                f"| {result.matcher} | {split} | {result.threshold:.3f} | "
                f"{metrics.precision:.3f} | {metrics.recall:.3f} | {metrics.f1:.3f} |"
            )

    for result in results:
        cases = error_cases(test, SCORERS[result.matcher], result.threshold)
        print(f"\n{result.matcher}: {len(cases)} test errors")
        for (outcome, kind), count in sorted(Counter((c.outcome, c.kind) for c in cases).items()):
            print(f"  {outcome} on {kind}: {count}")
        for case in cases[:6]:
            print(f"  {case.outcome} score={case.score:.2f}")
            print(f"    {case.left}")
            print(f"    {case.right}")

    RESULTS.write_text(
        json.dumps(
            [
                {
                    "matcher": result.matcher,
                    "threshold": result.threshold,
                    "train": scores(result.train),
                    "test": scores(result.test),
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
