"""Build the labeled product-pair dataset from the synthetic catalogs.

Ground truth is hand-written in data/matching/products.json. Pairs are generated
deterministically: positives, hard negatives (same family, different product) and a
seeded sample of easy negatives. The split is by family, so no product family appears
on both sides and there is no leakage.

Run: python -m bestcart.matching.pairs
"""

import random
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from bestcart.adapters import load_adapters
from bestcart.models import DomainModel, Listing

MATCHING_DIR = Path(__file__).resolve().parents[3] / "data" / "matching"
PRODUCTS_FILE = MATCHING_DIR / "products.json"
PAIRS_FILE = MATCHING_DIR / "pairs.jsonl"
SEED = 20261205
EASY_PER_SPLIT = {"train": 70, "test": 40}

Kind = Literal["positive", "hard_negative", "easy_negative"]
Split = Literal["train", "test"]


class ProductLabel(DomainModel):
    family: str
    split: Split
    listings: tuple[str, ...] = Field(min_length=1)


class ProductsFile(DomainModel):
    """The hand-written ground truth."""

    synthetic: Literal[True]
    note: str = Field(min_length=1)
    products: dict[str, ProductLabel]

    @model_validator(mode="after")
    def _check_consistency(self) -> "ProductsFile":
        seen: set[str] = set()
        for label in self.products.values():
            for listing_id in label.listings:
                if listing_id in seen:
                    raise ValueError(f"listing {listing_id} appears in two products")
                seen.add(listing_id)
        splits: dict[str, str] = {}
        for label in self.products.values():
            if splits.setdefault(label.family, label.split) != label.split:
                raise ValueError(f"family {label.family} spans both splits")
        return self


class Pair(DomainModel):
    """One labeled pair of listings from two different platforms."""

    pair_id: str
    synthetic: Literal[True] = True
    label: Literal[0, 1]
    kind: Kind
    split: Split
    left_id: str
    left_platform: str
    left_name: str
    left_size: str | None = None
    right_id: str
    right_platform: str
    right_name: str
    right_size: str | None = None


def load_products(path: Path = PRODUCTS_FILE) -> ProductsFile:
    return ProductsFile.model_validate_json(path.read_text(encoding="utf-8"))


def load_catalog() -> dict[str, Listing]:
    return {
        listing.listing_id: listing
        for adapter in load_adapters().values()
        for listing in adapter.search("", limit=10_000)
    }


def make_pair(kind: Kind, split: Split, left: Listing, right: Listing) -> Pair:
    return Pair(
        pair_id=f"{left.listing_id}__{right.listing_id}",
        label=int(kind == "positive"),
        kind=kind,
        split=split,
        left_id=left.listing_id,
        left_platform=left.platform,
        left_name=left.name,
        left_size=left.size_label,
        right_id=right.listing_id,
        right_platform=right.platform,
        right_name=right.name,
        right_size=right.size_label,
    )


def build_pairs(products: ProductsFile, catalog: dict[str, Listing]) -> list[Pair]:
    """Generate every positive and hard negative, plus a seeded sample of easy negatives."""
    info = {
        listing_id: (name, label)
        for name, label in products.products.items()
        for listing_id in label.listings
    }
    if missing := set(catalog) - set(info):
        raise ValueError(f"listings not covered by products.json: {sorted(missing)}")
    if unknown := set(info) - set(catalog):
        raise ValueError(f"products.json names unknown listings: {sorted(unknown)}")

    pairs: list[Pair] = []
    easy_pool: dict[str, list[tuple[str, str]]] = {"train": [], "test": []}
    for a, b in combinations(sorted(info), 2):
        if catalog[a].platform == catalog[b].platform:
            continue
        (name_a, label_a), (name_b, label_b) = info[a], info[b]
        if label_a.split != label_b.split:
            continue
        kind: Kind
        if name_a == name_b:
            kind = "positive"
        elif label_a.family == label_b.family:
            kind = "hard_negative"
        else:
            easy_pool[label_a.split].append((a, b))
            continue
        pairs.append(make_pair(kind, label_a.split, catalog[a], catalog[b]))

    rng = random.Random(SEED)
    for split, count in EASY_PER_SPLIT.items():
        for a, b in rng.sample(easy_pool[split], count):
            pairs.append(make_pair("easy_negative", info[a][1].split, catalog[a], catalog[b]))

    pairs.sort(key=lambda pair: (pair.split, pair.kind, pair.pair_id))
    return pairs


def summarize(pairs: list[Pair]) -> dict[str, int]:
    counts = Counter(f"{pair.split}/{pair.kind}" for pair in pairs)
    return {**dict(sorted(counts.items())), "total": len(pairs)}


def write_pairs(path: Path = PAIRS_FILE) -> dict[str, int]:
    pairs = build_pairs(load_products(), load_catalog())
    text = "\n".join(pair.model_dump_json() for pair in pairs) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return summarize(pairs)


def load_pairs(path: Path = PAIRS_FILE) -> list[Pair]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Pair.model_validate_json(line) for line in lines]


def main(path: Path = PAIRS_FILE) -> dict[str, int]:
    counts = write_pairs(path)
    for key, value in counts.items():
        print(f"{key}: {value}")
    return counts


if __name__ == "__main__":  # pragma: no cover
    main()
