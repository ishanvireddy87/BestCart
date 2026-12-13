"""Score a request parser against hand-labelled shopper requests, field by field.

A request is exact only if its items, bank, first-order flag and memberships are all right.
Names compare by their words and sizes by their value, so "Lays Classic" equals "Lay's Classic"
and "750ml" equals "750 ml". A rate-limit error is retried; any other error counts as a failure.
"""

import time
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import Field

from bestcart.agent.match import words
from bestcart.agent.state import ParsedRequest
from bestcart.matching.attributes import extract_attributes
from bestcart.models import DomainModel

CASES_FILE = Path(__file__).resolve().parents[3] / "data" / "agent" / "parse_cases.jsonl"
RETRY_MARKERS = ("429", "resource_exhausted", "quota", "rate limit")

Parser = Callable[[str], ParsedRequest]


class ExpectedLine(DomainModel):
    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
    size_label: str | None = None


class ParseCase(DomainModel):
    id: str
    text: str = Field(min_length=1)
    lines: tuple[ExpectedLine, ...] = Field(min_length=1)
    bank: str | None = None
    first_order: bool = False
    memberships: frozenset[str] = frozenset()


class CaseScore(DomainModel):
    case_id: str
    lines_ok: bool
    bank_ok: bool
    first_order_ok: bool
    memberships_ok: bool
    error: str | None = None
    parsed: ParsedRequest | None = None

    @property
    def exact(self) -> bool:
        return self.lines_ok and self.bank_ok and self.first_order_ok and self.memberships_ok


class ParseReport(DomainModel):
    cases: int
    exact: int
    lines: int
    bank: int
    first_order: int
    memberships: int
    errors: int
    failures: tuple[CaseScore, ...] = ()


def load_cases(path: Path = CASES_FILE) -> list[ParseCase]:
    text = path.read_text(encoding="utf-8")
    return [ParseCase.model_validate_json(line) for line in text.splitlines() if line.strip()]


def _line_key(name: str, quantity: int, size_label: str | None) -> tuple:
    size = extract_attributes("item", size_label) if size_label else None
    return (words(name), quantity, (size.quantity, size.unit) if size else None)


def score_case(
    case: ParseCase, parsed: ParsedRequest | None, error: str | None = None
) -> CaseScore:
    """Compare one parse with the labelled answer; no parse at all fails every field."""
    if parsed is None:
        return CaseScore(
            case_id=case.id,
            lines_ok=False,
            bank_ok=False,
            first_order_ok=False,
            memberships_ok=False,
            error=error or "no parse",
        )
    wanted = Counter(_line_key(line.name, line.quantity, line.size_label) for line in case.lines)
    got = Counter(_line_key(line.name, line.quantity, line.size_label) for line in parsed.lines)
    return CaseScore(
        case_id=case.id,
        lines_ok=wanted == got,
        bank_ok=parsed.bank == case.bank,
        first_order_ok=parsed.is_first_order == case.first_order,
        memberships_ok=parsed.memberships == case.memberships,
        parsed=parsed,
    )


def run_case(
    case: ParseCase, parser: Parser, *, retries: int, wait: float, sleep: Callable[[float], None]
) -> CaseScore:
    """Parse one request, retrying only when the error looks like a rate limit."""
    attempt = 0
    while True:
        try:
            return score_case(case, parser(case.text))
        except ValueError as exc:
            message = str(exc)
            retryable = any(marker in message.casefold() for marker in RETRY_MARKERS)
            if retryable and attempt < retries:
                attempt += 1
                sleep(wait)
                continue
            return score_case(case, None, error=message)


def evaluate(
    cases: Sequence[ParseCase],
    parser: Parser,
    *,
    pause: float = 0.0,
    retries: int = 2,
    wait: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
    progress: Callable[[int, CaseScore], None] | None = None,
) -> ParseReport:
    scores: list[CaseScore] = []
    for index, case in enumerate(cases):
        if index and pause:
            sleep(pause)
        scores.append(run_case(case, parser, retries=retries, wait=wait, sleep=sleep))
        if progress is not None:
            progress(index, scores[-1])
    return ParseReport(
        cases=len(scores),
        exact=sum(s.exact for s in scores),
        lines=sum(s.lines_ok for s in scores),
        bank=sum(s.bank_ok for s in scores),
        first_order=sum(s.first_order_ok for s in scores),
        memberships=sum(s.memberships_ok for s in scores),
        errors=sum(s.error is not None for s in scores),
        failures=tuple(s for s in scores if not s.exact),
    )
