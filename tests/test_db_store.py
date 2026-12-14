"""The history store and its migration, against a throwaway SQLite file."""

from datetime import UTC, date, datetime

import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from bestcart.db.records import ComparisonRecord, PlatformRecord
from bestcart.db.store import DEFAULT_URL, HistoryStore, database_url, open_history
from bestcart.db.tables import Base
from db_helpers import alembic_config, migrate, sqlite_url

MOMENT = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def sample(text: str = "ice cream") -> ComparisonRecord:
    return ComparisonRecord(
        request_text=text,
        as_of=date(2026, 12, 9),
        explanation="B is cheapest.",
        explanation_source="template",
        warnings=("one", "two"),
        platforms=(
            PlatformRecord(
                platform="B",
                synthetic=True,
                complete=True,
                total_paise=21000,
                items_subtotal_paise=21000,
                fees_total_paise=0,
                discounts_total_paise=0,
            ),
            PlatformRecord(
                platform="C",
                synthetic=False,
                complete=False,
                missing=("Maggi",),
                problem="quote service down",
            ),
        ),
    )


def test_the_migration_creates_both_tables(tmp_path) -> None:
    store = HistoryStore(migrate(tmp_path))
    assert set(sa.inspect(store.engine).get_table_names()) >= {
        "comparisons",
        "comparison_platforms",
    }
    assert store.is_ready()


def test_the_tables_match_the_migration(tmp_path) -> None:
    store = HistoryStore(migrate(tmp_path))
    with store.engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": False})
        assert compare_metadata(context, Base.metadata) == []


def test_the_migration_can_be_reversed(tmp_path) -> None:
    url = migrate(tmp_path)
    command.downgrade(alembic_config(url), "base")
    assert not HistoryStore(url).is_ready()


def test_money_columns_are_integers(tmp_path) -> None:
    store = HistoryStore(migrate(tmp_path))
    columns = sa.inspect(store.engine).get_columns("comparison_platforms")
    money = [c for c in columns if c["name"].endswith("_paise")]
    assert len(money) == 4
    assert all(isinstance(c["type"], sa.Integer) for c in money)


def test_a_saved_comparison_round_trips(tmp_path) -> None:
    store = HistoryStore(migrate(tmp_path), now=lambda: MOMENT)
    assert store.save(sample()) == 1
    got = store.get(1)
    assert got is not None
    assert got.id == 1
    assert got.created_at == MOMENT
    assert got.warnings == ("one", "two")
    assert got.platforms == sample().platforms


def test_recent_is_newest_first_and_limited(tmp_path) -> None:
    store = HistoryStore(migrate(tmp_path))
    for name in ("first", "second", "third"):
        store.save(sample(name))
    assert [r.request_text for r in store.recent(2)] == ["third", "second"]


def test_a_missing_comparison_is_none(tmp_path) -> None:
    assert HistoryStore(migrate(tmp_path)).get(99) is None


def test_open_history_needs_a_migrated_database(tmp_path) -> None:
    assert open_history(sqlite_url(tmp_path, "empty.db")) is None
    assert open_history(migrate(tmp_path)) is not None


def test_database_url_comes_from_the_environment() -> None:
    assert database_url({}) == DEFAULT_URL
    assert database_url({"BESTCART_DATABASE_URL": "sqlite:///other.db"}) == "sqlite:///other.db"
