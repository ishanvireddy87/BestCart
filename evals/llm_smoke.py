r"""Live check that the key and model work: one parse and one explanation (under one cent).

Run: python evals\llm_smoke.py
"""

from bestcart.agent.explain import (
    AppliedOffer,
    ExplanationFacts,
    PlatformFacts,
    verify_explanation,
)
from bestcart.agent.llm import build_llm, claude_parser, make_explainer

PLATFORMS = ("swiggy", "zomato", "zepto", "instamart", "toing")
REQUEST = (
    "two Lay's Classic and a 750 ml Coca-Cola, paying with my HDFC card, "
    "it's my first order, I have Swiggy One"
)
ALPHA = PlatformFacts(
    platform="Alpha",
    total_paise=12000,
    items_paise=10000,
    fees_paise=3000,
    discounts_paise=1000,
    applied=(AppliedOffer(code="SAVE10", amount_paise=1000),),
)
BETA = PlatformFacts(
    platform="Beta", total_paise=13500, items_paise=11000, fees_paise=2500, discounts_paise=0
)
FACTS = ExplanationFacts(
    ranking=(ALPHA, BETA),
    saving_vs_next_paise=1500,
    saving_vs_worst_paise=1500,
)


def main() -> None:
    llm = build_llm()
    print("model:", getattr(llm, "model", getattr(llm, "model_name", "?")))
    parsed = claude_parser(llm, PLATFORMS)(REQUEST)
    print("\nrequest:", REQUEST)
    print("parsed :", parsed.model_dump(mode="json"))
    text = make_explainer(llm)(FACTS)
    print("\nexplanation:", text)
    print("verifier problems:", verify_explanation(text, FACTS) or "none")


if __name__ == "__main__":
    main()
