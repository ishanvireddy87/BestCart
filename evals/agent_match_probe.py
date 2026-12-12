"""Probe: what the agent's matching does on the real fixture platforms with real MiniLM.

Not a metric: it prints matches so we can see them. SYNTHETIC fixtures.
Run: python evals\agent_match_probe.py
"""

from datetime import date

from bestcart.agent.graph import build_graph
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.matching.embed import SentenceTransformerEmbedder
from bestcart.sources import build_adapters

REQUESTS = ("Lay's Classic", "Amul Milk", "Coca-Cola", "Maggi Noodles", "Cadbury Dairy Milk")


def parser_for(parsed: ParsedRequest):
    return lambda text: parsed


def main() -> None:
    adapters = build_adapters()
    real = sorted(n for n, a in adapters.items() if not a.synthetic)
    print("real platforms:", real or "none (all synthetic fixtures)")
    embedder = SentenceTransformerEmbedder()
    for text in REQUESTS:
        parsed = ParsedRequest(lines=(BasketLine(name=text),))
        graph = build_graph(parser_for(parsed), adapters, embedder)
        result = graph.invoke({"request_text": text, "as_of": date(2026, 12, 9)})
        match = result["matches"][0]
        print(f"\n{text}   (anchor: {match.anchor_platform})")
        for platform, found in match.listings.items():
            if found is None:
                count = len(result["candidates"][0][platform])
                print(f"  {platform:<10} -   ({count} candidates, none acceptable)")
                continue
            price = found.unit_price_paise / 100
            print(
                f"  {platform:<10} {found.name} | {found.size_label} | Rs {price:.2f}"
                f" | score {match.scores[platform]:.2f}"
            )
        for warning in result["warnings"]:
            print("  warning:", warning)


if __name__ == "__main__":
    main()
