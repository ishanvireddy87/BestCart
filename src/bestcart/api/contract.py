"""The API's OpenAPI document, exported for the web client's generated types."""

import json
from pathlib import Path
from typing import Any

from bestcart.api.app import Deps, create_app
from bestcart.matching.embed import HashingEmbedder

DEFAULT_PATH = Path("web") / "openapi.json"


def build_openapi() -> dict[str, Any]:
    """The schema of a fixture app; no model or database is touched."""
    app = create_app(Deps(adapters={}, embedder=HashingEmbedder()))
    return json.loads(json.dumps(app.openapi()))


def write_openapi(path: Path = DEFAULT_PATH) -> None:
    path.write_text(json.dumps(build_openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
