"""Interactive demo: an item nobody has pauses the agent and asks what you meant.

Run: python evals\agent_clarify_probe.py "Amul Milk"
"""

import sys
from datetime import date

from bestcart.agent.checkpoint import memory_checkpointer
from bestcart.agent.graph import build_graph, resume_agent, run_agent
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import SentenceTransformerEmbedder
from bestcart.sources import build_adapters


def main() -> None:
    item = " ".join(sys.argv[1:]) or "Amul Milk"
    parsed = ParsedRequest(lines=(BasketLine(name=item),))
    graph = build_graph(
        lambda text: parsed,
        build_adapters(),
        SentenceTransformerEmbedder(),
        max_clarifications=2,
        checkpointer=memory_checkpointer(),
    )
    result = run_agent(graph, item, date(2026, 12, 9), thread_id="demo")
    while "question" in result:
        ask = result["question"]
        print("\n" + ask["question"])
        for option in ask["options"]:
            print("  -", option)
        answer = input(f"Your answer (or '{ask['skip']}'): ")
        result = resume_agent(graph, "demo", answer)
    print("\n" + result.get("explanation", result.get("error", "")))
    for warning in result.get("warnings", []):
        print("warning:", warning)


if __name__ == "__main__":
    main()
