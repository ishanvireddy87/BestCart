"""Run the agent on fixture platforms with tracing on, then print per-step timings.

Synthetic platforms and a hashing embedder: no model, no key, no network. Run:
python evals\trace_demo.py
"""

from datetime import date
from pathlib import Path

from bestcart.adapters import load_adapters
from bestcart.agent.graph import build_graph, run_agent
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import HashingEmbedder
from bestcart.tracing import FileTracer, read_trace, summarize

TRACE_FILE = Path("traces") / "demo.jsonl"
RUNS = 20
BASKET = ParsedRequest(
    lines=(BasketLine(name="Lay's Classic", quantity=2), BasketLine(name="Maggi Noodles"))
)


def main() -> None:
    TRACE_FILE.unlink(missing_ok=True)
    graph = build_graph(
        lambda text: BASKET, load_adapters(), HashingEmbedder(), tracer=FileTracer(TRACE_FILE)
    )
    ranked = sum("ranking" in run_agent(graph, "demo", date(2026, 12, 9)) for _ in range(RUNS))
    print(f"{RUNS} runs on fixture platforms with a hashing embedder; {ranked} reached a ranking")
    print(f"{'step':10} {'count':>5} {'median_ms':>9} {'max_ms':>7}")
    for step, row in summarize(read_trace(TRACE_FILE)).items():
        print(f"{step:10} {row['count']:>5} {row['median_ms']:>9} {row['max_ms']:>7}")
    print(f"trace file: {TRACE_FILE}")


main()
