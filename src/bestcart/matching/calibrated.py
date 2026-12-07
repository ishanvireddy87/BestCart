"""Calibrated cross-validation for learned matchers.

For each held-out fold, a matcher is trained on one of the other folds, its threshold is
tuned on the remaining fold, and it is tested on the held-out fold. Both assignments are
run. Train, calibration and test therefore never share a family, and the threshold is never
tuned on pairs the model was trained on.
"""

from collections.abc import Callable, Mapping, Sequence
from itertools import permutations
from statistics import fmean
from typing import Literal

from bestcart.matching.baseline import Metrics, Scorer, evaluate, tune_threshold
from bestcart.matching.folds import Fold
from bestcart.matching.pairs import Pair
from bestcart.matching.ranking import average_precision, roc_auc
from bestcart.models import DomainModel

# fit(train_fold_index, train_pairs) -> a scorer. Non-learned matchers ignore the pairs.
Fit = Callable[[int, Sequence[Pair]], Scorer]
Key = Literal["precision", "recall", "f1", "roc_auc", "average_precision"]


def fixed(scorer: Scorer) -> Fit:
    """A matcher that needs no training."""

    def fit(train_fold: int, pairs: Sequence[Pair]) -> Scorer:
        return scorer

    return fit


class EvalResult(DomainModel):
    test_fold: int
    train_fold: int
    calibration_fold: int
    threshold: float
    metrics: Metrics
    roc_auc: float
    average_precision: float


def _value(result: EvalResult, key: Key) -> float:
    if key in ("precision", "recall", "f1"):
        return getattr(result.metrics, key)
    return getattr(result, key)


class MethodResult(DomainModel):
    method: str
    evaluations: tuple[EvalResult, ...]

    def fold_mean(self, test_fold: int, key: Key) -> float:
        """The mean over the models that were tested on this held-out fold."""
        return fmean(_value(r, key) for r in self.evaluations if r.test_fold == test_fold)

    def macro(self, key: Key) -> float:
        """The mean of the per-fold means, so every held-out fold counts equally."""
        folds = sorted({result.test_fold for result in self.evaluations})
        return fmean(self.fold_mean(fold, key) for fold in folds)


def calibrated_cv(folds: Sequence[Fold], methods: Mapping[str, Fit]) -> list[MethodResult]:
    if len(folds) < 3:
        raise ValueError("calibrated cross-validation needs at least three folds")
    pool = {fold.index: fold.test for fold in folds}  # the pairs inside each fold's families
    indices = sorted(pool)
    results = []
    for name, fit in methods.items():
        scorers: dict[int, Scorer] = {}
        evaluations = []
        for test_fold in indices:
            others = [index for index in indices if index != test_fold]
            for train_fold, calibration_fold in permutations(others, 2):
                if train_fold not in scorers:
                    scorers[train_fold] = fit(train_fold, pool[train_fold])
                scorer = scorers[train_fold]
                threshold = tune_threshold(pool[calibration_fold], scorer)
                evaluations.append(
                    EvalResult(
                        test_fold=test_fold,
                        train_fold=train_fold,
                        calibration_fold=calibration_fold,
                        threshold=threshold,
                        metrics=evaluate(pool[test_fold], scorer, threshold),
                        roc_auc=roc_auc(pool[test_fold], scorer),
                        average_precision=average_precision(pool[test_fold], scorer),
                    )
                )
        results.append(MethodResult(method=name, evaluations=tuple(evaluations)))
    return results
