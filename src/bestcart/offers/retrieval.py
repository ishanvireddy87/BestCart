"""Retrievers over the offer corpus: random, BM25 (own implementation) and dense vectors.

A retriever is a function from query text to every document id, best first.
"""

import math
import random
import re
from collections import Counter
from collections.abc import Callable, Sequence

import numpy as np

from bestcart.offers.corpus import OfferDoc

Ranker = Callable[[str], list[str]]
Encoder = Callable[[list[str]], np.ndarray]
PlatformRanker = Callable[[str, str], list[str]]  # (query text, platform) -> ids
PairScorer = Callable[[str, list[str]], Sequence[float]]  # (query, texts) -> scores

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def order_by_score(ids: Sequence[str], scores: Sequence[float]) -> list[str]:
    """Ids from highest to lowest score; ties keep corpus order, so rankings are stable."""
    ranked = sorted(range(len(ids)), key=lambda i: (-scores[i], i))
    return [ids[i] for i in ranked]


class Bm25Index:
    """Okapi BM25 with the usual k1 and b, over lowercase alphanumeric tokens."""

    def __init__(self, docs: Sequence[OfferDoc], k1: float = 1.5, b: float = 0.75) -> None:
        self.ids = [doc.doc_id for doc in docs]
        self.k1 = k1
        self.b = b
        self.term_freqs = [Counter(tokenize(doc.text)) for doc in docs]
        self.lengths = [sum(freqs.values()) for freqs in self.term_freqs]
        self.avg_length = sum(self.lengths) / len(self.lengths)
        doc_freq: Counter[str] = Counter()
        for freqs in self.term_freqs:
            doc_freq.update(freqs.keys())
        n = len(docs)
        self.idf = {
            term: math.log(1 + (n - count + 0.5) / (count + 0.5))
            for term, count in doc_freq.items()
        }

    def scores(self, query: str) -> list[float]:
        terms = set(tokenize(query)) & self.idf.keys()
        out = []
        for freqs, length in zip(self.term_freqs, self.lengths, strict=True):
            norm = self.k1 * (1 - self.b + self.b * length / self.avg_length)
            out.append(
                float(
                    sum(self.idf[t] * freqs[t] * (self.k1 + 1) / (freqs[t] + norm) for t in terms)
                )
            )
        return out

    def rank(self, query: str) -> list[str]:
        return order_by_score(self.ids, self.scores(query))


def _unit_rows(matrix: np.ndarray) -> np.ndarray:
    array = np.asarray(matrix, dtype=float)
    norms = np.linalg.norm(array, axis=1, keepdims=True)
    return array / np.maximum(norms, 1e-12)


class DenseIndex:
    """Cosine similarity between a query vector and every document vector."""

    def __init__(self, docs: Sequence[OfferDoc], encode: Encoder) -> None:
        self.ids = [doc.doc_id for doc in docs]
        self.encode = encode
        self.matrix = _unit_rows(encode([doc.text for doc in docs]))

    def scores(self, query: str) -> list[float]:
        vector = _unit_rows(self.encode([query]))[0]
        return (self.matrix @ vector).tolist()

    def rank(self, query: str) -> list[str]:
        return order_by_score(self.ids, self.scores(query))


def random_ranker(docs: Sequence[OfferDoc], seed: int = 0) -> Ranker:
    """A seeded random order per query: the floor any real retriever must beat."""
    ids = [doc.doc_id for doc in docs]
    rng = random.Random(seed)

    def rank(query: str) -> list[str]:
        shuffled = list(ids)
        rng.shuffle(shuffled)
        return shuffled

    return rank


def with_platform_filter(ranker: Ranker, docs: Sequence[OfferDoc]) -> PlatformRanker:
    """Keep only the requested platform's documents, in the base ranker's order."""
    platform_of = {doc.doc_id: doc.platform for doc in docs}

    def rank(text: str, platform: str) -> list[str]:
        return [doc_id for doc_id in ranker(text) if platform_of[doc_id] == platform]

    return rank


def ignore_platform(ranker: Ranker) -> PlatformRanker:
    """Adapt a text-only ranker to the platform-aware signature (no filtering)."""
    return lambda text, platform: ranker(text)
