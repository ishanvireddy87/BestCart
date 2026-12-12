"""A ranking that mixes live and synthetic platforms must say so."""

from bestcart.agent.explain import build_facts, template_explainer, verify_explanation
from bestcart.agent.state import PlatformResult
from bestcart.pricing import CostBreakdown

NOTE = "Data: live for Alpha; synthetic fixtures for Beta."


def result(name: str, items_paise: int, *, synthetic: bool) -> PlatformResult:
    breakdown = CostBreakdown(platform=name, items_subtotal_paise=items_paise)
    return PlatformResult(
        platform=name, total_paise=items_paise, breakdown=breakdown, synthetic=synthetic
    )


def test_an_all_synthetic_ranking_has_no_note_and_needs_no_mention() -> None:
    facts = build_facts(
        [result("Alpha", 10000, synthetic=True), result("Beta", 11000, synthetic=True)]
    )
    assert facts.data_note is None
    text = template_explainer(facts)
    assert "Data:" not in text
    assert verify_explanation(text, facts) == []


def test_a_mixed_ranking_carries_the_note_in_the_template() -> None:
    facts = build_facts(
        [result("Beta", 11000, synthetic=True), result("Alpha", 10000, synthetic=False)]
    )
    assert facts.data_note == NOTE
    assert template_explainer(facts).endswith(NOTE)
    assert verify_explanation(template_explainer(facts), facts) == []


def test_a_model_explanation_that_hides_the_mix_is_rejected() -> None:
    facts = build_facts(
        [result("Alpha", 10000, synthetic=False), result("Beta", 11000, synthetic=True)]
    )
    silent = "Alpha is cheapest at Rs 100.00, Rs 10.00 less than Beta."
    honest = silent + " Beta is synthetic."
    assert "synthetic data" in " ".join(verify_explanation(silent, facts))
    assert verify_explanation(honest, facts) == []


def test_an_all_live_ranking_says_so_and_needs_no_fixture_mention() -> None:
    facts = build_facts(
        [result("Alpha", 10000, synthetic=False), result("Beta", 11000, synthetic=False)]
    )
    assert facts.data_note == "Data: live for all compared platforms."
    plain = "Alpha is cheapest at Rs 100.00, Rs 10.00 less than Beta."
    assert verify_explanation(plain, facts) == []
