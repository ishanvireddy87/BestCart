"""Run any set of pair scorers through the same protocol, and add the attribute rules."""

from collections.abc import Mapping, Sequence

from bestcart.matching.attributes import extract_attributes
from bestcart.matching.baseline import (
    BaselineResult,
    Scorer,
    evaluate,
    tune_threshold,
    veto_reason,
)
from bestcart.matching.pairs import Pair


def with_rules(scorer: Scorer) -> Scorer:
    """The same scorer, forced to 0.0 when brand, size or pack count clearly disagree."""

    def ruled(pair: Pair) -> float:
        left = extract_attributes(pair.left_name, pair.left_size)
        right = extract_attributes(pair.right_name, pair.right_size)
        return 0.0 if veto_reason(left, right) else scorer(pair)

    return ruled


def run_scorers(pairs: Sequence[Pair], scorers: Mapping[str, Scorer]) -> list[BaselineResult]:
    """Tune each scorer's threshold on the train pairs only, then score train and test."""
    train = [pair for pair in pairs if pair.split == "train"]
    test = [pair for pair in pairs if pair.split == "test"]
    results = []
    for name, scorer in scorers.items():
        threshold = tune_threshold(train, scorer)
        results.append(
            BaselineResult(
                matcher=name,
                threshold=threshold,
                train=evaluate(train, scorer, threshold),
                test=evaluate(test, scorer, threshold),
            )
        )
    return results
