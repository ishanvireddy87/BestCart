"""Probe: rank the fixture platforms for real baskets and show why offers did or did not apply.

Not a metric: it prints the ranking and the engine's own reasons. SYNTHETIC fixtures.
Run: python evals\agent_rank_probe.py
"""

from datetime import date

from bestcart.agent.graph import build_graph
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import SentenceTransformerEmbedder
from bestcart.sources import build_adapters

BASKETS = {
    "small": (
        BasketLine(name="Lay's Classic", quantity=2),
        BasketLine(name="Coca-Cola"),
        BasketLine(name="Maggi Noodles", quantity=3),
    ),
    "large": (
        BasketLine(name="Lay's Classic", quantity=6),
        BasketLine(name="Coca-Cola", quantity=4),
        BasketLine(name="Maggi Noodles", quantity=6),
    ),
}
SCENARIOS = (
    ("small basket, no card", "small", None, False),
    ("large basket, no card", "large", None, False),
    ("large basket, kotak card, first order", "large", "kotak", True),
)


def parser_for(parsed: ParsedRequest):
    return lambda text: parsed


def rupees(paise: int) -> str:
    return f"{paise / 100:.2f}"


def main() -> None:
    adapters = build_adapters()
    real = sorted(n for n, a in adapters.items() if not a.synthetic)
    print("real platforms:", real or "none (all synthetic fixtures)")
    embedder = SentenceTransformerEmbedder()
    for label, basket, bank, first in SCENARIOS:
        parsed = ParsedRequest(lines=BASKETS[basket], bank=bank, is_first_order=first)
        graph = build_graph(parser_for(parsed), adapters, embedder)
        result = graph.invoke({"request_text": label, "as_of": date(2026, 12, 9)})
        print(f"\n{label}")
        print("  " + result["explanation"])
        for rank, item in enumerate(result["ranking"], start=1):
            if item.breakdown is None:
                print(f"  {rank}. {item.platform:<10} not priced {item.missing} {item.problem}")
                continue
            b = item.breakdown
            print(
                f"  {rank}. {item.platform:<10} Rs {rupees(b.total_paise)}"
                f"  (items {rupees(b.items_subtotal_paise)}, fees {rupees(b.fees_total_paise)},"
                f" discounts {rupees(b.discounts_total_paise)})"
            )
            for line in b.discount_lines:
                print(f"       applied {line.code}: -{rupees(line.amount_paise)}")
            for skipped in b.skipped_offers:
                print(f"       skipped {skipped.code}: {skipped.reason}")


if __name__ == "__main__":
    main()
