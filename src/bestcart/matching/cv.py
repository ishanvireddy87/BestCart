"""Cross-validation: the same protocol for every matcher.

For each fold, the threshold is tuned on that fold's train pairs only, then the held-out
test pairs are scored once.
"""

from collections.abc import Mapping, Sequence
from statistics import fmean

from bestcart.matching.baseline import Metrics, Scorer, evaluate, tune_threshold
from bestcart.matching.folds import Fold
from bestcart.models import DomainModel


class FoldResult(DomainModel):
    fold: int
    families: tuple[str, ...]
    threshold: float
    metrics: Metrics


class CvResult(DomainModel):
    matcher: str
    folds: tuple[FoldResult, ...]

    @property
    def pooled(self) -> Metrics:
        """Confusion counts summed over all folds (micro-average)."""
        return Metrics(
            tp=sum(result.metrics.tp for result in self.folds),
            fp=sum(result.metrics.fp for result in self.folds),
            fn=sum(result.metrics.fn for result in self.folds),
            tn=sum(result.metrics.tn for result in self.folds),
        )

    @property
    def macro_f1(self) -> float:
        """The mean of the per-fold F1 scores."""
        return fmean(result.metrics.f1 for result in self.folds)


def cross_validate(folds: Sequence[Fold], scorers: Mapping[str, Scorer]) -> list[CvResult]:
    results = []
    for name, scorer in scorers.items():
        fold_results = []
        for fold in folds:
            threshold = tune_threshold(fold.train, scorer)
            fold_results.append(
                FoldResult(
                    fold=fold.index,
                    families=fold.families,
                    threshold=threshold,
                    metrics=evaluate(fold.test, scorer, threshold),
                )
            )
        results.append(CvResult(matcher=name, folds=tuple(fold_results)))
    return results
