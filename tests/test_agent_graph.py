"""Tests for the agent state models and the parse -> search -> match graph (fake platforms)."""

from datetime import date

import pytest
from pydantic import ValidationError

from bestcart.adapters.base import AdapterError, PlatformAdapter
from bestcart.agent.graph import build_graph
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder
from bestcart.models import Listing

AS_OF = date(2026, 12, 8)
REQUEST = ParsedRequest(
    lines=(BasketLine(name="Lay's Classic", quantity=2), BasketLine(name="Amul Milk")),
    bank="hdfc",
    is_first_order=True,
    memberships=frozenset({"swiggy"}),
)
CHIPS = ParsedRequest(lines=(BasketLine(name="Lay's Classic Chips", size_label="52 g"),))


def listing(platform: str, listing_id: str, name: str, size: str) -> Listing:
    return Listing(
        platform=platform,
        listing_id=listing_id,
        name=name,
        size_label=size,
        unit_price_paise=5000,
        synthetic=True,
    )


def fake_adapter(platform: str, listings: list[Listing], *, fail: bool = False) -> PlatformAdapter:
    class Fake(PlatformAdapter):
        name = platform
        synthetic = True

        def search(self, query: str, limit: int = 10) -> list[Listing]:
            if fail:
                raise AdapterError("platform is down")
            return listings[:limit]

        def get_quote(self, lines):  # pragma: no cover - not used by these tests
            raise NotImplementedError

        def get_offers(self):  # pragma: no cover - not used by these tests
            raise NotImplementedError

    return Fake()


def two_platforms(**kwargs) -> dict[str, PlatformAdapter]:
    return {
        "Swiggy": fake_adapter(
            "Swiggy",
            [
                listing("Swiggy", "sw-1", "Lay's Classic Chips", "52 g"),
                listing("Swiggy", "sw-2", "Lay's Classic Chips", "100 g"),
            ],
        ),
        "Zepto": fake_adapter(
            "Zepto",
            [
                listing("Zepto", "zp-1", "Lays Classic Chips", "52 g"),
                listing("Zepto", "zp-2", "Lays Classic Chips", "100 g"),
            ],
            **kwargs,
        ),
    }


def test_a_parsed_request_needs_at_least_one_line_and_positive_quantities() -> None:
    with pytest.raises(ValidationError):
        ParsedRequest(lines=())
    with pytest.raises(ValidationError):
        BasketLine(name="Milk", quantity=0)
    with pytest.raises(ValidationError):
        BasketLine(name="")


def test_the_graph_parses_the_request_and_keeps_the_callers_date() -> None:
    seen: list[str] = []

    def parser(text: str) -> ParsedRequest:
        seen.append(text)
        return REQUEST

    graph = build_graph(parser, {}, HashingEmbedder())
    result = graph.invoke({"request_text": "two lays and milk", "as_of": AS_OF})
    assert seen == ["two lays and milk"]
    assert result["parsed"] == REQUEST
    assert result["as_of"] == AS_OF
    assert "error" not in result


def test_a_parser_failure_ends_the_run_before_any_search() -> None:
    def parser(text: str) -> ParsedRequest:
        raise ValueError("no items found")

    graph = build_graph(parser, two_platforms(), HashingEmbedder())
    result = graph.invoke({"request_text": "hello", "as_of": AS_OF})
    assert "no items found" in result["error"]
    assert "parsed" not in result
    assert "candidates" not in result
    assert "matches" not in result


def test_the_graph_fetches_candidates_and_matches_the_same_product() -> None:
    graph = build_graph(lambda text: CHIPS, two_platforms(), HashingEmbedder())
    result = graph.invoke({"request_text": "lays 52g", "as_of": AS_OF})
    assert set(result["candidates"][0]) == {"Swiggy", "Zepto"}
    match = result["matches"][0]
    assert match.anchor_platform == "Swiggy"
    assert match.listings["Swiggy"].listing_id == "sw-1"
    assert match.listings["Zepto"].listing_id == "zp-1"
    assert result["warnings"] == []


def test_a_platform_that_fails_becomes_a_warning_not_a_crash() -> None:
    graph = build_graph(lambda text: CHIPS, two_platforms(fail=True), HashingEmbedder())
    result = graph.invoke({"request_text": "lays 52g", "as_of": AS_OF})
    assert any("Zepto" in warning and "down" in warning for warning in result["warnings"])
    match = result["matches"][0]
    assert match.anchor_platform == "Swiggy"
    assert match.listings["Zepto"] is None


def test_the_per_platform_limit_is_passed_to_every_search() -> None:
    graph = build_graph(lambda text: CHIPS, two_platforms(), HashingEmbedder(), per_platform=1)
    result = graph.invoke({"request_text": "lays", "as_of": AS_OF})
    assert [len(found) for found in result["candidates"][0].values()] == [1, 1]
