"""Tests for pricing and ranking: hand-computed totals, eligibility, completeness."""

from datetime import date

from agent_fakes import fake_adapter, listing
from bestcart.adapters.base import PlatformAdapter
from bestcart.agent.graph import build_graph
from bestcart.agent.rank import cart_for_request, order_lines, rank_results
from bestcart.agent.state import BasketLine, LineMatch, ParsedRequest, PlatformResult
from bestcart.matching.embed import HashingEmbedder
from bestcart.models import Offer

AS_OF = date(2026, 12, 9)
HDFC_25 = Offer(code="HDFC25", kind="bank", bank="hdfc", flat_paise=2500)
CHIPS = BasketLine(name="Lay's Classic Chips", quantity=2, size_label="52 g")
KURKURE = BasketLine(name="Kurkure Masala Munch", size_label="90 g")


def platforms(**zepto_kwargs) -> dict[str, PlatformAdapter]:
    swiggy_chips = listing("Swiggy", "sw-1", "Lay's Classic Chips", "52 g", 2000)
    zepto_chips = listing("Zepto", "zp-1", "Lays Classic Chips", "52 g", 2100)
    zomato_other = listing("Zomato", "zm-1", "Kurkure Masala Munch", "90 g", 3000)
    return {
        "Swiggy": fake_adapter("Swiggy", [swiggy_chips], fee_paise=3000, offers=[HDFC_25]),
        "Zepto": fake_adapter("Zepto", [zepto_chips], fee_paise=1000, **zepto_kwargs),
        "Zomato": fake_adapter("Zomato", [zomato_other], fee_paise=500),
    }


def run(adapters: dict[str, PlatformAdapter], lines=(CHIPS,), bank=None) -> dict:
    parsed = ParsedRequest(lines=tuple(lines), bank=bank)
    graph = build_graph(lambda text: parsed, adapters, HashingEmbedder())
    return graph.invoke({"request_text": "chips", "as_of": AS_OF})


def test_the_cheapest_complete_platform_ranks_first_and_partial_ones_last() -> None:
    ranking = run(platforms())["ranking"]
    assert [r.platform for r in ranking] == ["Zepto", "Swiggy", "Zomato"]
    assert [r.total_paise for r in ranking] == [5200, 7000, None]  # 2*2100+1000, 2*2000+3000
    assert ranking[0].breakdown.total_paise == 5200
    assert ranking[0].complete
    assert ranking[2].missing == ("Lay's Classic Chips",)
    assert not ranking[2].complete


def test_a_bank_offer_changes_the_ranking_only_for_an_eligible_shopper() -> None:
    without_card = run(platforms())["ranking"]
    assert without_card[0].platform == "Zepto"
    assert next(r for r in without_card if r.platform == "Swiggy").total_paise == 7000
    for bank in ("hdfc", " HDFC "):
        with_card = run(platforms(), bank=bank)["ranking"]
        assert [r.platform for r in with_card][:2] == ["Swiggy", "Zepto"]
        assert with_card[0].total_paise == 4500  # 7000 - 2500
        assert with_card[1].total_paise == 5200
    other_card = run(platforms(), bank="icici")["ranking"]
    assert other_card[0].platform == "Zepto"


def test_when_no_platform_has_the_whole_basket_nothing_is_priced() -> None:
    result = run(platforms(), lines=(CHIPS, KURKURE))
    ranking = result["ranking"]
    assert [r.platform for r in ranking] == ["Swiggy", "Zepto", "Zomato"]
    assert all(not r.complete for r in ranking)
    assert ranking[0].missing == ("Kurkure Masala Munch",)
    assert ranking[2].missing == ("Lay's Classic Chips",)


def test_a_quote_failure_is_recorded_and_that_platform_ranks_after_priced_ones() -> None:
    result = run(platforms(fail_quote=True))
    ranking = result["ranking"]
    assert [r.platform for r in ranking] == ["Swiggy", "Zepto", "Zomato"]
    zepto = ranking[1]
    assert zepto.problem == "quote service down"
    assert zepto.total_paise is None
    assert "Zepto: quote service down" in result["warnings"]


def test_the_cart_normalises_bank_and_memberships() -> None:
    parsed = ParsedRequest(
        lines=(CHIPS,),
        bank=" HDFC ",
        is_first_order=True,
        memberships=frozenset({" Swiggy ", "ZEPTO"}),
    )
    cart = cart_for_request(parsed, AS_OF)
    assert cart.bank == "hdfc"
    assert cart.memberships == frozenset({"swiggy", "zepto"})
    assert cart.is_first_order
    assert cart.as_of == AS_OF
    assert cart_for_request(ParsedRequest(lines=(CHIPS,)), AS_OF).bank is None


def test_order_lines_use_the_matched_listing_ids_and_report_missing_lines() -> None:
    match = LineMatch(
        line=BasketLine(name="chips", quantity=3),
        listings={"P": listing("P", "p-1", "chips", "52 g"), "Q": None},
    )
    lines, missing = order_lines([match], "P")
    assert [(line.listing_id, line.quantity) for line in lines] == [("p-1", 3)]
    assert missing == []
    assert order_lines([match], "Q") == ([], ["chips"])


def test_ranking_orders_by_total_then_name_with_unpriced_platforms_last() -> None:
    results = [
        PlatformResult(platform="B", total_paise=100),
        PlatformResult(platform="A", total_paise=100),
        PlatformResult(platform="C", total_paise=50),
        PlatformResult(platform="E", problem="down"),
        PlatformResult(platform="D", missing=("x",)),
    ]
    assert [r.platform for r in rank_results(results)] == ["C", "A", "B", "D", "E"]
