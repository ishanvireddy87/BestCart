"""Clarification: an unmatched item pauses the run, asks, and resumes with the answer."""

from datetime import date

import pytest

from agent_fakes import fake_adapter, listing
from bestcart.agent.checkpoint import memory_checkpointer
from bestcart.agent.graph import (
    build_graph,
    merge_warnings,
    resume_agent,
    run_agent,
    suggestions,
)
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder

AS_OF = date(2026, 12, 9)
TEXT = "amul milk please"
ICE = "Amul Vanilla Ice Cream"


def adapters() -> dict:
    swiggy = [listing("Swiggy", "sw-1", ICE, "1 L", 20000)]
    zepto = [listing("Zepto", "zp-1", ICE, "1 L", 19500)]
    return {
        "Swiggy": fake_adapter("Swiggy", swiggy, fee_paise=3000),
        "Zepto": fake_adapter("Zepto", zepto, fee_paise=2000),
    }


def graph_for(*names: str, limit: int = 2, saver: bool = True):
    request = ParsedRequest(lines=tuple(BasketLine(name=name) for name in names))
    return build_graph(
        lambda text: request,
        adapters(),
        HashingEmbedder(),
        max_clarifications=limit,
        checkpointer=memory_checkpointer() if saver else None,
    )


def test_an_unmatched_item_pauses_the_run_with_a_question() -> None:
    graph = graph_for("Amul Milk")
    paused = run_agent(graph, TEXT, AS_OF, thread_id="t1")
    question = paused["question"]
    assert question["line"] == "Amul Milk"
    assert "Amul Milk" in question["question"] and question["skip"] == "skip"
    assert isinstance(question["options"], list)
    assert "explanation" not in paused and "error" not in paused


def test_answering_with_a_product_name_resumes_and_prices_it() -> None:
    graph = graph_for("Amul Milk")
    run_agent(graph, TEXT, AS_OF, thread_id="t2")
    done = resume_agent(graph, "t2", ICE)
    assert "question" not in done and "error" not in done
    assert done["parsed"].lines[0].name == ICE
    best = done["ranking"][0]
    assert (best.platform, best.total_paise) == ("Zepto", 21500)
    assert done["clarifications"] == 1


def test_skipping_drops_the_item_and_records_a_warning() -> None:
    graph = graph_for("Amul Milk", ICE)
    paused = run_agent(graph, TEXT, AS_OF, thread_id="t3")
    assert paused["question"]["line"] == "Amul Milk"
    done = resume_agent(graph, "t3", "skip")
    assert [line.name for line in done["parsed"].lines] == [ICE]
    assert 'skipped "Amul Milk" at your request' in done["warnings"]
    assert done["ranking"][0].total_paise == 21500


def test_skipping_the_only_item_ends_with_an_error() -> None:
    graph = graph_for("Amul Milk")
    run_agent(graph, TEXT, AS_OF, thread_id="t4")
    done = resume_agent(graph, "t4", "  ")
    assert done["error"] == "no items left to compare after skipping"


def test_the_cap_stops_further_questions() -> None:
    graph = graph_for("Amul Milk", limit=1)
    run_agent(graph, TEXT, AS_OF, thread_id="t5")
    done = resume_agent(graph, "t5", "Zzz Nothing")
    assert "question" not in done
    assert "No platform could price the whole basket" in done["explanation"]


def test_without_clarification_an_unmatched_item_runs_straight_through() -> None:
    graph = graph_for("Amul Milk", limit=0, saver=False)
    done = run_agent(graph, TEXT, AS_OF)
    assert "question" not in done
    assert "No platform could price the whole basket" in done["explanation"]


def test_the_options_are_validated() -> None:
    request = ParsedRequest(lines=(BasketLine(name="Milk"),))
    with pytest.raises(ValueError, match="checkpointer"):
        build_graph(lambda t: request, {}, HashingEmbedder(), max_clarifications=1)
    with pytest.raises(ValueError, match="negative"):
        build_graph(lambda t: request, {}, HashingEmbedder(), max_clarifications=-1)


def test_warnings_merge_without_repeats() -> None:
    assert merge_warnings(["a", "b"], ["b", "c", "c"]) == ["a", "b", "c"]


def test_suggestions_are_distinct_and_capped() -> None:
    found = {
        "Swiggy": [listing("Swiggy", f"s{i}", f"Item {i}", "1 L") for i in range(4)],
        "Zepto": [listing("Zepto", "z1", "Item 0", "1 L"), listing("Zepto", "z2", "Item 9", "1 L")],
    }
    assert suggestions(found) == ["Item 0", "Item 1", "Item 2", "Item 3", "Item 9"]
    assert suggestions(found, limit=2) == ["Item 0", "Item 1"]
