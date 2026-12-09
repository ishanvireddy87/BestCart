"""The agent graph. Nodes are plain functions; the parser is injected so tests need no LLM."""

from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from bestcart.agent.state import AgentState, ParsedRequest

RequestParser = Callable[[str], ParsedRequest]


def build_graph(parser: RequestParser) -> Any:
    """Compile the graph. A parser failure becomes state['error'] instead of an exception."""

    def parse(state: AgentState) -> dict[str, Any]:
        try:
            return {"parsed": parser(state["request_text"])}
        except ValueError as exc:
            return {"error": f"could not parse the request: {exc}"}

    graph = StateGraph(AgentState)
    graph.add_node("parse", parse)
    graph.add_edge(START, "parse")
    graph.add_edge("parse", END)
    return graph.compile()
