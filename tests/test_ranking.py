"""Tests for the threshold-free ranking metrics."""

import pytest

from bestcart.matching.pairs import Pair, load_pairs
from bestcart.matching.ranking import average_precision, roc_auc

SCORES = {"a": 0.9, "b": 0.8, "c": 0.7, "d": 0.1}


def pair(pair_id: str, label: int) -> Pair:
    return load_pairs()[0].model_copy(update={"pair_id": pair_id, "label": label})


PAIRS = [pair("a", 1), pair("b", 0), pair("c", 1), pair("d", 0)]


def by_id(item: Pair) -> float:
    return SCORES[item.pair_id]


def test_auc_and_average_precision_by_hand() -> None:
    # match .9 beats both non-matches; match .7 beats only the .1 non-match -> 3 of 4 pairs
    assert roc_auc(PAIRS, by_id) == pytest.approx(0.75)
    # recall 0.5 at precision 1, then recall 1.0 at precision 2/3
    assert average_precision(PAIRS, by_id) == pytest.approx(0.5 * 1 + 0.5 * (2 / 3))


def test_a_perfect_ranking_scores_one() -> None:
    perfect = [pair("a", 1), pair("b", 1), pair("c", 0), pair("d", 0)]
    assert roc_auc(perfect, by_id) == 1.0
    assert average_precision(perfect, by_id) == 1.0


def test_tied_scores_are_chance() -> None:
    def flat(item: Pair) -> float:
        return 0.5

    assert roc_auc(PAIRS, flat) == pytest.approx(0.5)
    assert average_precision(PAIRS, flat) == pytest.approx(0.5)


def test_only_the_ranking_matters_not_the_scale() -> None:
    def squashed(item: Pair) -> float:
        return SCORES[item.pair_id] ** 3

    assert roc_auc(PAIRS, squashed) == roc_auc(PAIRS, by_id)
    assert average_precision(PAIRS, squashed) == pytest.approx(average_precision(PAIRS, by_id))


@pytest.mark.parametrize("metric", [roc_auc, average_precision])
def test_both_classes_are_required(metric) -> None:
    with pytest.raises(ValueError, match="at least one match"):
        metric([pair("a", 1), pair("c", 1)], by_id)
