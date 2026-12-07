"""PyTorch fine-tuning of the listing encoder with contrastive and triplet losses.

Both losses work on cosine distance (1 - cosine similarity) between unit-length embeddings.
The training loop is plain PyTorch: AdamW, backward, step.
"""

import hashlib
import random
from collections import defaultdict
from collections.abc import Sequence
from typing import Literal, TypeVar

import torch
import torch.nn.functional as F
from pydantic import Field
from torch import Tensor, nn

from bestcart.matching.baseline import tokens
from bestcart.matching.embed import MODEL_NAME, listing_text
from bestcart.matching.pairs import Pair
from bestcart.models import DomainModel

T = TypeVar("T")


class TrainConfig(DomainModel):
    """Training settings. Fixed in advance, never tuned on a test fold."""

    loss: Literal["contrastive", "triplet"] = "contrastive"
    epochs: int = Field(default=3, ge=1)
    batch_size: int = Field(default=16, ge=1)
    lr: float = Field(default=2e-5, gt=0)
    margin: float = Field(default=0.5, gt=0)
    easy_per_positive: int = Field(default=1, ge=0)
    seed: int = 0


class Triplet(DomainModel):
    anchor: str
    positive: str
    negative: str
    hard: bool


# --- encoders -------------------------------------------------------------------------


class MiniLMEncoder(nn.Module):
    """MiniLM-L6 with mean pooling and L2 normalisation: the same model as 3.4, trainable."""

    def __init__(self, model_name: str = MODEL_NAME) -> None:
        super().__init__()
        from transformers import AutoModel, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModel.from_pretrained(model_name)

    def forward(self, texts: Sequence[str]) -> Tensor:
        batch = self.tokenizer(
            list(texts), padding=True, truncation=True, max_length=64, return_tensors="pt"
        )
        hidden = self.model(**batch).last_hidden_state
        mask = batch["attention_mask"].unsqueeze(-1).to(hidden.dtype)
        pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
        return F.normalize(pooled, dim=-1)


class TinyEncoder(nn.Module):
    """A small bag-of-words encoder. A TEST DOUBLE that trains in milliseconds."""

    def __init__(self, dim: int = 16, buckets: int = 512) -> None:
        super().__init__()
        self.buckets = buckets
        self.bag = nn.EmbeddingBag(buckets, dim, mode="mean")

    def _ids(self, text: str) -> list[int]:
        words = sorted(tokens(text))
        digests = (hashlib.md5(w.encode(), usedforsecurity=False).digest() for w in words)
        return [int.from_bytes(d[:4], "big") % self.buckets for d in digests] or [0]

    def forward(self, texts: Sequence[str]) -> Tensor:
        rows = [self._ids(text) for text in texts]
        starts = [0]
        for row in rows[:-1]:
            starts.append(starts[-1] + len(row))
        flat = torch.tensor([i for row in rows for i in row], dtype=torch.long)
        return F.normalize(self.bag(flat, torch.tensor(starts)), dim=-1)


class TorchEmbedder:
    """Wraps any encoder as an Embedder, so it plugs into the scorer and the Chroma index."""

    def __init__(self, encoder: nn.Module, batch_size: int = 64) -> None:
        self._encoder = encoder
        self._batch_size = batch_size

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self._encoder.eval()
        vectors: list[list[float]] = []
        with torch.no_grad():
            for start in range(0, len(texts), self._batch_size):
                chunk = list(texts[start : start + self._batch_size])
                vectors.extend(self._encoder(chunk).tolist())
        return vectors


# --- losses ---------------------------------------------------------------------------


def contrastive_loss(left: Tensor, right: Tensor, labels: Tensor, margin: float = 0.5) -> Tensor:
    """Matches (label 1) are pulled together; non-matches (label 0) are pushed to `margin`."""
    distance = 1.0 - F.cosine_similarity(left, right, dim=-1)
    pull = labels * distance.pow(2)
    push = (1.0 - labels) * F.relu(margin - distance).pow(2)
    return (pull + push).mean()


def triplet_loss(anchor: Tensor, positive: Tensor, negative: Tensor, margin: float = 0.5) -> Tensor:
    """The match must be closer to the anchor than the non-match, by at least `margin`."""
    to_positive = 1.0 - F.cosine_similarity(anchor, positive, dim=-1)
    to_negative = 1.0 - F.cosine_similarity(anchor, negative, dim=-1)
    return F.relu(to_positive - to_negative + margin).mean()


# --- training data --------------------------------------------------------------------


def balanced_pairs(pairs: Sequence[Pair], easy_per_positive: int, rng: random.Random) -> list[Pair]:
    """All positives, all hard negatives, and a fresh sample of easy negatives."""
    positives = [pair for pair in pairs if pair.kind == "positive"]
    hard = [pair for pair in pairs if pair.kind == "hard_negative"]
    easy = [pair for pair in pairs if pair.kind == "easy_negative"]
    sampled = rng.sample(easy, min(len(easy), easy_per_positive * len(positives)))
    chosen = [*positives, *hard, *sampled]
    rng.shuffle(chosen)
    return chosen


def make_triplets(
    pairs: Sequence[Pair], easy_per_positive: int, rng: random.Random
) -> list[Triplet]:
    """For each matching pair, in both directions: one hard negative (if the anchor has one)
    plus up to `easy_per_positive` easy negatives."""
    hard: dict[str, list[str]] = defaultdict(list)
    easy: dict[str, list[str]] = defaultdict(list)
    matches: list[tuple[tuple[str, str], tuple[str, str]]] = []
    for pair in pairs:
        left = (pair.left_id, listing_text(pair.left_name, pair.left_size))
        right = (pair.right_id, listing_text(pair.right_name, pair.right_size))
        if pair.kind == "positive":
            matches += [(left, right), (right, left)]
        else:
            bucket = hard if pair.kind == "hard_negative" else easy
            bucket[left[0]].append(right[1])
            bucket[right[0]].append(left[1])

    triplets = []
    for (anchor_id, anchor), (_, positive) in matches:
        if hard[anchor_id]:
            negative = rng.choice(hard[anchor_id])
            triplets.append(Triplet(anchor=anchor, positive=positive, negative=negative, hard=True))
        for negative in rng.sample(easy[anchor_id], min(easy_per_positive, len(easy[anchor_id]))):
            triplets.append(
                Triplet(anchor=anchor, positive=positive, negative=negative, hard=False)
            )
    rng.shuffle(triplets)
    return triplets


def _batches(items: Sequence[T], size: int) -> list[Sequence[T]]:
    return [items[start : start + size] for start in range(0, len(items), size)]


# --- training loop --------------------------------------------------------------------


def _pair_loss(encoder: nn.Module, batch: Sequence[Pair], margin: float) -> Tensor:
    lefts = [listing_text(pair.left_name, pair.left_size) for pair in batch]
    rights = [listing_text(pair.right_name, pair.right_size) for pair in batch]
    vectors = encoder([*lefts, *rights])
    labels = torch.tensor([float(pair.label) for pair in batch])
    return contrastive_loss(vectors[: len(batch)], vectors[len(batch) :], labels, margin)


def _triplet_loss(encoder: nn.Module, batch: Sequence[Triplet], margin: float) -> Tensor:
    size = len(batch)
    texts = [t.anchor for t in batch] + [t.positive for t in batch] + [t.negative for t in batch]
    vectors = encoder(texts)
    return triplet_loss(vectors[:size], vectors[size : 2 * size], vectors[2 * size :], margin)


def _step(optimizer: torch.optim.Optimizer, loss: Tensor) -> float:
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    return loss.item()


def _epoch(
    encoder: nn.Module,
    optimizer: torch.optim.Optimizer,
    pairs: Sequence[Pair],
    config: TrainConfig,
    rng: random.Random,
) -> float:
    total = 0.0
    if config.loss == "contrastive":
        pair_examples = balanced_pairs(pairs, config.easy_per_positive, rng)
        for pair_batch in _batches(pair_examples, config.batch_size):
            loss = _pair_loss(encoder, pair_batch, config.margin)
            total += _step(optimizer, loss) * len(pair_batch)
        count = len(pair_examples)
    else:
        triplets = make_triplets(pairs, config.easy_per_positive, rng)
        for triplet_batch in _batches(triplets, config.batch_size):
            loss = _triplet_loss(encoder, triplet_batch, config.margin)
            total += _step(optimizer, loss) * len(triplet_batch)
        count = len(triplets)
    if count == 0:
        raise ValueError("no training examples")
    return total / count


def train(encoder: nn.Module, pairs: Sequence[Pair], config: TrainConfig) -> list[float]:
    """Fine-tune the encoder in place. Returns the mean training loss of each epoch."""
    torch.manual_seed(config.seed)
    rng = random.Random(config.seed)
    optimizer = torch.optim.AdamW(encoder.parameters(), lr=config.lr)
    encoder.train()
    losses = [_epoch(encoder, optimizer, pairs, config, rng) for _ in range(config.epochs)]
    encoder.eval()
    return losses
