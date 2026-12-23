"""Typed data passed between agent nodes. The LLM fills ParsedRequest; code does the rest."""

from datetime import date
from typing import TypedDict

from pydantic import Field

from bestcart.models import DomainModel, Listing
from bestcart.pricing import CostBreakdown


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


class SavedSettings(DomainModel):
    """A signed-in person's saved buyer context. It only fills what a request leaves out."""

    bank: str | None = None
    memberships: frozenset[str] = frozenset()
    first_order: bool = False


class LineMatch(DomainModel):
    """Where one basket line was found: the anchor platform and each platform's equivalent."""

    line: BasketLine
    anchor_platform: str | None = None
    listings: dict[str, Listing | None]
    scores: dict[str, float] = Field(default_factory=dict)
    ambiguous: tuple[str, ...] = ()  # platforms left out because two variants near-tied


class PlatformResult(DomainModel):
    """One platform's outcome: a landed cost, or why it could not be priced."""

    platform: str
    missing: tuple[str, ...] = ()  # basket lines this platform has no matching listing for
    total_paise: int | None = None
    breakdown: CostBreakdown | None = None
    problem: str | None = None  # an adapter error while quoting
    synthetic: bool = True  # False only for a real adapter; unlabeled counts as synthetic

    @property
    def complete(self) -> bool:
        return self.total_paise is not None


class AgentState(TypedDict, total=False):
    """Everything the graph knows. The caller supplies request_text and as_of."""

    request_text: str
    as_of: date
    parsed: ParsedRequest
    saved: SavedSettings  # the person's saved settings, used where the request is silent
    candidates: list[dict[str, list[Listing]]]
    matches: list[LineMatch]
    results: list[PlatformResult]
    ranking: list[PlatformResult]
    explanation: str
    explanation_source: str
    warnings: list[str]
    error: str
    clarifications: int
