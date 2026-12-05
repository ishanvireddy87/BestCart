"""A Chroma vector index of listings (in memory)."""

import uuid
from collections.abc import Sequence

import chromadb
from chromadb.config import Settings

from bestcart.matching.embed import Embedder, listing_text
from bestcart.models import Listing


class ListingIndex:
    """Listing vectors in a Chroma collection using cosine distance."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        client = chromadb.EphemeralClient(Settings(anonymized_telemetry=False))
        self._collection = client.create_collection(
            name=f"listings-{uuid.uuid4().hex}",
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def __len__(self) -> int:
        return self._collection.count()

    def add(self, listings: Sequence[Listing]) -> None:
        texts = [listing_text(item.name, item.size_label) for item in listings]
        self._collection.add(
            ids=[item.listing_id for item in listings],
            embeddings=self._embedder.embed(texts),
            documents=texts,
            metadatas=[{"platform": item.platform} for item in listings],
        )

    def search(self, listing: Listing, k: int) -> list[tuple[str, float]]:
        """The k most similar listings on OTHER platforms, as (listing_id, cosine similarity)."""
        vector = self._embedder.embed([listing_text(listing.name, listing.size_label)])[0]
        result = self._collection.query(
            query_embeddings=[vector],
            n_results=k,
            where={"platform": {"$ne": listing.platform}},
        )
        pairs = zip(result["ids"][0], result["distances"][0], strict=True)
        return [(listing_id, 1.0 - distance) for listing_id, distance in pairs]
