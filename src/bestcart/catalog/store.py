"""Reading the committed catalog file. Any problem is a CatalogError."""

import json
from pathlib import Path

from pydantic import ValidationError

from bestcart.catalog.models import Catalog

# src/bestcart/catalog/store.py -> repository root -> data/catalog
CATALOG_PATH = Path(__file__).resolve().parents[3] / "data" / "catalog" / "catalog.json"


class CatalogError(Exception):
    """The catalog file is missing, malformed or not labelled synthetic."""


def load_catalog(path: Path = CATALOG_PATH) -> Catalog:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CatalogError(f"cannot read catalog {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogError(f"{path} is not valid JSON: {exc}") from exc
    try:
        return Catalog.model_validate(raw)
    except ValidationError as exc:
        raise CatalogError(f"invalid catalog {path}: {exc}") from exc
