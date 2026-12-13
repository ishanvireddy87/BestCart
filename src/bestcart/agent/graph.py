"""The agent graph. Nodes are plain functions; parser, adapters and embedder are injected."""

from collections.abc import Callable, Mapping
from typing import Any

from langgraph.graph import END, START, StateGraph

from bestcart.adapters.base import AdapterError, PlatformAdapter
from bestcart.agent.explain import (
    Explainer,
    ExplainerError,
    build_facts,
    template_explainer,
    verify_explanation,
)
from bestcart.agent.match import DEFAULT_MIN_COVERAGE, DEFAULT_MIN_SCORE, match_line
from bestcart.agent.rank import cart_for_request, price_platform, rank_results
from bestcart.agent.state import AgentState, ParsedRequest
from bestcart.matching.embed import Embedder
from bestcart.models import Listing

RequestParser = Callable[[str], ParsedRequest]
DEFAULT_PARSE_ATTEMPTS = 3


class ParserUnavailable(ValueError):
    """The parser could not be reached (a failed model call); retrying will not help."""


def feedback_text(request_text: str, reason: str) -> str:
    """The request again, with the reason the previous answer was rejected."""
    return (
        f"{request_text}\n\nYour previous answer was rejected: {reason}. "
        "Answer again, fixing that. Only use what the request actually says."
    )


def build_graph(
    parser: RequestParser,
    adapters: Mapping[str, PlatformAdapter],
    embedder: Embedder,
    *,
    per_platform: int = 10,
    min_score: float = DEFAULT_MIN_SCORE,
    min_coverage: float = DEFAULT_MIN_COVERAGE,
    max_parse_attempts: int = DEFAULT_PARSE_ATTEMPTS,
    explainer: Explainer = template_explainer,
) -> Any:
    """Compile parse -> search -> match -> price -> rank -> explain; parse retries are capped."""
    if max_parse_attempts < 1:
        raise ValueError("max_parse_attempts must be at least 1")

    def parse(state: AgentState) -> dict[str, Any]:
        text = state["request_text"]
        warnings = list(state.get("warnings", []))
        reason = ""
        for attempt in range(1, max_parse_attempts + 1):
            try:
                return {"parsed": parser(text), "warnings": warnings}
            except ParserUnavailable as exc:
                return {"error": f"could not parse the request: {exc}", "warnings": warnings}
            except ValueError as exc:
                reason = str(exc)
                if attempt < max_parse_attempts:
                    warnings.append(f"parse attempt {attempt} rejected ({reason}); retrying")
                    text = feedback_text(state["request_text"], reason)
        return {
            "error": f"could not parse the request after {max_parse_attempts} attempts: {reason}",
            "warnings": warnings,
        }

    def search(state: AgentState) -> dict[str, Any]:
        candidates: list[dict[str, list[Listing]]] = []
        warnings: list[str] = []
        for line in state["parsed"].lines:
            found: dict[str, list[Listing]] = {}
            for name, adapter in sorted(adapters.items()):
                try:
                    found[name] = adapter.search(line.name, limit=per_platform)
                except AdapterError as exc:
                    found[name] = []
                    warnings.append(f"{name}: {exc}")
            candidates.append(found)
        return {"candidates": candidates, "warnings": [*state.get("warnings", []), *warnings]}

    def match(state: AgentState) -> dict[str, Any]:
        lines = state["parsed"].lines
        pairs = zip(lines, state["candidates"], strict=True)
        matches = [match_line(line, c, embedder, min_score, min_coverage) for line, c in pairs]
        return {"matches": matches}

    def price(state: AgentState) -> dict[str, Any]:
        cart = cart_for_request(state["parsed"], state["as_of"])
        results = [
            price_platform(name, adapter, state["matches"], cart)
            for name, adapter in sorted(adapters.items())
        ]
        problems = [f"{r.platform}: {r.problem}" for r in results if r.problem]
        return {"results": results, "warnings": [*state.get("warnings", []), *problems]}

    def rank(state: AgentState) -> dict[str, Any]:
        return {"ranking": rank_results(state["results"])}

    def explain(state: AgentState) -> dict[str, Any]:
        facts = build_facts(state["ranking"])
        warnings = list(state.get("warnings", []))
        source = "template" if explainer is template_explainer else "model"
        try:
            text = explainer(facts)
        except ExplainerError as exc:
            warnings.append(f"explainer failed ({exc}); using the template")
            text, source = template_explainer(facts), "template"
        problems = verify_explanation(text, facts)
        if problems:
            warnings.append("explanation replaced by the template: " + "; ".join(problems))
            text, source = template_explainer(facts), "template"
        return {"explanation": text, "explanation_source": source, "warnings": warnings}

    def after_parse(state: AgentState) -> str:
        return "end" if "error" in state else "search"

    graph = StateGraph(AgentState)
    graph.add_node("parse", parse)
    graph.add_node("search", search)
    graph.add_node("match", match)
    graph.add_node("price", price)
    graph.add_node("rank", rank)
    graph.add_edge(START, "parse")
    graph.add_conditional_edges("parse", after_parse, {"end": END, "search": "search"})
    graph.add_edge("search", "match")
    graph.add_edge("match", "price")
    graph.add_edge("price", "rank")
    graph.add_node("explain", explain)
    graph.add_edge("rank", "explain")
    graph.add_edge("explain", END)
    return graph.compile()
