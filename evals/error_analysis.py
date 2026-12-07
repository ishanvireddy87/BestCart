r"""Error analysis for the matchers that need no training, under the calibrated protocol.

Each held-out fold is scored with a threshold tuned on each of the two other folds. The
'best-possible F1' column is a DIAGNOSTIC: it picks the threshold with the test fold's own
labels, so it is not a result. It separates 'ranks badly' from 'threshold does not transfer'.
Run from the project root: python evals\error_analysis.py
Writes evals/results/error_analysis.md.
"""

from collections import Counter
from pathlib import Path

from bestcart.matching.baseline import (
    SCORERS,
    ErrorCase,
    Scorer,
    error_cases,
    evaluate,
    tune_threshold,
)
from bestcart.matching.compare import with_rules
from bestcart.matching.embed import EmbeddingScorer, SentenceTransformerEmbedder, listing_text
from bestcart.matching.folds import build_folds, load_folds
from bestcart.matching.pairs import load_catalog, load_products

OUT = Path(__file__).resolve().parent / "results" / "error_analysis.md"
EXAMPLES = ("string_plus_rules", "minilm_plus_rules")
SHOWN = 8


def main() -> None:
    catalog = load_catalog()
    folds = build_folds(load_folds(), load_products(), catalog)
    pool = {fold.index: fold.test for fold in folds}
    names = {fold.index: "+".join(fold.families) for fold in folds}
    totals = Counter(pair.kind for pairs in pool.values() for pair in pairs)
    calibrations = len(pool) - 1

    minilm = EmbeddingScorer(SentenceTransformerEmbedder())
    minilm.warm([listing_text(item.name, item.size_label) for item in catalog.values()])
    scorers: dict[str, Scorer] = {
        **SCORERS,
        "minilm": minilm,
        "minilm_plus_rules": with_rules(minilm),
    }
    thresholds = {
        (name, fold): tune_threshold(pool[fold], scorer)
        for name, scorer in scorers.items()
        for fold in pool
    }

    lines: list[str] = []

    def emit(text: str = "") -> None:
        print(text)
        lines.append(text)

    emit("## Calibrated F1 vs the best F1 any threshold could reach (diagnostic)")
    emit()
    emit("| matcher | held-out families | calibrated F1 | best-possible F1 (uses test labels) |")
    emit("|---|---|---|---|")
    for name, scorer in scorers.items():
        for test_fold in pool:
            others = [fold for fold in pool if fold != test_fold]
            scores = [evaluate(pool[test_fold], scorer, thresholds[name, j]).f1 for j in others]
            best = evaluate(pool[test_fold], scorer, thresholds[name, test_fold]).f1
            emit(f"| {name} | {names[test_fold]} | {sum(scores) / len(scores):.3f} | {best:.3f} |")

    emit()
    emit("## Errors by kind")
    emit()
    emit(
        f"Summed over the {len(pool)} held-out folds and averaged over the {calibrations} "
        f"calibrations. Pairs: {totals['positive']} matches, {totals['hard_negative']} hard "
        f"non-matches, {totals['easy_negative']} easy non-matches."
    )
    emit()
    emit("| matcher | missed matches | false matches on hard negatives | on easy negatives |")
    emit("|---|---|---|---|")
    worst: dict[str, dict[str, tuple[float, ErrorCase, int]]] = {}
    for name, scorer in scorers.items():
        counts: Counter[tuple[str, str]] = Counter()
        confident: dict[str, tuple[float, ErrorCase, int]] = {}
        for test_fold in pool:
            for calibration_fold in (fold for fold in pool if fold != test_fold):
                threshold = thresholds[name, calibration_fold]
                for case in error_cases(pool[test_fold], scorer, threshold):
                    counts[case.outcome, case.kind] += 1
                    gap = abs(case.score - threshold)
                    if case.pair_id not in confident or gap > confident[case.pair_id][0]:
                        confident[case.pair_id] = (gap, case, test_fold)
        worst[name] = confident
        missed = counts["false_negative", "positive"] / calibrations
        hard = counts["false_positive", "hard_negative"] / calibrations
        easy = counts["false_positive", "easy_negative"] / calibrations
        emit(
            f"| {name} | {missed:.1f} of {totals['positive']} | "
            f"{hard:.1f} of {totals['hard_negative']} | {easy:.1f} of {totals['easy_negative']} |"
        )

    for name in EXAMPLES:
        emit()
        emit(f"## {name}: most confident mistakes")
        emit()
        ranked = sorted(worst[name].values(), key=lambda item: -item[0])[:SHOWN]
        for _, case, test_fold in ranked:
            held_out = names[test_fold]
            emit(f"- {case.outcome} on {case.kind}, held-out {held_out}, score {case.score:.2f}")
            emit(f"  - {case.left}")
            emit(f"  - {case.right}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nsaved {OUT}")


if __name__ == "__main__":
    main()
