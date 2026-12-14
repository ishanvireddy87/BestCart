"""Plain records the history store reads and writes, independent of the SQL tables."""

from datetime import date, datetime

from bestcart.models import DomainModel


class PlatformRecord(DomainModel):
    platform: str
    synthetic: bool
    complete: bool
    total_paise: int | None = None
    items_subtotal_paise: int | None = None
    fees_total_paise: int | None = None
    discounts_total_paise: int | None = None
    missing: tuple[str, ...] = ()
    problem: str | None = None


class ComparisonRecord(DomainModel):
    id: int | None = None
    created_at: datetime | None = None
    request_text: str
    as_of: date
    explanation: str | None = None
    explanation_source: str | None = None
    warnings: tuple[str, ...] = ()
    platforms: tuple[PlatformRecord, ...] = ()
