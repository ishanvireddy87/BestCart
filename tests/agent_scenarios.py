"""Whole-run scenarios for the agent: real graph, scripted parser, fake platforms, no model.

Each scenario raises AssertionError if the run disagrees with what the pricing engine computes
directly for the same basket. The data is synthetic.
"""

from collections.abc import Callable
from datetime import date

from agent_fakes import fake_adapter, listing
from bestcart.agent.checkpoint import memory_checkpointer
from bestcart.agent.graph import build_graph, resume_agent, run_agent
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder
from bestcart.models import Cart, OrderLine
from bestcart.pricing import landed_cost

AS_OF = date(2026, 12, 9)
ICE = "Amul Vanilla Ice Cream"
NOODLES = "Maggi Masala Noodles"


def engine_total(adapter, listing_id: str, quantity: int) -> int:
    """What the pricing engine says for one line on one platform, computed directly."""
    quote = adapter.get_quote([OrderLine(listing_id=listing_id, quantity=quantity)])
    return landed_cost(quote, Cart(as_of=AS_OF)).total_paise


def make_graph(adapters, lines, *, clarifications: int = 0):
    request = ParsedRequest(lines=tuple(lines))
    return build_graph(
        lambda text: request,
        adapters,
        HashingEmbedder(),
        max_clarifications=clarifications,
        checkpointer=memory_checkpointer() if clarifications else None,
    )


def three_ice_platforms() -> dict:
    return {
        "A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)]),
        "C": fake_adapter("C", [listing("C", "c1", ICE, "1 L", 19500)], fee_paise=5000),
    }


def happy_path() -> None:
    adapters = three_ice_platforms()
    graph = make_graph(adapters, [BasketLine(name=ICE, quantity=2)])
    result = run_agent(graph, "two ice creams", AS_OF)
    ranking = result["ranking"]
    assert "error" not in result
    assert [r.platform for r in ranking] == ["B", "A", "C"]
    assert [r.total_paise for r in ranking] == [42000, 43000, 44000]
    ids = {"A": "a1", "B": "b1", "C": "c1"}
    for item in ranking:
        assert item.total_paise == engine_total(adapters[item.platform], ids[item.platform], 2)


def missing_item() -> None:
    adapters = {
        "A": fake_adapter(
            "A",
            [listing("A", "a1", ICE, "1 L", 20000), listing("A", "a2", NOODLES, "70 g", 1500)],
            fee_paise=3000,
        ),
        "B": fake_adapter(
            "B",
            [listing("B", "b1", ICE, "1 L", 19000), listing("B", "b2", NOODLES, "70 g", 1500)],
        ),
        "C": fake_adapter("C", [listing("C", "c1", ICE, "1 L", 15000)]),
    }
    graph = make_graph(adapters, [BasketLine(name=ICE), BasketLine(name=NOODLES)])
    result = run_agent(graph, "ice cream and noodles", AS_OF)
    ranking = result["ranking"]
    assert [r.platform for r in ranking] == ["B", "A", "C"]
    assert [r.total_paise for r in ranking[:2]] == [20500, 24500]
    assert ranking[2].total_paise is None
    assert ranking[2].missing


def failing_platform() -> None:
    adapters = three_ice_platforms()
    adapters["C"] = fake_adapter(
        "C", [listing("C", "c1", ICE, "1 L", 19500)], fee_paise=5000, fail_quote=True
    )
    graph = make_graph(adapters, [BasketLine(name=ICE)])
    result = run_agent(graph, "ice cream", AS_OF)
    ranking = result["ranking"]
    assert "error" not in result
    assert [r.platform for r in ranking] == ["B", "A", "C"]
    assert ranking[2].total_paise is None
    assert "quote service down" in (ranking[2].problem or "")


def clarify_then_answer() -> None:
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    graph = make_graph(adapters, [BasketLine(name="Amul Milk")], clarifications=1)
    paused = run_agent(graph, "amul milk", AS_OF, thread_id="answer")
    assert "question" in paused
    done = resume_agent(graph, "answer", ICE)
    assert "error" not in done
    assert done["ranking"][0].total_paise == engine_total(adapters["A"], "a1", 1) == 23000


def clarify_then_skip() -> None:
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    lines = [BasketLine(name="Amul Milk"), BasketLine(name=ICE)]
    graph = make_graph(adapters, lines, clarifications=1)
    paused = run_agent(graph, "milk and ice cream", AS_OF, thread_id="skip")
    assert "question" in paused
    done = resume_agent(graph, "skip", "skip")
    assert "error" not in done
    assert done["ranking"][0].total_paise == engine_total(adapters["A"], "a1", 1)
    assert any("skipped" in warning and "Amul Milk" in warning for warning in done["warnings"])


def mixed_live_and_synthetic() -> None:
    live = fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)
    live.synthetic = False
    adapters = {"A": live, "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)])}
    graph = make_graph(adapters, [BasketLine(name=ICE)])
    result = run_agent(graph, "ice cream", AS_OF)
    flags = {r.platform: r.synthetic for r in result["ranking"]}
    assert flags == {"A": False, "B": True}
    assert "synthetic" in result["explanation"].casefold()


def step_limit() -> None:
    graph = make_graph(three_ice_platforms(), [BasketLine(name=ICE)])
    result = run_agent(graph, "ice cream", AS_OF, max_steps=2)
    assert "stopped after 2 steps" in result["error"]


SCENARIOS: dict[str, Callable[[], None]] = {
    "happy_path": happy_path,
    "missing_item": missing_item,
    "failing_platform": failing_platform,
    "clarify_then_answer": clarify_then_answer,
    "clarify_then_skip": clarify_then_skip,
    "mixed_live_and_synthetic": mixed_live_and_synthetic,
    "step_limit": step_limit,
}
