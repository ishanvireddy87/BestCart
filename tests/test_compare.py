"""Tests for the shared scorer protocol and the rule layer."""

import pytest

from bestcart.matching.baseline import SCORERS, run_baselines
from bestcart.matching.compare import run_scorers, with_rules
from bestcart.matching.embed import EmbeddingScorer, HashingEmbedder
from bestcart.matching.pairs import Pair, load_pairs


@pytest.fixture(scope="module")
def pairs() -> list[Pair]:
    return load_pairs()


def constant(pair: Pair) -> float:
    return 0.9


def test_with_rules_zeroes_clear_disagreements_and_keeps_other_scores(pairs: list[Pair]) -> None:
    base = pairs[0]
    sizes = base.model_copy(
        update={
            "left_name": "Amul Vanilla Ice Cream",
            "left_size": "1 L",
            "right_name": "Amul Vanilla Ice Cream",
            "right_size": "500 ml",
        }
    )
    same = sizes.model_copy(update={"right_size": "1 L"})
    assert with_rules(constant)(sizes) == 0.0
    assert with_rules(constant)(same) == 0.9


def test_run_scorers_reproduces_run_baselines(pairs: list[Pair]) -> None:
    assert run_scorers(pairs, SCORERS) == run_baselines(pairs)


def test_run_scorers_accepts_an_embedding_scorer(pairs: list[Pair]) -> None:
    scorer = EmbeddingScorer(HashingEmbedder())
    (result,) = run_scorers(pairs, {"hashing": scorer})
    for metrics, split in ((result.train, "train"), (result.test, "test")):
        size = sum(pair.split == split for pair in pairs)
        assert metrics.tp + metrics.fp + metrics.fn + metrics.tn == size
