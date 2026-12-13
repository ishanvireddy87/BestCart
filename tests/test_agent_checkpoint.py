"""The checkpointer must know our state types, so pausing works under strict loading."""

from datetime import date

import pytest
from langgraph.checkpoint.memory import MemorySaver

from agent_fakes import fake_adapter, listing
from bestcart.agent.checkpoint import allowed_types, memory_checkpointer
from bestcart.agent.graph import build_graph, resume_agent, run_agent
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder

AS_OF = date(2026, 12, 9)
ICE = "Amul Vanilla Ice Cream"


def pause_and_resume(saver) -> dict:
    adapters = {
        "Swiggy": fake_adapter(
            "Swiggy", [listing("Swiggy", "sw-1", ICE, "1 L", 20000)], fee_paise=3000
        )
    }
    request = ParsedRequest(lines=(BasketLine(name="Amul Milk"),))
    graph = build_graph(
        lambda text: request, adapters, HashingEmbedder(), max_clarifications=1, checkpointer=saver
    )
    paused = run_agent(graph, "amul milk", AS_OF, thread_id="t")
    assert "question" in paused
    return resume_agent(graph, "t", ICE)


def noise(caplog, recwarn) -> str:
    return caplog.text + " ".join(str(warning.message) for warning in recwarn)


def test_the_default_saver_warns_about_unregistered_types(caplog, recwarn) -> None:
    pause_and_resume(MemorySaver())
    assert "unregistered type" in noise(caplog, recwarn)


def test_our_saver_loads_every_state_type_without_warnings(caplog, recwarn) -> None:
    done = pause_and_resume(memory_checkpointer())
    assert done["ranking"][0].total_paise == 23000
    assert "unregistered type" not in noise(caplog, recwarn)


def test_the_allowed_list_covers_models_enums_and_nested_types() -> None:
    allowed = allowed_types()
    for expected in [
        ("bestcart.agent.state", "ParsedRequest"),
        ("bestcart.agent.state", "LineMatch"),
        ("bestcart.agent.state", "PlatformResult"),
        ("bestcart.models", "Listing"),
        ("bestcart.models", "FeeKind"),
        ("bestcart.pricing", "CostBreakdown"),
        ("bestcart.pricing", "FeeLine"),
    ]:
        assert expected in allowed
    assert allowed == sorted(set(allowed))
    with pytest.raises(AssertionError):
        assert ("bestcart.pricing", "landed_cost") in allowed
