"""A platform left out because two variants tie must say so, in the match and in the run."""

from datetime import date

from agent_fakes import fake_adapter, listing
from bestcart.agent.graph import build_graph, run_agent
from bestcart.agent.match import match_line
from bestcart.agent.state import BasketLine, ParsedRequest

NAME = "Amul Vanilla Ice Cream"
LINE = BasketLine(name=NAME)


class SameEmbedder:
    """Every text gets the same vector, so every candidate ties on similarity."""

    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


def candidates(b_options: list) -> dict:
    return {"A": [listing("A", "a1", NAME, "1 L")], "B": b_options}


def test_two_tied_variants_are_recorded_as_ambiguous() -> None:
    both = [listing("B", "b1", NAME + " Tub", "1 L"), listing("B", "b2", NAME + " Cup", "1 L")]
    match = match_line(LINE, candidates(both), SameEmbedder())
    assert match.ambiguous == ("B",)
    assert match.listings["B"] is None
    assert match.listings["A"].listing_id == "a1"


def test_a_single_option_is_not_ambiguous() -> None:
    match = match_line(LINE, candidates([listing("B", "b1", NAME + " Tub", "1 L")]), SameEmbedder())
    assert match.ambiguous == ()
    assert match.listings["B"].listing_id == "b1"


def test_the_run_reports_the_ambiguity_as_a_warning() -> None:
    both = [listing("B", "b1", NAME + " Tub", "1 L"), listing("B", "b2", NAME + " Cup", "1 L")]
    adapters = {
        "A": fake_adapter("A", [listing("A", "a1", NAME, "1 L", 20000)]),
        "B": fake_adapter("B", both),
    }
    request = ParsedRequest(lines=(LINE,))
    graph = build_graph(lambda text: request, adapters, SameEmbedder())
    result = run_agent(graph, "ice cream", date(2026, 12, 9))
    expected = f'B: left out for "{NAME}" because two similar variants tied'
    assert expected in result["warnings"]
    assert [r.platform for r in result["ranking"]] == ["A", "B"]
    assert result["ranking"][1].total_paise is None
