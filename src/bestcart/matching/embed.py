"""Text embeddings for listings: a real model for evaluation and a hashing test double."""

import hashlib
import math
from collections.abc import Sequence
from typing import Protocol

from bestcart.matching.baseline import tokens
from bestcart.matching.pairs import Pair

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def listing_text(name: str, size_label: str | None) -> str:
    """The text that represents a listing: its name plus its size label, if any."""
    return f"{name} {size_label}" if size_label else name


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


class SentenceTransformerEmbedder:
    """MiniLM-class sentence embeddings on CPU. Needs the 'ml' extra and a first download."""

    def __init__(self, model_name: str = MODEL_NAME) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name, device="cpu")

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self._model.encode(
            list(texts), normalize_embeddings=True, show_progress_bar=False
        )
        return vectors.tolist()


class HashingEmbedder:
    """Deterministic bag-of-words hashing vectors. A TEST DOUBLE: no model, no download.

    Words that two texts share land in the same dimensions, so similar names are similar
    vectors. It has no notion of meaning, so it is not used for reported embedding metrics.
    """

    def __init__(self, dim: int = 256) -> None:
        if dim < 1:
            raise ValueError("dim must be at least 1")
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in tokens(text):
            digest = hashlib.md5(token.encode(), usedforsecurity=False).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        return [x / norm for x in vector] if norm else vector


class EmbeddingScorer:
    """Scores a pair by the cosine similarity of its two listings' embeddings."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self._cache: dict[str, list[float]] = {}

    def warm(self, texts: Sequence[str]) -> None:
        """Embed every not-yet-seen text in one batch."""
        missing = sorted(set(texts) - self._cache.keys())
        if missing:
            self._cache.update(zip(missing, self._embedder.embed(missing), strict=True))

    def __call__(self, pair: Pair) -> float:
        left = listing_text(pair.left_name, pair.left_size)
        right = listing_text(pair.right_name, pair.right_size)
        self.warm([left, right])
        return cosine(self._cache[left], self._cache[right])
