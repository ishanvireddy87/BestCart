"""The agent graph. Nodes are plain functions; parser, adapters and embedder are injected."""

import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.errors import GraphInterrupt, GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from bestcart.adapters.base import AdapterError, PlatformAdapter
from bestcart.agent.explain import (
    Explainer,
    ExplainerError,
    build_facts,
    template_explainer,
    verify_explanation,
)
from bestcart.agent.match import DEFAULT_MIN_COVERAGE, DEFAULT_MIN_SCORE, match_line
from bestcart.agent.rank import (
    cart_for_request,
    price_platform,
    rank_results,
    saved_settings_note,
)
from bestcart.agent.state import AgentState, BasketLine, LineMatch, ParsedRequest, SavedSettings
from bestcart.matching.embed import Embedder
from bestcart.models import Listing
from bestcart.tracing import NullTracer, Tracer

RequestParser = Callable[[str], ParsedRequest]
DEFAULT_PARSE_ATTEMPTS = 3
DEFAULT_MAX_STEPS = 12
SKIP_WORD = "skip"
DEFAULT_MAX_LOOKUPS = 60  # items x platforms searched in one run


class ParserUnavailable(ValueError):
    """The parser could not be reached (a failed model call); retrying will not help."""


def feedback_text(request_text: str, reason: str) -> str:
    """The request again, with the reason the previous answer was rejected."""
    return (
        f"{request_text}\n\nYour previous answer was rejected: {reason}. "
        "Answer again, fixing that. Only use what the request actually says."
    )


# Each step and the state key it produces; the router runs the first step whose key is missing.
STEPS = (
    ("parsed", "parse"),
    ("candidates", "search"),
    ("matches", "match"),
    ("results", "price"),
    ("ranking", "rank"),
    ("explanation", "explain"),
)


def unmatched_indexes(matches: Sequence[LineMatch]) -> list[int]:
    """Positions of basket lines that no platform has an acceptable listing for."""
    return [index for index, match in enumerate(matches) if match.anchor_platform is None]


def _needs_clarification(state: AgentState, limit: int) -> bool:
    if limit <= 0 or state.get("clarifications", 0) >= limit:
        return False
    return bool(unmatched_indexes(state["matches"]))


def next_step(state: AgentState, max_clarifications: int = 0) -> str:
    """Pick the next node from the state: end on an error, else the first unfinished step."""
    if "error" in state:
        return "end"
    for key, node in STEPS:
        if state.get(key) is None:
            return node
        if key == "matches" and _needs_clarification(state, max_clarifications):
            return "clarify"
    return "end"


def merge_warnings(existing: Sequence[str], new: Sequence[str]) -> list[str]:
    """Existing warnings followed by the new ones, without repeats."""
    merged = list(existing)
    merged.extend(warning for warning in new if warning not in merged)
    return merged


def suggestions(found: Mapping[str, Sequence[Listing]], limit: int = 5) -> list[str]:
    """Distinct names of the available listings found for a line, as options to offer."""
    names: list[str] = []
    for platform in sorted(found):
        for listing in found[platform]:
            if listing.available and listing.name not in names:
                names.append(listing.name)
    return names[:limit]


def _config(thread_id: str | None, max_steps: int) -> dict[str, Any]:
    """Run settings. The trace id is the thread id when there is one, so a resume joins it."""
    configurable = {"trace_id": thread_id or uuid.uuid4().hex}
    if thread_id is not None:
        configurable["thread_id"] = thread_id
    return {"recursion_limit": max_steps, "configurable": configurable}


def _finish(graph: Any, result: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Drop LangGraph's marker and, if the run is paused, add the pending question."""
    result = {key: value for key, value in result.items() if key != "__interrupt__"}
    pending: list[Any] = []
    if "thread_id" in config["configurable"]:
        snapshot = graph.get_state(config)
        if snapshot.next:
            pending = [item.value for task in snapshot.tasks for item in task.interrupts]
    return {**result, "question": pending[0]} if pending else result


def _invoke(
    graph: Any, payload: Any, config: dict[str, Any], base: dict[str, Any]
) -> dict[str, Any]:
    try:
        result = graph.invoke(payload, config=config)
    except GraphRecursionError:
        steps = config["recursion_limit"]
        return {**base, "error": f"stopped after {steps} steps without finishing"}
    return _finish(graph, result, config)


def run_agent(
    graph: Any,
    request_text: str,
    as_of: date,
    *,
    max_steps: int = DEFAULT_MAX_STEPS,
    thread_id: str | None = None,
    saved: SavedSettings | None = None,
) -> dict[str, Any]:
    """Run the graph with a step limit. A paused run returns a "question" to answer."""
    start: dict[str, Any] = {"request_text": request_text, "as_of": as_of}
    if saved is not None:
        start["saved"] = saved
    return _invoke(graph, start, _config(thread_id, max_steps), start)


def resume_agent(
    graph: Any, thread_id: str, answer: str, *, max_steps: int = DEFAULT_MAX_STEPS
) -> dict[str, Any]:
    """Continue a paused run with the user's answer."""
    return _invoke(graph, Command(resume=answer), _config(thread_id, max_steps), {})


def _facts(update: dict[str, Any]) -> dict[str, Any]:
    """Counts and labels worth recording for a step: never the request text or any prices."""
    facts: dict[str, Any] = {}
    for key, value in update.items():
        if key == "parsed":
            facts["lines"] = len(value.lines)
        elif key == "error":
            facts["failed"] = True
        elif key == "explanation_source":
            facts[key] = value
        elif isinstance(value, list):
            facts[f"{key}_count"] = len(value)
    return facts


def traced(
    name: str, node: Callable[[AgentState], dict[str, Any]], tracer: Tracer
) -> Callable[[AgentState, RunnableConfig], dict[str, Any]]:
    """Wrap a node so each run of it is one span. With the NullTracer this changes nothing."""

    def run(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
        trace_id = config.get("configurable", {}).get("trace_id", "")
        with tracer.span(trace_id, name) as span:
            try:
                update = node(state)
            except GraphInterrupt:
                span.status = "paused"
                raise
            span.attrs.update(_facts(update))
            return update

    return run


def build_graph(
    parser: RequestParser,
    adapters: Mapping[str, PlatformAdapter],
    embedder: Embedder,
    *,
    per_platform: int = 10,
    min_score: float = DEFAULT_MIN_SCORE,
    min_coverage: float = DEFAULT_MIN_COVERAGE,
    max_lookups: int = DEFAULT_MAX_LOOKUPS,
    max_parse_attempts: int = DEFAULT_PARSE_ATTEMPTS,
    explainer: Explainer = template_explainer,
    max_clarifications: int = 0,
    checkpointer: Any | None = None,
    tracer: Tracer | None = None,
) -> Any:
    """Compile parse -> search -> match -> price -> rank -> explain; parse retries are capped."""
    if max_parse_attempts < 1:
        raise ValueError("max_parse_attempts must be at least 1")
    if max_clarifications < 0:
        raise ValueError("max_clarifications must not be negative")
    if max_clarifications > 0 and checkpointer is None:
        raise ValueError("clarification needs a checkpointer to pause and resume")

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
        lookups = len(state["parsed"].lines) * len(adapters)
        if lookups > max_lookups:
            return {"error": f"too many lookups: {lookups} (limit {max_lookups})"}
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
        merged = merge_warnings(state.get("warnings", []), warnings)
        return {"candidates": candidates, "warnings": merged}

    def match(state: AgentState) -> dict[str, Any]:
        lines = state["parsed"].lines
        pairs = zip(lines, state["candidates"], strict=True)
        matches = [match_line(line, c, embedder, min_score, min_coverage) for line, c in pairs]
        notes = [
            f'{platform}: left out for "{m.line.name}" because two similar variants tied'
            for m in matches
            for platform in m.ambiguous
        ]
        return {"matches": matches, "warnings": merge_warnings(state.get("warnings", []), notes)}

    def price(state: AgentState) -> dict[str, Any]:
        saved = state.get("saved")
        cart = cart_for_request(state["parsed"], state["as_of"], saved)
        results = [
            price_platform(name, adapter, state["matches"], cart)
            for name, adapter in sorted(adapters.items())
        ]
        problems = [f"{r.platform}: {r.problem}" for r in results if r.problem]
        note = saved_settings_note(state["parsed"], saved)
        merged = merge_warnings(state.get("warnings", []), problems + ([note] if note else []))
        return {"results": results, "warnings": merged}

    def clarify(state: AgentState) -> dict[str, Any]:
        parsed = state["parsed"]
        index = unmatched_indexes(state["matches"])[0]
        line = parsed.lines[index]
        answer = interrupt(
            {
                "question": f'I could not find "{line.name}" on any platform. What did you mean?',
                "line": line.name,
                "options": suggestions(state["candidates"][index]),
                "skip": SKIP_WORD,
            }
        )
        reply = str(answer).strip()
        warnings = list(state.get("warnings", []))
        update: dict[str, Any] = {
            "clarifications": state.get("clarifications", 0) + 1,
            "candidates": None,
            "matches": None,
            "results": None,
            "ranking": None,
        }
        if not reply or reply.casefold() == SKIP_WORD:
            kept = tuple(item for i, item in enumerate(parsed.lines) if i != index)
            warnings.append(f'skipped "{line.name}" at your request')
            if not kept:
                return {"error": "no items left to compare after skipping", "warnings": warnings}
            update["parsed"] = parsed.model_copy(update={"lines": kept})
        else:
            renamed = BasketLine(name=reply, quantity=line.quantity, size_label=line.size_label)
            lines = tuple(renamed if i == index else item for i, item in enumerate(parsed.lines))
            update["parsed"] = parsed.model_copy(update={"lines": lines})
        update["warnings"] = warnings
        return update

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

    def route(state: AgentState) -> str:
        return next_step(state, max_clarifications)

    nodes = {
        "parse": parse,
        "search": search,
        "match": match,
        "clarify": clarify,
        "price": price,
        "rank": rank,
        "explain": explain,
    }
    destinations = {name: name for name in nodes} | {"end": END}
    graph = StateGraph(AgentState)
    for name, node in nodes.items():
        graph.add_node(name, traced(name, node, tracer or NullTracer()))
    graph.add_conditional_edges(START, route, destinations)
    for name in nodes:
        graph.add_conditional_edges(name, route, destinations)
    return graph.compile(checkpointer=checkpointer)
