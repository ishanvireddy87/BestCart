"""Explaining a ranking: facts from the engine, a deterministic template, and a number check.

A language model may phrase the explanation, but every amount it states must come from the
pricing engine's breakdown. verify_explanation rejects anything else, and the graph then
falls back to the template. The check covers amounts and naming the winner, not every claim.
"""

import re
from collections.abc import Callable, Sequence

from bestcart.agent.state import PlatformResult
from bestcart.models import DomainModel
from bestcart.money import paise_from_text
from bestcart.pricing import CostBreakdown


class AppliedOffer(DomainModel):
    code: str
    amount_paise: int


class WaivedFee(DomainModel):
    kind: str
    listed_paise: int
    reason: str


class SkippedFact(DomainModel):
    code: str
    reason: str


class PlatformFacts(DomainModel):
    """Everything the engine says about one priced platform."""

    platform: str
    total_paise: int
    items_paise: int
    fees_paise: int
    discounts_paise: int
    applied: tuple[AppliedOffer, ...] = ()
    waived_fees: tuple[WaivedFee, ...] = ()
    skipped: tuple[SkippedFact, ...] = ()
    synthetic: bool = True


class ExplanationFacts(DomainModel):
    """The only information an explainer may use."""

    ranking: tuple[PlatformFacts, ...] = ()  # priced platforms, cheapest first
    unpriced: tuple[str, ...] = ()  # "Platform: reason" for platforms that could not be priced
    saving_vs_next_paise: int | None = None
    saving_vs_worst_paise: int | None = None
    data_note: str | None = None  # set when any compared platform is live data


Explainer = Callable[[ExplanationFacts], str]


class ExplainerError(RuntimeError):
    """An explainer could not produce text (for example a model call failed)."""


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def rupees(paise: int) -> str:
    whole, fraction = divmod(abs(paise), 100)
    sign = "-" if paise < 0 else ""
    return f"Rs {sign}{whole}.{fraction:02d}"


def _platform_facts(result: PlatformResult, breakdown: CostBreakdown) -> PlatformFacts:
    return PlatformFacts(
        platform=result.platform,
        synthetic=result.synthetic,
        total_paise=breakdown.total_paise,
        items_paise=breakdown.items_subtotal_paise,
        fees_paise=breakdown.fees_total_paise,
        discounts_paise=breakdown.discounts_total_paise,
        applied=tuple(
            AppliedOffer(code=line.code, amount_paise=line.amount_paise)
            for line in breakdown.discount_lines
        ),
        waived_fees=tuple(
            WaivedFee(kind=fee.kind.value, listed_paise=fee.listed_paise, reason=fee.waived_reason)
            for fee in breakdown.fee_lines
            if fee.waived_reason is not None
        ),
        skipped=tuple(
            SkippedFact(code=offer.code, reason=offer.reason) for offer in breakdown.skipped_offers
        ),
    )


def data_note(platforms: Sequence[PlatformFacts]) -> str | None:
    """Which compared platforms are live and which are synthetic; None if all are synthetic."""
    live = sorted(p.platform for p in platforms if not p.synthetic)
    if not live:
        return None
    fixtures = sorted(p.platform for p in platforms if p.synthetic)
    if not fixtures:
        return "Data: live for all compared platforms."
    return f"Data: live for {', '.join(live)}; synthetic fixtures for {', '.join(fixtures)}."


def build_facts(ranking: Sequence[PlatformResult]) -> ExplanationFacts:
    """Facts for an explanation, from the engine's breakdowns only."""
    priced = sorted(
        (_platform_facts(r, r.breakdown) for r in ranking if r.breakdown is not None),
        key=lambda facts: (facts.total_paise, facts.platform),
    )
    unpriced = tuple(
        f"{r.platform}: {r.problem or 'missing ' + ', '.join(r.missing)}"
        for r in ranking
        if r.breakdown is None
    )
    saving_next = priced[1].total_paise - priced[0].total_paise if len(priced) > 1 else None
    saving_worst = priced[-1].total_paise - priced[0].total_paise if len(priced) > 1 else None
    return ExplanationFacts(
        ranking=tuple(priced),
        unpriced=unpriced,
        saving_vs_next_paise=saving_next,
        saving_vs_worst_paise=saving_worst,
        data_note=data_note(priced),
    )


def template_explainer(facts: ExplanationFacts) -> str:
    """A deterministic explanation; every number in it comes straight from the facts."""
    if not facts.ranking:
        reasons = "; ".join(facts.unpriced) or "no platform returned a quote"
        return f"No platform could price the whole basket ({reasons})."
    best = facts.ranking[0]
    parts = [
        f"{best.platform} is the cheapest at {rupees(best.total_paise)}: "
        f"items {rupees(best.items_paise)} + fees {rupees(best.fees_paise)} "
        f"- offers {rupees(best.discounts_paise)}."
    ]
    if best.applied:
        offers = ", ".join(f"{o.code} (-{rupees(o.amount_paise)})" for o in best.applied)
        parts.append(f"Offers applied: {offers}.")
    if best.waived_fees:
        waived = ", ".join(
            f"{w.kind} {rupees(w.listed_paise)} ({w.reason})" for w in best.waived_fees
        )
        parts.append(f"Fees waived: {waived}.")
    if len(facts.ranking) > 1 and facts.saving_vs_next_paise is not None:
        runner = facts.ranking[1]
        parts.append(
            f"{runner.platform} is next at {rupees(runner.total_paise)}, "
            f"{rupees(facts.saving_vs_next_paise)} more."
        )
    if len(facts.ranking) > 2 and facts.saving_vs_worst_paise is not None:
        worst = facts.ranking[-1]
        parts.append(
            f"{worst.platform} is the most expensive at {rupees(worst.total_paise)}, "
            f"{rupees(facts.saving_vs_worst_paise)} more."
        )
    if facts.unpriced:
        parts.append("Not compared: " + "; ".join(facts.unpriced) + ".")
    if facts.data_note:
        parts.append(facts.data_note)
    return " ".join(parts)


def _paise(token: str) -> int:
    return paise_from_text(token)


def _numbers_in(text: str) -> set[int]:
    return {_paise(token) for token in _NUMBER.findall(text)}


def allowed_numbers(facts: ExplanationFacts) -> set[int]:
    """Every number (in paise, or raw digits scaled the same way) an explanation may state."""
    allowed: set[int] = set()
    for platform in facts.ranking:
        allowed |= {
            platform.total_paise,
            platform.items_paise,
            platform.fees_paise,
            platform.discounts_paise,
        }
        allowed |= {offer.amount_paise for offer in platform.applied}
        for fee in platform.waived_fees:
            allowed |= {fee.listed_paise} | _numbers_in(fee.reason)
        for skipped in platform.skipped:
            allowed |= _numbers_in(skipped.reason)
    for value in (facts.saving_vs_next_paise, facts.saving_vs_worst_paise):
        if value is not None:
            allowed.add(value)
    for note in facts.unpriced:
        allowed |= _numbers_in(note)
    return allowed


def verify_explanation(text: str, facts: ExplanationFacts) -> list[str]:
    """Problems with an explanation: amounts not in the facts, or the winner not named."""
    codes = {o.code for p in facts.ranking for o in p.applied}
    codes |= {s.code for p in facts.ranking for s in p.skipped}
    cleaned = text
    for code in sorted(codes, key=len, reverse=True):
        cleaned = cleaned.replace(code, " ")
    allowed = allowed_numbers(facts)
    problems = [
        f"amount {token} is not in the pricing facts"
        for token in dict.fromkeys(_NUMBER.findall(cleaned))
        if _paise(token) not in allowed
    ]
    if facts.ranking and facts.ranking[0].platform not in text:
        problems.append("does not name the cheapest platform")
    live = any(not p.synthetic for p in facts.ranking)
    fixtures = any(p.synthetic for p in facts.ranking)
    if live and fixtures and "synthetic" not in text.casefold():
        problems.append("does not say that some platforms use synthetic data")
    return problems
