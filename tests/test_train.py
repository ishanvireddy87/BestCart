"""Tests for the PyTorch encoder, the two losses and the training loop."""

import random
from collections import Counter

import pytest

torch = pytest.importorskip("torch")

from pydantic import ValidationError  # noqa: E402

from bestcart.matching.embed import (  # noqa: E402
    EmbeddingScorer,
    SentenceTransformerEmbedder,
    cosine,
    listing_text,
)
from bestcart.matching.folds import build_folds, load_folds  # noqa: E402
from bestcart.matching.pairs import Pair, load_catalog, load_products  # noqa: E402
from bestcart.matching.train import (  # noqa: E402
    MiniLMEncoder,
    TinyEncoder,
    TorchEmbedder,
    TrainConfig,
    balanced_pairs,
    contrastive_loss,
    make_triplets,
    train,
    triplet_loss,
)


@pytest.fixture(scope="module")
def train_pairs() -> list[Pair]:
    folds = build_folds(load_folds(), load_products(), load_catalog())
    return list(folds[0].train)


def seeded_tiny() -> TinyEncoder:
    torch.manual_seed(0)
    return TinyEncoder()


def mean_positive_cosine(encoder: TinyEncoder, pairs: list[Pair]) -> float:
    scorer = EmbeddingScorer(TorchEmbedder(encoder))
    positives = [pair for pair in pairs if pair.kind == "positive"]
    return sum(scorer(pair) for pair in positives) / len(positives)


def test_contrastive_loss_by_hand() -> None:
    left = torch.tensor([[1.0, 0.0]] * 4)
    right = torch.tensor([[1.0, 0.0], [0.0, 1.0], [0.0, 1.0], [1.0, 0.0]])
    labels = torch.tensor([1.0, 1.0, 0.0, 0.0])
    # match+identical 0, match+orthogonal 1, non-match+orthogonal 0, non-match+identical 0.25
    assert contrastive_loss(left, right, labels, margin=0.5).item() == pytest.approx(0.3125)


def test_triplet_loss_by_hand() -> None:
    anchor = torch.tensor([[1.0, 0.0]])
    near = torch.tensor([[1.0, 0.0]])
    far = torch.tensor([[0.0, 1.0]])
    assert triplet_loss(anchor, near, far, margin=0.5).item() == pytest.approx(0.0)
    assert triplet_loss(anchor, far, near, margin=0.5).item() == pytest.approx(1.5)


def test_tiny_encoder_gives_unit_vectors_and_handles_empty_text() -> None:
    vectors = seeded_tiny()(["Wonka Nerds Gelato 100ml", "", "Maggi Noodles"])
    assert vectors.shape == (3, 16)
    assert torch.allclose(vectors.norm(dim=-1), torch.ones(3), atol=1e-5)


def test_gradients_reach_the_encoder() -> None:
    encoder = seeded_tiny()
    vectors = encoder(["a b", "a c"])
    contrastive_loss(vectors[:1], vectors[1:], torch.tensor([1.0])).backward()
    assert encoder.bag.weight.grad is not None
    assert encoder.bag.weight.grad.abs().sum() > 0


def test_balanced_pairs_keep_every_positive_and_hard_negative(train_pairs: list[Pair]) -> None:
    chosen = balanced_pairs(train_pairs, 1, random.Random(0))
    kinds = Counter(pair.kind for pair in chosen)
    available = Counter(pair.kind for pair in train_pairs)
    assert kinds["positive"] == available["positive"]
    assert kinds["hard_negative"] == available["hard_negative"]
    assert kinds["easy_negative"] == available["positive"]
    assert chosen == balanced_pairs(train_pairs, 1, random.Random(0))
    assert chosen != balanced_pairs(train_pairs, 1, random.Random(1))


def test_triplets_pair_each_anchor_with_its_match_and_a_non_match(train_pairs: list[Pair]) -> None:
    def sides(pair: Pair) -> tuple[str, str]:
        return (
            listing_text(pair.left_name, pair.left_size),
            listing_text(pair.right_name, pair.right_size),
        )

    def both_ways(kind: str) -> set[tuple[str, str]]:
        found = {sides(pair) for pair in train_pairs if pair.kind == kind}
        return found | {(right, left) for left, right in found}

    matches = both_ways("positive")
    hard = both_ways("hard_negative")
    negatives = hard | both_ways("easy_negative")
    triplets = make_triplets(train_pairs, 1, random.Random(0))
    assert any(t.hard for t in triplets)
    assert any(not t.hard for t in triplets)
    for triplet in triplets:
        assert (triplet.anchor, triplet.positive) in matches
        assert (triplet.anchor, triplet.negative) in negatives
        assert triplet.hard == ((triplet.anchor, triplet.negative) in hard)


@pytest.mark.parametrize("loss", ["contrastive", "triplet"])
def test_training_lowers_the_loss(train_pairs: list[Pair], loss: str) -> None:
    config = TrainConfig(loss=loss, epochs=6, batch_size=32, lr=0.05)
    losses = train(seeded_tiny(), train_pairs, config)
    assert len(losses) == 6
    assert losses[-1] < losses[0]


def test_training_pulls_matching_listings_together(train_pairs: list[Pair]) -> None:
    encoder = seeded_tiny()
    before = mean_positive_cosine(encoder, train_pairs)
    train(encoder, train_pairs, TrainConfig(epochs=6, batch_size=32, lr=0.05))
    assert mean_positive_cosine(encoder, train_pairs) > before


def test_training_is_reproducible_for_a_seed(train_pairs: list[Pair]) -> None:
    config = TrainConfig(epochs=2, batch_size=32, lr=0.05, seed=3)
    first = train(seeded_tiny(), train_pairs, config)
    second = train(seeded_tiny(), train_pairs, config)
    other = train(seeded_tiny(), train_pairs, config.model_copy(update={"seed": 4}))
    assert first == second
    assert first != other


@pytest.mark.parametrize("loss", ["contrastive", "triplet"])
def test_training_needs_examples(loss: str) -> None:
    with pytest.raises(ValueError, match="no training examples"):
        train(seeded_tiny(), [], TrainConfig(loss=loss))


@pytest.mark.parametrize(
    "bad", [{"epochs": 0}, {"lr": 0}, {"batch_size": 0}, {"margin": 0}, {"loss": "bogus"}]
)
def test_the_config_rejects_bad_values(bad: dict) -> None:
    with pytest.raises(ValidationError):
        TrainConfig(**bad)


def test_the_embedder_adapts_any_encoder_and_ignores_batch_size() -> None:
    encoder = seeded_tiny()
    texts = ["Wonka Nerds Gelato 100ml", "Maggi Noodles", "Lays Classic"]
    one_by_one = TorchEmbedder(encoder, batch_size=1).embed(texts)
    together = TorchEmbedder(encoder, batch_size=64).embed(texts)
    assert len(together) == 3
    assert len(together[0]) == 16
    for a, b in zip(one_by_one, together, strict=True):
        assert cosine(a, b) == pytest.approx(1.0, abs=1e-5)


def load_minilm() -> MiniLMEncoder:
    pytest.importorskip("transformers")
    try:
        return MiniLMEncoder()
    except Exception as error:
        pytest.skip(f"MiniLM model unavailable: {error}")


def test_the_pytorch_minilm_matches_the_library_embeddings() -> None:
    texts = ["Wonka Nerds Gelato 100ml", "Maggi Masala Noodles 70 g"]
    mine = TorchEmbedder(load_minilm()).embed(texts)
    theirs = SentenceTransformerEmbedder().embed(texts)
    assert len(mine[0]) == 384
    for a, b in zip(mine, theirs, strict=True):
        assert cosine(a, b) > 0.999


def test_a_training_step_changes_the_minilm_weights(train_pairs: list[Pair]) -> None:
    encoder = load_minilm()
    positives = [pair for pair in train_pairs if pair.kind == "positive"][:4]
    negatives = [pair for pair in train_pairs if pair.kind == "hard_negative"][:4]
    before = [p.detach().clone() for p in encoder.parameters()]
    config = TrainConfig(epochs=1, batch_size=4, lr=1e-4, easy_per_positive=0)
    (loss,) = train(encoder, positives + negatives, config)
    assert loss > 0
    assert any(
        not torch.equal(old, new) for old, new in zip(before, encoder.parameters(), strict=True)
    )
