"""A small store for finished comparisons. Set BESTCART_DATABASE_URL to choose the database."""

import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import selectinload, sessionmaker

from bestcart.db.records import ComparisonRecord, PlatformRecord
from bestcart.db.tables import ComparisonRow, PlatformRow

DATABASE_URL_VAR = "BESTCART_DATABASE_URL"
DEFAULT_URL = "sqlite:///bestcart.db"


def database_url(env: Mapping[str, str] | None = None) -> str:
    source = os.environ if env is None else env
    return source.get(DATABASE_URL_VAR) or DEFAULT_URL


def _aware(moment: datetime) -> datetime:
    """SQLite drops the time zone; everything is stored in UTC, so put it back."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _to_record(row: ComparisonRow) -> ComparisonRecord:
    return ComparisonRecord(
        id=row.id,
        created_at=_aware(row.created_at),
        request_text=row.request_text,
        as_of=row.as_of,
        explanation=row.explanation,
        explanation_source=row.explanation_source,
        warnings=tuple(row.warnings),
        platforms=tuple(
            PlatformRecord(
                platform=p.platform,
                synthetic=p.synthetic,
                complete=p.complete,
                total_paise=p.total_paise,
                items_subtotal_paise=p.items_subtotal_paise,
                fees_total_paise=p.fees_total_paise,
                discounts_total_paise=p.discounts_total_paise,
                missing=tuple(p.missing),
                problem=p.problem,
            )
            for p in row.platforms
        ),
    )


class HistoryStore:
    def __init__(self, url: str, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        arguments = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=arguments)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        self._now = now

    def is_ready(self) -> bool:
        """True when the migrations have been applied."""
        tables = inspect(self.engine)
        return tables.has_table("comparisons") and tables.has_table("comparison_platforms")

    def save(self, record: ComparisonRecord, user_id: int | None = None) -> int:
        """Keep a finished comparison, for one person when user_id is given."""
        row = ComparisonRow(
            user_id=user_id,
            created_at=self._now(),
            request_text=record.request_text,
            as_of=record.as_of,
            explanation=record.explanation,
            explanation_source=record.explanation_source,
            warnings=list(record.warnings),
            platforms=[
                PlatformRow(
                    position=position,
                    platform=p.platform,
                    synthetic=p.synthetic,
                    complete=p.complete,
                    total_paise=p.total_paise,
                    items_subtotal_paise=p.items_subtotal_paise,
                    fees_total_paise=p.fees_total_paise,
                    discounts_total_paise=p.discounts_total_paise,
                    missing=list(p.missing),
                    problem=p.problem,
                )
                for position, p in enumerate(record.platforms)
            ],
        )
        with self._sessions.begin() as session:
            session.add(row)
            session.flush()
            return row.id

    def recent(self, limit: int, user_id: int | None = None) -> list[ComparisonRecord]:
        """Newest first. With a user_id, only that person's; None means everyone's."""
        query = (
            select(ComparisonRow)
            .options(selectinload(ComparisonRow.platforms))
            .order_by(ComparisonRow.id.desc())
            .limit(limit)
        )
        if user_id is not None:
            query = query.where(ComparisonRow.user_id == user_id)
        with self._sessions() as session:
            return [_to_record(row) for row in session.scalars(query).all()]

    def get(self, comparison_id: int, user_id: int | None = None) -> ComparisonRecord | None:
        """One comparison; with a user_id, only if it belongs to that person."""
        with self._sessions() as session:
            row = session.get(
                ComparisonRow, comparison_id, options=[selectinload(ComparisonRow.platforms)]
            )
            if row is None or (user_id is not None and row.user_id != user_id):
                return None
            return _to_record(row)


def open_history(url: str | None = None) -> HistoryStore | None:
    """A store if the database has been migrated, otherwise None (history stays off)."""
    store = HistoryStore(url or database_url())
    return store if store.is_ready() else None
