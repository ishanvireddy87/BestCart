"""Tests for the agent state models and the first graph node, using a stub parser."""

from datetime import date

import pytest
from pydantic import ValidationError

from bestcart.agent.graph import build_graph
from bestcart.agent.state import BasketLine, ParsedRequest

AS_OF = date(2026, 12, 8)
REQUEST = ParsedRequest(
    lines=(BasketLine(name="Lay's Classic", quantity=2), BasketLine(name="Amul Milk")),
    bank="hdfc",
    is_first_order=True,
    memberships=frozenset({"swiggy"}),
)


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

    graph = build_graph(parser)
    result = graph.invoke({"request_text": "two lays and milk", "as_of": AS_OF})
    assert seen == ["two lays and milk"]
    assert result["parsed"] == REQUEST
    assert result["as_of"] == AS_OF
    assert "error" not in result


def test_a_parser_failure_is_reported_in_the_state() -> None:
    def parser(text: str) -> ParsedRequest:
        raise ValueError("no items found")

    result = build_graph(parser).invoke({"request_text": "hello", "as_of": AS_OF})
    assert "no items found" in result["error"]
    assert "parsed" not in result
