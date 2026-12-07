"""Tests for the calibrated cross-validation protocol."""

import pytest

from bestcart.matching.baseline import Metrics
from bestcart.matching.calibrated import EvalResult, MethodResult, calibrated_cv, fixed
from bestcart.matching.folds import Fold, build_folds, load_folds
from bestcart.matching.pairs import Pair, load_catalog, load_products


@pytest.fixture(scope="module")
def folds() -> list[Fold]:
    return build_folds(load_folds(), load_products(), load_catalog())


def oracle(pair: Pair) -> float:
    return 1.0 if pair.label == 1 else 0.0


def constant(pair: Pair) -> float:
    return 0.5


def listing_ids(pairs: tuple[Pair, ...] | list[Pair]) -> set[str]:
    return {lid for pair in pairs for lid in (pair.left_id, pair.right_id)}


def test_every_fold_is_tested_by_two_models_that_never_saw_it(folds: list[Fold]) -> None:
    (result,) = calibrated_cv(folds, {"oracle": fixed(oracle)})
    assert len(result.evaluations) == 6
    for test_fold in range(3):
        mine = [e for e in result.evaluations if e.test_fold == test_fold]
        first, second = sorted({0, 1, 2} - {test_fold})
        roles = {(e.train_fold, e.calibration_fold) for e in mine}
        assert roles == {(first, second), (second, first)}
        assert all(len({e.test_fold, e.train_fold, e.calibration_fold}) == 3 for e in mine)


def test_a_model_is_fitted_once_per_training_fold_on_that_fold_only(folds: list[Fold]) -> None:
    calls: list[tuple[int, set[str]]] = []

    def fit(train_fold: int, pairs: list[Pair]):
        calls.append((train_fold, listing_ids(pairs)))
        return oracle

    calibrated_cv(folds, {"m": fit})
    assert sorted(index for index, _ in calls) == [0, 1, 2]
    by_fold = {fold.index: listing_ids(fold.test) for fold in folds}
    for index, seen in calls:
        assert seen <= by_fold[index]
        for other, ids in by_fold.items():
            if other != index:
                assert seen.isdisjoint(ids)


def test_a_perfect_matcher_scores_one_on_every_metric(folds: list[Fold]) -> None:
    (result,) = calibrated_cv(folds, {"oracle": fixed(oracle)})
    for key in ("precision", "recall", "f1", "roc_auc", "average_precision"):
        assert result.macro(key) == pytest.approx(1.0)


def test_an_uninformative_matcher_is_at_chance_on_auc(folds: list[Fold]) -> None:
    (result,) = calibrated_cv(folds, {"constant": fixed(constant)})
    assert result.macro("roc_auc") == pytest.approx(0.5)


def test_at_least_three_folds_are_needed(folds: list[Fold]) -> None:
    with pytest.raises(ValueError, match="three folds"):
        calibrated_cv(folds[:2], {"oracle": fixed(oracle)})


def evaluation(test_fold: int, metrics: Metrics, auc: float) -> EvalResult:
    return EvalResult(
        test_fold=test_fold,
        train_fold=9,
        calibration_fold=8,
        threshold=0.5,
        metrics=metrics,
        roc_auc=auc,
        average_precision=auc,
    )


def test_fold_means_and_the_macro_average_by_hand() -> None:
    perfect = Metrics(tp=1, fp=0, fn=0, tn=1)  # F1 1.0
    half = Metrics(tp=1, fp=1, fn=1, tn=0)  # F1 0.5
    result = MethodResult(
        method="m",
        evaluations=(
            evaluation(0, perfect, 0.9),
            evaluation(0, half, 0.7),
            evaluation(1, half, 0.6),
        ),
    )
    assert result.fold_mean(0, "f1") == pytest.approx(0.75)
    assert result.fold_mean(1, "f1") == pytest.approx(0.5)
    # fold means averaged: (0.75 + 0.5) / 2, not the mean over the three evaluations
    assert result.macro("f1") == pytest.approx(0.625)
    assert result.macro("roc_auc") == pytest.approx(0.7)  # (0.8 + 0.6) / 2
