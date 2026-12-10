"""Tests for explanation facts, the template, the number check and the explain node."""

from datetime import date

from agent_fakes import fake_adapter, listing
from bestcart.agent.explain import (
    ExplainerError,
    build_facts,
    rupees,
    template_explainer,
    verify_explanation,
)
from bestcart.agent.graph import build_graph
from bestcart.agent.state import BasketLine, ParsedRequest, PlatformResult
from bestcart.matching.embed import HashingEmbedder
from bestcart.pricing import CostBreakdown, DiscountLine, FeeLine, SkippedOffer

AS_OF = date(2026, 12, 9)


def priced(
    platform: str,
    items: int,
    fee: int,
    discount: int = 0,
    *,
    waived: str | None = None,
    skipped: tuple[SkippedOffer, ...] = (),
) -> PlatformResult:
    fee_line = FeeLine(
        kind="delivery",
        listed_paise=fee,
        charged_paise=0 if waived else fee,
        waived_reason=waived,
    )
    discounts = (DiscountLine(code="SAVE10", kind="coupon", amount_paise=discount),)
    breakdown = CostBreakdown(
        platform=platform,
        items_subtotal_paise=items,
        fee_lines=(fee_line,),
        discount_lines=discounts if discount else (),
        skipped_offers=skipped,
    )
    return PlatformResult(platform=platform, total_paise=breakdown.total_paise, breakdown=breakdown)


ALPHA = priced("Alpha", 10000, 3000, 1000)  # 12000
BETA = priced("Beta", 11000, 2500)  # 13500
GAMMA = priced("Gamma", 12000, 4000)  # 16000
DELTA = PlatformResult(platform="Delta", missing=("milk",))
ECHO = PlatformResult(platform="Echo", problem="down")
XRAY = priced(
    "Xray",
    10000,
    3000,
    waived="free above \u20b9249",
    skipped=(
        SkippedOffer(code="MIN299", reason="minimum order \u20b9299.00 not met"),
        SkippedOffer(code="OLD", reason="expired on 2026-10-31"),
    ),
)


def test_facts_sort_platforms_and_compute_the_savings() -> None:
    facts = build_facts([GAMMA, DELTA, ALPHA, BETA, ECHO])
    assert [p.platform for p in facts.ranking] == ["Alpha", "Beta", "Gamma"]
    assert facts.saving_vs_next_paise == 1500
    assert facts.saving_vs_worst_paise == 4000
    assert facts.unpriced == ("Delta: missing milk", "Echo: down")
    alpha = facts.ranking[0]
    assert (alpha.total_paise, alpha.items_paise, alpha.fees_paise) == (12000, 10000, 3000)
    assert alpha.discounts_paise == 1000
    assert [(o.code, o.amount_paise) for o in alpha.applied] == [("SAVE10", 1000)]
    assert build_facts([ALPHA]).saving_vs_next_paise is None


def test_facts_keep_waived_fees_and_skipped_reasons() -> None:
    facts = build_facts([XRAY])
    xray = facts.ranking[0]
    assert xray.total_paise == 10000  # the delivery fee is waived
    assert [(w.kind, w.listed_paise, w.reason) for w in xray.waived_fees] == [
        ("delivery", 3000, "free above \u20b9249")
    ]
    assert [s.code for s in xray.skipped] == ["MIN299", "OLD"]


def test_the_template_states_the_facts_and_passes_its_own_check() -> None:
    full = [ALPHA, BETA, GAMMA, DELTA, ECHO]
    cases = [[ALPHA], [ALPHA, BETA], full, [XRAY, ALPHA], [DELTA, ECHO], []]
    for ranking in cases:
        facts = build_facts(ranking)
        assert verify_explanation(template_explainer(facts), facts) == []
    text = template_explainer(build_facts([ALPHA, BETA, GAMMA, DELTA]))
    assert "Alpha is the cheapest at Rs 120.00" in text
    assert "Offers applied: SAVE10 (-Rs 10.00)" in text
    assert "Beta is next at Rs 135.00, Rs 15.00 more" in text
    assert "Gamma is the most expensive at Rs 160.00, Rs 40.00 more" in text
    assert "Not compared: Delta: missing milk" in text
    assert "Fees waived: delivery Rs 30.00" in template_explainer(build_facts([XRAY]))
    assert "No platform could price" in template_explainer(build_facts([]))
    assert "Delta: missing milk; Echo: down" in template_explainer(build_facts([DELTA, ECHO]))
    assert rupees(15250) == "Rs 152.50"


def test_the_check_rejects_invented_amounts_and_a_missing_winner() -> None:
    facts = build_facts([ALPHA, BETA])
    good = "Alpha is cheapest at Rs 120.00, Rs 15.00 less than Beta."
    assert verify_explanation(good, facts) == []
    invented = verify_explanation("Alpha is cheapest at Rs 119.00.", facts)
    assert invented == ["amount 119.00 is not in the pricing facts"]
    no_winner = verify_explanation("Beta is cheapest at Rs 135.00.", facts)
    assert no_winner == ["does not name the cheapest platform"]
    assert verify_explanation("Alpha used SAVE10 to save Rs 10.00, total Rs 120.00.", facts) == []


def test_numbers_inside_the_engines_own_reasons_are_allowed() -> None:
    facts = build_facts([XRAY])
    text = "Xray costs Rs 100.00; OLD expired on 2026-10-31 and MIN299 needs Rs 299.00."
    assert verify_explanation(text, facts) == []
    assert verify_explanation("Xray costs Rs 100.00 after the Rs 249 threshold.", facts) == []
    assert verify_explanation("Xray costs Rs 100.00 and offers save Rs 77.00.", facts) != []


def graph_result(explainer=None) -> dict:
    parsed = ParsedRequest(
        lines=(BasketLine(name="Lay's Classic Chips", quantity=2, size_label="52 g"),)
    )
    adapters = {
        "Swiggy": fake_adapter(
            "Swiggy",
            [listing("Swiggy", "sw-1", "Lay's Classic Chips", "52 g", 2000)],
            fee_paise=3000,
        ),
        "Zepto": fake_adapter(
            "Zepto", [listing("Zepto", "zp-1", "Lays Classic Chips", "52 g", 2100)], fee_paise=1000
        ),
    }
    extra = {} if explainer is None else {"explainer": explainer}
    graph = build_graph(lambda text: parsed, adapters, HashingEmbedder(), **extra)
    return graph.invoke({"request_text": "chips", "as_of": AS_OF})


def test_the_graph_uses_the_template_by_default() -> None:
    result = graph_result()
    assert result["explanation_source"] == "template"
    assert "Zepto is the cheapest at Rs 52.00" in result["explanation"]
    assert "Swiggy is next at Rs 70.00, Rs 18.00 more" in result["explanation"]
    assert result["warnings"] == []


def test_a_faithful_model_explanation_is_kept() -> None:
    text = "Zepto wins at Rs 52.00, Rs 18.00 cheaper than Swiggy."
    result = graph_result(lambda facts: text)
    assert result["explanation_source"] == "model"
    assert result["explanation"] == text
    assert result["warnings"] == []


def test_an_unfaithful_model_explanation_is_replaced_by_the_template() -> None:
    result = graph_result(lambda facts: "Zepto wins at Rs 49.99.")
    assert result["explanation_source"] == "template"
    assert "Zepto is the cheapest at Rs 52.00" in result["explanation"]
    assert any("explanation replaced" in w and "49.99" in w for w in result["warnings"])


def test_a_failing_explainer_falls_back_to_the_template() -> None:
    def broken(facts):
        raise ExplainerError("model unreachable")

    result = graph_result(broken)
    assert result["explanation_source"] == "template"
    assert "Zepto is the cheapest at Rs 52.00" in result["explanation"]
    assert any("explainer failed" in w and "model unreachable" in w for w in result["warnings"])
