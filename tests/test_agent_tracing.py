"""The agent graph records one span per step, and never records what the user typed."""

from datetime import date

import pytest

from agent_fakes import fake_adapter, listing
from bestcart.agent.checkpoint import memory_checkpointer
from bestcart.agent.graph import build_graph, resume_agent, run_agent
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder
from bestcart.tracing import FileTracer, read_trace
from mcp_helpers import make_service

ICE = "Amul Vanilla Ice Cream"
TODAY = date(2026, 12, 9)


def two_platforms() -> dict:
    return {
        "A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)]),
    }


def ice_parser(text: str) -> ParsedRequest:
    return ParsedRequest(lines=(BasketLine(name=ICE),))


def milk_parser(text: str) -> ParsedRequest:
    return ParsedRequest(lines=(BasketLine(name="Amul Milk"),))


def test_a_run_records_each_step_in_order(tmp_path) -> None:
    path = tmp_path / "t.jsonl"
    graph = build_graph(ice_parser, two_platforms(), HashingEmbedder(), tracer=FileTracer(path))
    run_agent(graph, "my secret ice cream order", TODAY)
    records = read_trace(path)
    steps = ["parse", "search", "match", "price", "rank", "explain"]
    assert [r["step"] for r in records] == steps
    assert {r["status"] for r in records} == {"ok"}
    assert len({r["trace_id"] for r in records}) == 1
    assert len(records[0]["trace_id"]) == 32
    by_step = {r["step"]: r for r in records}
    assert by_step["parse"]["lines"] == 1
    assert by_step["rank"]["ranking_count"] == 2
    assert by_step["explain"]["explanation_source"] == "template"
    assert "secret" not in path.read_text(encoding="utf-8")


def test_a_failed_step_is_marked_failed(tmp_path) -> None:
    path = tmp_path / "t.jsonl"
    graph = build_graph(
        ice_parser, two_platforms(), HashingEmbedder(), max_lookups=1, tracer=FileTracer(path)
    )
    result = run_agent(graph, "ice cream", TODAY)
    assert "error" in result
    by_step = {r["step"]: r for r in read_trace(path)}
    assert by_step["search"]["failed"] is True


def test_a_crashing_node_is_recorded_and_still_raised(tmp_path) -> None:
    def broken(text: str) -> ParsedRequest:
        raise RuntimeError("parser crashed")

    path = tmp_path / "t.jsonl"
    graph = build_graph(broken, two_platforms(), HashingEmbedder(), tracer=FileTracer(path))
    with pytest.raises(RuntimeError):
        run_agent(graph, "ice cream", TODAY)
    record = read_trace(path)[0]
    assert (record["step"], record["status"], record["error_type"]) == (
        "parse",
        "error",
        "RuntimeError",
    )


def test_a_paused_run_and_its_resume_share_one_trace(tmp_path) -> None:
    path = tmp_path / "t.jsonl"
    only_a = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    graph = build_graph(
        milk_parser,
        only_a,
        HashingEmbedder(),
        max_clarifications=1,
        checkpointer=memory_checkpointer(),
        tracer=FileTracer(path),
    )
    first = run_agent(graph, "milk", TODAY, thread_id="t1")
    assert "question" in first
    resume_agent(graph, "t1", ICE)
    records = read_trace(path)
    assert {r["trace_id"] for r in records} == {"t1"}
    assert [r["status"] for r in records if r["step"] == "clarify"] == ["paused", "ok"]


def test_the_api_service_hands_its_tracer_to_the_graph(tmp_path) -> None:
    path = tmp_path / "api.jsonl"
    service = make_service(tmp_path)
    service.deps.tracer = FileTracer(path)
    service.compare("ice cream", None)
    assert read_trace(path)[0]["step"] == "parse"
