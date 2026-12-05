"""Family-grouped cross-validation folds: every family is held out exactly once.

For fold k, the test pairs are those whose two listings are both in the held-out families.
The train pairs are those with neither listing in a held-out family. A pair that straddles
the boundary is dropped, so no held-out listing is ever seen in training.
"""

from collections.abc import Mapping
from itertools import combinations
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from bestcart.matching.pairs import MATCHING_DIR, Kind, Pair, ProductsFile, make_pair
from bestcart.models import DomainModel, Listing

FOLDS_FILE = MATCHING_DIR / "folds.json"


class FoldsFile(DomainModel):
    synthetic: Literal[True]
    note: str = Field(min_length=1)
    folds: tuple[tuple[str, ...], ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _check_families(self) -> "FoldsFile":
        seen: set[str] = set()
        for fold in self.folds:
            if not fold:
                raise ValueError("a fold has no families")
            for family in fold:
                if family in seen:
                    raise ValueError(f"family {family} is in two folds")
                seen.add(family)
        return self


class Fold(DomainModel):
    index: int
    families: tuple[str, ...]
    train: tuple[Pair, ...]
    test: tuple[Pair, ...]


def load_folds(path: Path = FOLDS_FILE) -> FoldsFile:
    return FoldsFile.model_validate_json(path.read_text(encoding="utf-8"))


def build_folds(
    folds_file: FoldsFile, products: ProductsFile, catalog: Mapping[str, Listing]
) -> list[Fold]:
    families = {label.family for label in products.products.values()}
    assigned = {family for fold in folds_file.folds for family in fold}
    if assigned != families:
        raise ValueError(f"folds and products disagree on families: {sorted(assigned ^ families)}")
    info = {
        listing_id: (name, label)
        for name, label in products.products.items()
        for listing_id in label.listings
    }
    if set(info) != set(catalog):
        raise ValueError("products and the catalog disagree on listings")
    fold_of = {family: index for index, fold in enumerate(folds_file.folds) for family in fold}

    universe: list[tuple[str, str, Kind, int, int]] = []
    for a, b in combinations(sorted(info), 2):
        if catalog[a].platform == catalog[b].platform:
            continue
        (name_a, label_a), (name_b, label_b) = info[a], info[b]
        kind: Kind
        if name_a == name_b:
            kind = "positive"
        elif label_a.family == label_b.family:
            kind = "hard_negative"
        else:
            kind = "easy_negative"
        universe.append((a, b, kind, fold_of[label_a.family], fold_of[label_b.family]))

    folds = []
    for index, held_out in enumerate(folds_file.folds):
        train: list[Pair] = []
        test: list[Pair] = []
        for a, b, kind, fold_a, fold_b in universe:
            if fold_a == fold_b == index:
                test.append(make_pair(kind, "test", catalog[a], catalog[b]))
            elif index not in (fold_a, fold_b):
                train.append(make_pair(kind, "train", catalog[a], catalog[b]))
        folds.append(Fold(index=index, families=held_out, train=tuple(train), test=tuple(test)))
    return folds
