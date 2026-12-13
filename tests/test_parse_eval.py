"""Tests for parse scoring and for the labelled request file itself."""

import re

import pytest

from bestcart.agent.match import words
from bestcart.agent.parse_eval import evaluate, load_cases, run_case, score_case
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.offers.extract import BANK_ALIASES

CASES = load_cases()
FIRST = CASES[0]
PLATFORM_NAMES = ("swiggy", "zomato", "zepto", "instamart", "toing")


def perfect(case) -> ParsedRequest:
    return ParsedRequest(
        lines=tuple(
            BasketLine(name=line.name, quantity=line.quantity, size_label=line.size_label)
            for line in case.lines
        ),
        bank=case.bank,
        is_first_order=case.first_order,
        memberships=case.memberships,
    )


def test_the_labelled_file_is_well_formed_and_consistent_with_its_text() -> None:
    assert len(CASES) == 40
    assert len({case.id for case in CASES}) == 40
    for case in CASES:
        text = case.text.casefold()
        for line in case.lines:
            assert words(line.name) <= words(case.text), (case.id, line.name)
            for digits in re.findall(r"\d+(?:\.\d+)?", line.size_label or ""):
                assert digits in text, (case.id, line.size_label)
        for platform in case.memberships:
            assert platform in PLATFORM_NAMES
            assert platform in text, (case.id, platform)
        if case.bank is not None:
            names = BANK_ALIASES[case.bank]
            assert case.bank in text or any(name.casefold() in text for name in names), case.id


def test_a_perfect_parser_scores_everything() -> None:
    by_text = {case.text: case for case in CASES}
    report = evaluate(CASES, lambda text: perfect(by_text[text]))
    assert (report.cases, report.exact, report.errors) == (40, 40, 0)
    assert report.failures == ()


def test_order_wording_and_size_spelling_do_not_matter() -> None:
    good = perfect(FIRST)
    reordered = good.model_copy(update={"lines": tuple(reversed(good.lines))})
    assert score_case(FIRST, reordered).exact
    reworded = (
        BasketLine(name="Lays Classic", quantity=2),
        BasketLine(name="coca cola", quantity=1, size_label="750ml"),
    )
    assert score_case(FIRST, good.model_copy(update={"lines": reworded})).exact


def test_each_field_is_scored_on_its_own() -> None:
    good = perfect(FIRST)
    wrong_bank = score_case(FIRST, good.model_copy(update={"bank": "sbi"}))
    assert (wrong_bank.bank_ok, wrong_bank.lines_ok, wrong_bank.exact) == (False, True, False)
    wrong_first = score_case(FIRST, good.model_copy(update={"is_first_order": False}))
    assert (wrong_first.first_order_ok, wrong_first.bank_ok) == (False, True)
    wrong_members = score_case(FIRST, good.model_copy(update={"memberships": frozenset()}))
    assert (wrong_members.memberships_ok, wrong_members.bank_ok) == (False, True)
    wrong_qty = (BasketLine(name="Lay's Classic", quantity=3), good.lines[1])
    assert not score_case(FIRST, good.model_copy(update={"lines": wrong_qty})).lines_ok
    extra = (*good.lines, BasketLine(name="Maggi Masala Noodles"))
    assert not score_case(FIRST, good.model_copy(update={"lines": extra})).lines_ok


def test_a_failed_call_counts_against_every_field_and_is_recorded() -> None:
    def broken(text: str) -> ParsedRequest:
        raise ValueError("no items found")

    report = evaluate(CASES[:3], broken)
    assert (report.exact, report.errors, len(report.failures)) == (0, 3, 3)
    assert report.failures[0].error == "no items found"
    assert report.failures[0].parsed is None


def test_rate_limit_errors_are_retried_and_other_errors_are_not() -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    def flaky(text: str) -> ParsedRequest:
        calls.append(text)
        if len(calls) < 3:
            raise ValueError("model call failed: 429 RESOURCE_EXHAUSTED")
        return perfect(FIRST)

    score = run_case(FIRST, flaky, retries=2, wait=9.0, sleep=sleeps.append)
    assert score.exact and sleeps == [9.0, 9.0]

    sleeps.clear()

    def always_limited(text: str) -> ParsedRequest:
        raise ValueError("quota exceeded")

    gave_up = run_case(FIRST, always_limited, retries=1, wait=5.0, sleep=sleeps.append)
    assert gave_up.error == "quota exceeded" and sleeps == [5.0]

    sleeps.clear()

    def bad_request(text: str) -> ParsedRequest:
        raise ValueError("400 bad request")

    run_case(FIRST, bad_request, retries=2, wait=5.0, sleep=sleeps.append)
    assert sleeps == []


def test_the_pause_goes_between_requests_not_before_the_first() -> None:
    sleeps: list[float] = []
    by_text = {case.text: case for case in CASES}
    evaluate(CASES[:3], lambda text: perfect(by_text[text]), pause=5.0, sleep=sleeps.append)
    assert sleeps == [5.0, 5.0]


def test_the_report_names_the_failing_cases() -> None:
    by_text = {case.text: case for case in CASES[:2]}

    def second_wrong(text: str) -> ParsedRequest:
        good = perfect(by_text[text])
        return good.model_copy(update={"bank": "sbi"}) if good.bank is None else good

    report = evaluate(CASES[:2], second_wrong)
    assert report.exact == 1 and [f.case_id for f in report.failures] == [CASES[1].id]


@pytest.mark.parametrize("case", CASES[:2])
def test_the_first_cases_are_the_documented_examples(case) -> None:
    assert case.id in {"p01", "p02"}


def test_progress_is_reported_after_each_case() -> None:
    seen: list[tuple[int, str]] = []
    by_text = {case.text: case for case in CASES}
    evaluate(
        CASES[:3],
        lambda text: perfect(by_text[text]),
        progress=lambda index, score: seen.append((index, score.case_id)),
    )
    assert seen == [(0, "p01"), (1, "p02"), (2, "p03")]
