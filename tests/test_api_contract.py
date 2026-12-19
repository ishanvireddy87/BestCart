"""The web client's API contract: committed schema in step with the app, and money as integers."""

import json
from pathlib import Path

from bestcart.api.contract import build_openapi, write_openapi

ROOT = Path(__file__).resolve().parents[1]


def test_the_committed_schema_matches_the_app() -> None:
    committed = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))
    hint = "regenerate with write_openapi() from bestcart.api.contract, then npm run types"
    assert committed == build_openapi(), hint


def test_write_openapi_writes_the_same_schema(tmp_path) -> None:
    target = tmp_path / "openapi.json"
    write_openapi(target)
    text = target.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert json.loads(text) == build_openapi()


def test_no_money_field_is_a_float_in_the_schema() -> None:
    checked = 0
    for schema in build_openapi()["components"]["schemas"].values():
        for field, prop in schema.get("properties", {}).items():
            if field.endswith("_paise"):
                options = prop.get("anyOf", [])
                kinds = {prop.get("type")} | {option.get("type") for option in options}
                assert "number" not in kinds, field
                checked += 1
    assert checked > 0
