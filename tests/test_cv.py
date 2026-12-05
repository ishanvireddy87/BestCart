"""Tests for the cross-validation protocol."""

import pytest

from bestcart.matching.baseline import SCORERS, Metrics
from bestcart.matching.cv import CvResult, FoldResult, cross_validate
from bestcart.matching.folds import Fold, build_folds, load_folds
from bestcart.matching.pairs import Pair, load_catalog, load_products


@pytest.fixture(scope="module")
def folds() -> list[Fold]:
    return build_folds(load_folds(), load_products(), load_catalog())


def oracle(pair: Pair) -> float:
    return 1.0 if pair.label == 1 else 0.0


def constant(pair: Pair) -> float:
    return 0.5


def test_a_perfect_scorer_scores_one_everywhere(folds: list[Fold]) -> None:
    (result,) = cross_validate(folds, {"oracle": oracle})
    assert all(fold.metrics.f1 == 1.0 for fold in result.folds)
    assert result.pooled.f1 == 1.0
    assert result.macro_f1 == 1.0


def test_pooled_counts_cover_every_test_pair(folds: list[Fold]) -> None:
    (result,) = cross_validate(folds, {"constant": constant})
    pooled = result.pooled
    assert pooled.tp + pooled.fp + pooled.fn + pooled.tn == sum(len(f.test) for f in folds)
    assert pooled.fn == 0  # a constant scorer predicts 'match' for everything


def test_thresholds_never_see_test_labels(folds: list[Fold]) -> None:
    flipped = [
        fold.model_copy(
            update={"test": tuple(p.model_copy(update={"label": 1 - p.label}) for p in fold.test)}
        )
        for fold in folds
    ]
    before = cross_validate(folds, SCORERS)
    after = cross_validate(flipped, SCORERS)
    assert [[f.threshold for f in r.folds] for r in before] == [
        [f.threshold for f in r.folds] for r in after
    ]


def test_the_step_3_matchers_run_under_the_same_protocol(folds: list[Fold]) -> None:
    results = cross_validate(folds, SCORERS)
    assert [result.matcher for result in results] == ["string_only", "string_plus_rules"]
    assert all(len(result.folds) == 3 for result in results)


def test_pooled_and_macro_scores_by_hand() -> None:
    result = CvResult(
        matcher="m",
        folds=(
            FoldResult(
                fold=0, families=("a",), threshold=0.5, metrics=Metrics(tp=4, fp=0, fn=0, tn=1)
            ),
            FoldResult(
                fold=1, families=("b",), threshold=0.5, metrics=Metrics(tp=1, fp=1, fn=1, tn=0)
            ),
        ),
    )
    assert result.pooled == Metrics(tp=5, fp=1, fn=1, tn=1)
    assert result.pooled.f1 == pytest.approx(5 / 6)
    assert result.macro_f1 == pytest.approx(0.75)  # (1.0 + 0.5) / 2
