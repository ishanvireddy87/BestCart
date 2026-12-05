"""Tests for embeddings, cosine similarity and the embedding pair scorer."""

import math
from collections.abc import Sequence

import pytest

from bestcart.matching.embed import (
    EmbeddingScorer,
    HashingEmbedder,
    SentenceTransformerEmbedder,
    cosine,
    listing_text,
)
from bestcart.matching.pairs import Pair, load_pairs


def pair_of(left: tuple[str, str | None], right: tuple[str, str | None]) -> Pair:
    return load_pairs()[0].model_copy(
        update={
            "left_name": left[0],
            "left_size": left[1],
            "right_name": right[0],
            "right_size": right[1],
        }
    )


def test_listing_text_joins_name_and_size() -> None:
    assert listing_text("Amul Vanilla", "1 L") == "Amul Vanilla 1 L"
    assert listing_text("Amul Vanilla", None) == "Amul Vanilla"


def test_cosine_by_hand() -> None:
    assert cosine([1, 0], [0, 1]) == 0.0
    assert cosine([1, 2], [2, 4]) == pytest.approx(1.0)
    assert cosine([1, 1], [1, 0]) == pytest.approx(1 / math.sqrt(2))
    assert cosine([0, 0], [1, 1]) == 0.0


def test_hashing_embedder_is_deterministic_and_unit_length() -> None:
    first = HashingEmbedder().embed(["Wonka Nerds Gelato 100ml"])[0]
    second = HashingEmbedder().embed(["Wonka Nerds Gelato 100ml"])[0]
    assert first == second
    assert len(first) == 256
    assert math.sqrt(sum(x * x for x in first)) == pytest.approx(1.0)


def test_hashing_embedder_puts_shared_words_close_together() -> None:
    wonka, same, other = HashingEmbedder().embed(
        ["Wonka Nerds Gelato 100ml", "Willy Wonka Nerds Ice Cream 100 ml", "Maggi Noodles 70 g"]
    )
    assert cosine(wonka, same) > cosine(wonka, other)


def test_hashing_embedder_gives_empty_text_a_zero_vector() -> None:
    assert HashingEmbedder(dim=8).embed([""]) == [[0.0] * 8]


def test_hashing_embedder_rejects_a_bad_dimension() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        HashingEmbedder(dim=0)


class Counting:
    def __init__(self) -> None:
        self.inner = HashingEmbedder()
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return self.inner.embed(texts)


def test_scorer_gives_identical_listings_a_perfect_score_and_is_symmetric() -> None:
    scorer = EmbeddingScorer(HashingEmbedder())
    assert scorer(pair_of(("Wonka Nerds", "100 ml"), ("Wonka Nerds", "100 ml"))) == pytest.approx(1)
    forward = scorer(pair_of(("Wonka Nerds", None), ("Maggi Noodles", None)))
    backward = scorer(pair_of(("Maggi Noodles", None), ("Wonka Nerds", None)))
    assert forward == pytest.approx(backward)


def test_scorer_embeds_each_distinct_text_once() -> None:
    embedder = Counting()
    scorer = EmbeddingScorer(embedder)
    scorer.warm(["a b", "c d", "a b"])
    assert embedder.calls == [["a b", "c d"]]
    scorer.warm(["a b"])
    scorer(pair_of(("a b", None), ("c d", None)))
    assert len(embedder.calls) == 1
    scorer(pair_of(("a b", None), ("e f", None)))
    assert embedder.calls[-1] == ["e f"]


@pytest.fixture(scope="module")
def minilm() -> SentenceTransformerEmbedder:
    pytest.importorskip("sentence_transformers")
    try:
        return SentenceTransformerEmbedder()
    except Exception as error:
        pytest.skip(f"MiniLM model unavailable: {error}")


def test_minilm_embeddings_are_unit_length_and_semantic(
    minilm: SentenceTransformerEmbedder,
) -> None:
    gelato, tub, noodles = minilm.embed(
        ["Wonka Nerds Gelato 100ml", "Willy Wonka Nerds Ice Cream Tub 100 ml", "Maggi Noodles"]
    )
    assert len(gelato) == 384
    assert math.sqrt(sum(x * x for x in gelato)) == pytest.approx(1.0, abs=1e-4)
    assert cosine(gelato, tub) > cosine(gelato, noodles)
