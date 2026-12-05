"""Tests for the string baselines, the metrics maths and the threshold tuning."""

import pytest

from bestcart.matching.attributes import extract_attributes
from bestcart.matching.baseline import (
    SCORERS,
    Metrics,
    error_cases,
    evaluate,
    jaccard,
    rules_score,
    run_baselines,
    string_score,
    tokens,
    tune_threshold,
    veto_reason,
)
from bestcart.matching.pairs import Kind, Pair, load_pairs

VETO_CASES = [
    (("Amul Vanilla Ice Cream", "1 L"), ("Amul Vanilla Ice Cream", "500 ml"), "size differs"),
    (
        ("Maggi Masala Noodles", "70 g"),
        ("Maggi Masala Noodles Pack of 4", "280 g"),
        "size differs",
    ),
    (
        ("Maggi Masala Noodles 70 g", None),
        ("Maggi Masala Noodles 70 g Pack of 4", None),
        "pack count differs",
    ),
    (("Lays Chips", "52 g"), ("Cadbury Dairy Milk", "52 g"), "brand differs"),
    (("Paneer Tikka Roll", None), ("Paneer Tikka Kathi Roll", None), None),
    (("Amul Vanilla Ice Cream", "1 L"), ("Amul Vanilla Ice Cream", None), None),
    (("Paneer Roll", None), ("Amul Vanilla", None), None),
]


def make_pair(
    left: tuple[str, str | None],
    right: tuple[str, str | None],
    label: int = 0,
    kind: Kind = "easy_negative",
    pair_id: str = "p",
) -> Pair:
    return Pair(
        pair_id=pair_id,
        label=label,
        kind=kind,
        split="train",
        left_id="l",
        left_platform="A",
        left_name=left[0],
        left_size=left[1],
        right_id="r",
        right_platform="B",
        right_name=right[0],
        right_size=right[1],
    )


def test_tokens_are_normalised_and_split_digits_from_letters() -> None:
    assert tokens("Wonka Nerds Gelato 100ml") == {"wonka", "nerds", "gelato", "100", "ml"}
    assert tokens("Lay's Chips (52 gm)") == {"lays", "chips", "52", "gm"}
    assert tokens("") == frozenset()


def test_jaccard_by_hand() -> None:
    assert jaccard(frozenset("abc"), frozenset("bcd")) == pytest.approx(0.5)
    assert jaccard(frozenset("ab"), frozenset("ab")) == 1.0
    assert jaccard(frozenset("ab"), frozenset("cd")) == 0.0
    assert jaccard(frozenset(), frozenset()) == 0.0


def test_string_score_by_hand() -> None:
    left = ("Amul Vanilla Ice Cream Tub", "1 L")
    right = ("Amul Vanilla Ice Cream Tub", "500 ml")
    pair = make_pair(left, right)
    assert string_score(pair) == pytest.approx(5 / 9)  # 5 shared tokens of 9 distinct


@pytest.mark.parametrize(("left", "right", "reason"), VETO_CASES)
def test_veto_reasons(
    left: tuple[str, str | None], right: tuple[str, str | None], reason: str | None
) -> None:
    assert veto_reason(extract_attributes(*left), extract_attributes(*right)) == reason


def test_rules_zero_a_clear_disagreement_and_otherwise_keep_the_string_score() -> None:
    sizes = make_pair(("Amul Vanilla Ice Cream", "1 L"), ("Amul Vanilla Ice Cream", "500 ml"))
    assert rules_score(sizes) == 0.0
    assert string_score(sizes) > 0.0
    rolls = make_pair(("Paneer Tikka Roll", None), ("Paneer Tikka Kathi Roll", None))
    assert rules_score(rolls) == string_score(rolls) == pytest.approx(0.75)


def test_metrics_by_hand() -> None:
    metrics = Metrics(tp=6, fp=2, fn=2, tn=10)
    assert metrics.precision == pytest.approx(0.75)
    assert metrics.recall == pytest.approx(0.75)
    assert metrics.f1 == pytest.approx(0.75)
    assert metrics.accuracy == pytest.approx(0.8)


def test_metrics_with_zero_denominators_are_zero_not_errors() -> None:
    metrics = Metrics(tp=0, fp=0, fn=3, tn=1)
    assert (metrics.precision, metrics.recall, metrics.f1) == (0.0, 0.0, 0.0)
    assert Metrics(tp=0, fp=0, fn=0, tn=0).accuracy == 0.0


SCORES = {"p1": 0.9, "p2": 0.8, "n1": 0.3, "n2": 0.2}
TINY = [
    make_pair(("a", None), ("b", None), label=1, kind="positive", pair_id="p1"),
    make_pair(("a", None), ("b", None), label=1, kind="positive", pair_id="p2"),
    make_pair(("a", None), ("b", None), label=0, kind="hard_negative", pair_id="n1"),
    make_pair(("a", None), ("b", None), label=0, kind="easy_negative", pair_id="n2"),
]


def tiny_scorer(pair: Pair) -> float:
    return SCORES[pair.pair_id]


def test_evaluate_counts_outcomes() -> None:
    assert evaluate(TINY, tiny_scorer, 0.85) == Metrics(tp=1, fp=0, fn=1, tn=2)


def test_tuning_finds_the_separating_threshold() -> None:
    threshold = tune_threshold(TINY, tiny_scorer)
    assert threshold == 0.8
    assert evaluate(TINY, tiny_scorer, threshold).f1 == 1.0


def test_tuning_needs_pairs() -> None:
    with pytest.raises(ValueError, match="no pairs"):
        tune_threshold([], tiny_scorer)


def test_error_cases_are_listed_most_confident_first() -> None:
    cases = error_cases(TINY, tiny_scorer, 0.85)
    assert [(case.pair_id, case.outcome) for case in cases] == [("p2", "false_negative")]
    cases = error_cases(TINY, tiny_scorer, 0.25)
    assert [case.pair_id for case in cases] == ["n1"]
    assert cases[0].outcome == "false_positive"


@pytest.fixture(scope="module")
def pairs() -> list[Pair]:
    return load_pairs()


def test_both_baselines_are_scored_on_every_pair(pairs: list[Pair]) -> None:
    results = run_baselines(pairs)
    assert [result.matcher for result in results] == ["string_only", "string_plus_rules"]
    sizes = {split: sum(pair.split == split for pair in pairs) for split in ("train", "test")}
    for result in results:
        for split, metrics in (("train", result.train), ("test", result.test)):
            assert metrics.tp + metrics.fp + metrics.fn + metrics.tn == sizes[split]


def test_the_threshold_never_sees_test_labels(pairs: list[Pair]) -> None:
    flipped = [
        pair.model_copy(update={"label": 1 - pair.label}) if pair.split == "test" else pair
        for pair in pairs
    ]
    before = [result.threshold for result in run_baselines(pairs)]
    after = [result.threshold for result in run_baselines(flipped)]
    assert before == after


def test_error_cases_agree_with_the_confusion_counts(pairs: list[Pair]) -> None:
    test = [pair for pair in pairs if pair.split == "test"]
    for result in run_baselines(pairs):
        cases = error_cases(test, SCORERS[result.matcher], result.threshold)
        assert len(cases) == result.test.fp + result.test.fn
