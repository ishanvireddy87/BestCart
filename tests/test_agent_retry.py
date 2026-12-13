"""Parse retries: capped, fed the rejection reason, and never used for a failed model call."""

from datetime import date

import pytest

from bestcart.agent.graph import ParserUnavailable, build_graph
from bestcart.agent.llm import LlmParse, claude_parser
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder

AS_OF = date(2026, 12, 9)
REQUEST = ParsedRequest(lines=(BasketLine(name="Milk"),))
TEXT = "some milk please"


def run(parser, **options):
    graph = build_graph(parser, {}, HashingEmbedder(), **options)
    return graph.invoke({"request_text": TEXT, "as_of": AS_OF})


def test_a_rejected_parse_is_retried_with_the_reason_fed_back() -> None:
    seen: list[str] = []

    def parser(text: str) -> ParsedRequest:
        seen.append(text)
        if len(seen) == 1:
            raise ValueError("no items found")
        return REQUEST

    result = run(parser)
    assert result["parsed"] == REQUEST and "error" not in result
    assert seen[0] == TEXT
    assert seen[1].startswith(TEXT)
    assert "Your previous answer was rejected: no items found" in seen[1]
    assert any("parse attempt 1 rejected (no items found)" in w for w in result["warnings"])


def test_the_retries_stop_at_the_cap_with_a_clear_error() -> None:
    calls: list[str] = []

    def parser(text: str) -> ParsedRequest:
        calls.append(text)
        raise ValueError("no items found")

    result = run(parser)
    assert len(calls) == 3
    assert "after 3 attempts" in result["error"] and "no items found" in result["error"]
    assert "parsed" not in result
    assert len(result["warnings"]) == 2


def test_the_cap_is_configurable_and_must_be_positive() -> None:
    calls: list[str] = []

    def parser(text: str) -> ParsedRequest:
        calls.append(text)
        raise ValueError("bad")

    assert "after 1 attempts" in run(parser, max_parse_attempts=1)["error"]
    assert len(calls) == 1
    with pytest.raises(ValueError, match="at least 1"):
        build_graph(parser, {}, HashingEmbedder(), max_parse_attempts=0)


def test_an_unreachable_parser_is_not_retried() -> None:
    calls: list[str] = []

    def parser(text: str) -> ParsedRequest:
        calls.append(text)
        raise ParserUnavailable("model call failed: 429 quota")

    result = run(parser)
    assert len(calls) == 1
    assert "model call failed: 429 quota" in result["error"]
    assert "after" not in result["error"]


class BrokenModel:
    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        raise RuntimeError("boom")


class EmptyModel:
    def with_structured_output(self, schema):
        return self

    def invoke(self, messages):
        return LlmParse(lines=[])


def test_the_claude_parser_separates_call_failures_from_unusable_answers() -> None:
    with pytest.raises(ParserUnavailable, match="model call failed: boom"):
        claude_parser(BrokenModel(), ("swiggy",))("two lays")
    with pytest.raises(ValueError, match="no items") as info:
        claude_parser(EmptyModel(), ("swiggy",))("hello")
    assert not isinstance(info.value, ParserUnavailable)
