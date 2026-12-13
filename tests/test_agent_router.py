"""The state-driven router, the step limit and the lookup budget."""

from datetime import date
from types import SimpleNamespace

import pytest

from bestcart.agent.graph import STEPS, build_graph, next_step, run_agent
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder

AS_OF = date(2026, 12, 9)
REQUEST = ParsedRequest(lines=(BasketLine(name="Milk"),))
TEXT = "some milk please"


def parser(text: str) -> ParsedRequest:
    return REQUEST


def test_the_router_picks_the_first_unfinished_step() -> None:
    state: dict = {}
    seen = [next_step(state)]
    for key, _ in STEPS:
        state[key] = object()
        seen.append(next_step(state))
    assert seen == ["parse", "search", "match", "price", "rank", "explain", "end"]


def test_an_error_ends_the_run_whatever_else_is_missing() -> None:
    assert next_step({"error": "boom"}) == "end"
    assert next_step({"parsed": object(), "error": "boom"}) == "end"


def test_a_normal_run_visits_every_step() -> None:
    graph = build_graph(parser, {}, HashingEmbedder())
    result = run_agent(graph, TEXT, AS_OF)
    assert "error" not in result
    assert {"parsed", "candidates", "matches", "results", "ranking", "explanation"} <= set(result)


def test_exceeding_the_step_limit_gives_a_clear_message() -> None:
    graph = build_graph(parser, {}, HashingEmbedder())
    result = run_agent(graph, TEXT, AS_OF, max_steps=2)
    assert result["error"] == "stopped after 2 steps without finishing"
    assert "explanation" not in result


def test_too_many_lookups_stops_before_any_platform_is_called() -> None:
    adapters = {"Alpha": SimpleNamespace(), "Beta": SimpleNamespace()}
    graph = build_graph(parser, adapters, HashingEmbedder(), max_lookups=1)
    result = run_agent(graph, TEXT, AS_OF)
    assert result["error"] == "too many lookups: 2 (limit 1)"
    assert "candidates" not in result
    with pytest.raises(AttributeError):
        adapters["Alpha"].search("milk")
