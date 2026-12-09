"""Probe: rank the fixture platforms for a real basket, with and without a bank card.

Not a metric: it prints the ranking so we can see it. SYNTHETIC fixtures.
Run: python evals\agent_rank_probe.py
"""

from datetime import date

from bestcart.adapters import load_adapters
from bestcart.agent.graph import build_graph
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import SentenceTransformerEmbedder

LINES = (
    BasketLine(name="Lay's Classic", quantity=2),
    BasketLine(name="Coca-Cola"),
    BasketLine(name="Maggi Noodles", quantity=3),
)
SCENARIOS = (
    ("no card, not first order", None, False),
    ("hdfc card", "hdfc", False),
    ("hdfc card, first order", "hdfc", True),
)


def parser_for(parsed: ParsedRequest):
    return lambda text: parsed


def main() -> None:
    adapters = load_adapters()
    embedder = SentenceTransformerEmbedder()
    for label, bank, first in SCENARIOS:
        parsed = ParsedRequest(lines=LINES, bank=bank, is_first_order=first)
        graph = build_graph(parser_for(parsed), adapters, embedder)
        result = graph.invoke({"request_text": label, "as_of": date(2026, 12, 9)})
        print(f"\n{label}")
        for rank, item in enumerate(result["ranking"], start=1):
            if item.total_paise is None:
                detail = f"not priced ({item.problem or 'missing ' + ', '.join(item.missing)})"
            else:
                detail = f"Rs {item.total_paise / 100:.2f}"
            print(f"  {rank}. {item.platform:<10} {detail}")
        for warning in result["warnings"]:
            print("  warning:", warning)


if __name__ == "__main__":
    main()
