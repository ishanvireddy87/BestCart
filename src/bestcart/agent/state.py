"""Typed data passed between agent nodes. The LLM fills ParsedRequest; code does the rest."""

from datetime import date
from typing import TypedDict

from pydantic import Field

from bestcart.models import DomainModel, Listing


class BasketLine(DomainModel):
    """One thing the shopper wants: a product name, how many, and an optional size."""

    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1)
    size_label: str | None = None


class ParsedRequest(DomainModel):
    """A shopper's sentence as structure: what they want and what offers they can use."""

    lines: tuple[BasketLine, ...] = Field(min_length=1)
    bank: str | None = None
    is_first_order: bool = False
    memberships: frozenset[str] = frozenset()


class LineMatch(DomainModel):
    """Where one basket line was found: the anchor platform and each platform's equivalent."""

    line: BasketLine
    anchor_platform: str | None = None
    listings: dict[str, Listing | None]
    scores: dict[str, float] = Field(default_factory=dict)


class AgentState(TypedDict, total=False):
    """Everything the graph knows. The caller supplies request_text and as_of."""

    request_text: str
    as_of: date
    parsed: ParsedRequest
    candidates: list[dict[str, list[Listing]]]
    matches: list[LineMatch]
    warnings: list[str]
    error: str
