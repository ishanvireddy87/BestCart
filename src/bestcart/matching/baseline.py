"""String-similarity baselines for product matching.

Two baselines, both with the match threshold tuned on the train split only:
- string_only: Jaccard similarity of the name and size tokens.
- string_plus_rules: the same score, forced to 0.0 when the extracted attributes clearly
  disagree (different brand, size or pack count).
"""

import re
from collections.abc import Callable, Sequence
from typing import Literal

from pydantic import Field

from bestcart.matching.attributes import Attributes, extract_attributes, normalize
from bestcart.matching.pairs import Kind, Pair
from bestcart.models import DomainModel

Scorer = Callable[[Pair], float]
_BOUNDARY = re.compile(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)")


def tokens(text: str) -> frozenset[str]:
    """Normalised word tokens, with digits split from letters ('100ml' -> '100', 'ml')."""
    return frozenset(_BOUNDARY.sub(" ", normalize(text)).split())


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def string_score(pair: Pair) -> float:
    left = tokens(f"{pair.left_name} {pair.left_size or ''}")
    right = tokens(f"{pair.right_name} {pair.right_size or ''}")
    return jaccard(left, right)


def veto_reason(left: Attributes, right: Attributes) -> str | None:
    """Why two listings cannot be the same product, or None if nothing clearly disagrees."""
    if left.brand and right.brand and left.brand != right.brand:
        return "brand differs"
    if left.unit and right.unit and (left.unit, left.quantity) != (right.unit, right.quantity):
        return "size differs"
    if left.pack_count != right.pack_count:
        return "pack count differs"
    return None


def rules_score(pair: Pair) -> float:
    left = extract_attributes(pair.left_name, pair.left_size)
    right = extract_attributes(pair.right_name, pair.right_size)
    return 0.0 if veto_reason(left, right) else string_score(pair)


SCORERS: dict[str, Scorer] = {
    "string_only": string_score,
    "string_plus_rules": rules_score,
}


class Metrics(DomainModel):
    """Confusion counts with the usual derived scores. Zero denominators give 0.0."""

    tp: int = Field(ge=0)
    fp: int = Field(ge=0)
    fn: int = Field(ge=0)
    tn: int = Field(ge=0)

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        total = self.precision + self.recall
        return 2 * self.precision * self.recall / total if total else 0.0

    @property
    def accuracy(self) -> float:
        count = self.tp + self.fp + self.fn + self.tn
        return (self.tp + self.tn) / count if count else 0.0


def evaluate(pairs: Sequence[Pair], scorer: Scorer, threshold: float) -> Metrics:
    """Predict 'same product' when score >= threshold and count the outcomes."""
    tp = fp = fn = tn = 0
    for pair in pairs:
        actual = pair.label == 1
        predicted = scorer(pair) >= threshold
        tp += actual and predicted
        fp += predicted and not actual
        fn += actual and not predicted
        tn += not actual and not predicted
    return Metrics(tp=tp, fp=fp, fn=fn, tn=tn)


def tune_threshold(pairs: Sequence[Pair], scorer: Scorer) -> float:
    """The threshold with the best F1 on these pairs. Ties go to the lowest threshold."""
    if not pairs:
        raise ValueError("cannot tune a threshold on no pairs")
    scores = {pair.pair_id: scorer(pair) for pair in pairs}
    best_threshold, best_f1 = 0.0, -1.0
    for threshold in sorted(set(scores.values())):
        f1 = evaluate(pairs, lambda pair: scores[pair.pair_id], threshold).f1
        if f1 > best_f1:
            best_threshold, best_f1 = threshold, f1
    return best_threshold


class BaselineResult(DomainModel):
    matcher: str
    threshold: float
    train: Metrics
    test: Metrics


def run_baselines(pairs: Sequence[Pair]) -> list[BaselineResult]:
    """Tune each baseline on the train pairs, then score train and test with that threshold."""
    train = [pair for pair in pairs if pair.split == "train"]
    test = [pair for pair in pairs if pair.split == "test"]
    results = []
    for name, scorer in SCORERS.items():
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


class ErrorCase(DomainModel):
    pair_id: str
    kind: Kind
    outcome: Literal["false_positive", "false_negative"]
    score: float
    left: str
    right: str


def error_cases(pairs: Sequence[Pair], scorer: Scorer, threshold: float) -> list[ErrorCase]:
    """Every misclassified pair, most confidently wrong first."""
    cases = []
    for pair in pairs:
        score = scorer(pair)
        predicted = score >= threshold
        if predicted == (pair.label == 1):
            continue
        cases.append(
            ErrorCase(
                pair_id=pair.pair_id,
                kind=pair.kind,
                outcome="false_positive" if predicted else "false_negative",
                score=score,
                left=f"{pair.left_platform}: {pair.left_name} | {pair.left_size or '-'}",
                right=f"{pair.right_platform}: {pair.right_name} | {pair.right_size or '-'}",
            )
        )
    return sorted(cases, key=lambda case: -abs(case.score - threshold))
