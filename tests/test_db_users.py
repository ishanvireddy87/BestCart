"""Accounts, sessions and per-person history in the database layer."""

from datetime import UTC, date, datetime, timedelta

from alembic import command
from sqlalchemy import create_engine, inspect, text

from bestcart.db.records import ComparisonRecord, PlatformRecord
from bestcart.db.store import HistoryStore
from bestcart.db.users import AccountStore, open_accounts
from db_helpers import alembic_config, migrate, sqlite_url

LOCK = timedelta(minutes=15)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: int) -> None:
        self.now += timedelta(**kwargs)


def make_store(tmp_path) -> tuple[AccountStore, Clock, str]:
    clock = Clock()
    url = migrate(tmp_path)
    return AccountStore(url, now=clock), clock, url


def record(name: str) -> ComparisonRecord:
    platform = PlatformRecord(platform="A", synthetic=True, complete=True, total_paise=100)
    return ComparisonRecord(request_text=name, as_of=date(2026, 12, 21), platforms=(platform,))


def test_a_new_account_has_default_settings_and_can_be_read_back(tmp_path) -> None:
    store, _, _ = make_store(tmp_path)
    user = store.create_user("a@example.com", "hash-1", "Asha")
    assert user is not None
    assert (user.email, user.display_name, user.theme) == ("a@example.com", "Asha", "system")
    assert (user.bank, user.memberships, user.first_order) == (None, (), False)
    found = store.credentials("a@example.com")
    assert found is not None
    assert found.password_hash == "hash-1"
    assert not found.locked
    assert store.credentials("nobody@example.com") is None


def test_an_email_can_only_have_one_account(tmp_path) -> None:
    store, _, _ = make_store(tmp_path)
    assert store.create_user("a@example.com", "h", "") is not None
    assert store.create_user("a@example.com", "h2", "") is None


def test_repeated_failures_lock_the_account_until_the_time_passes(tmp_path) -> None:
    store, clock, _ = make_store(tmp_path)
    user = store.create_user("a@example.com", "h", "")
    assert user is not None
    for _ in range(4):
        store.record_failed_login(user.id, 5, LOCK)
    assert not store.credentials("a@example.com").locked
    store.record_failed_login(user.id, 5, LOCK)
    assert store.credentials("a@example.com").locked
    clock.advance(minutes=16)
    assert not store.credentials("a@example.com").locked


def test_a_good_sign_in_clears_the_failure_count(tmp_path) -> None:
    store, _, _ = make_store(tmp_path)
    user = store.create_user("a@example.com", "h", "")
    assert user is not None
    for _ in range(4):
        store.record_failed_login(user.id, 5, LOCK)
    store.clear_failed_logins(user.id)
    for _ in range(4):
        store.record_failed_login(user.id, 5, LOCK)
    assert not store.credentials("a@example.com").locked


def test_unknown_ids_are_ignored_quietly(tmp_path) -> None:
    store, _, _ = make_store(tmp_path)
    store.record_failed_login(999, 5, LOCK)
    store.clear_failed_logins(999)
    assert (
        store.update_settings(
            999, display_name="", theme="dark", bank=None, memberships=(), first_order=False
        )
        is None
    )


def test_sessions_find_their_owner_expire_and_can_be_ended(tmp_path) -> None:
    store, clock, _ = make_store(tmp_path)
    user = store.create_user("a@example.com", "h", "")
    assert user is not None
    store.create_session(user.id, "digest-1", timedelta(days=14))
    store.create_session(user.id, "digest-2", timedelta(days=1))
    found = store.user_for_session("digest-1")
    assert found is not None and found.id == user.id
    assert store.user_for_session("unknown") is None
    store.end_session("digest-1")
    assert store.user_for_session("digest-1") is None
    clock.advance(days=2)
    assert store.user_for_session("digest-2") is None
    assert store.user_for_session("digest-2") is None


def test_settings_are_saved(tmp_path) -> None:
    store, _, _ = make_store(tmp_path)
    user = store.create_user("a@example.com", "h", "")
    assert user is not None
    updated = store.update_settings(
        user.id,
        display_name="Asha K",
        theme="dark",
        bank="hdfc",
        memberships=("swiggy", "zepto"),
        first_order=True,
    )
    assert updated is not None
    assert (updated.display_name, updated.theme, updated.bank) == ("Asha K", "dark", "hdfc")
    assert (updated.memberships, updated.first_order) == (("swiggy", "zepto"), True)


def test_history_can_be_limited_to_one_person(tmp_path) -> None:
    _, _, url = make_store(tmp_path)
    history = HistoryStore(url)
    mine = history.save(record("mine"), user_id=1)
    theirs = history.save(record("theirs"), user_id=2)
    assert [r.request_text for r in history.recent(10)] == ["theirs", "mine"]
    assert [r.request_text for r in history.recent(10, user_id=1)] == ["mine"]
    assert history.get(mine, user_id=1) is not None
    assert history.get(mine, user_id=2) is None
    assert history.get(theirs) is not None
    assert history.get(999, user_id=1) is None


def test_deleting_an_account_removes_its_sessions_and_comparisons_only(tmp_path) -> None:
    store, _, url = make_store(tmp_path)
    history = HistoryStore(url)
    leaving = store.create_user("a@example.com", "h", "")
    staying = store.create_user("b@example.com", "h", "")
    assert leaving is not None and staying is not None
    store.create_session(leaving.id, "digest-a", timedelta(days=1))
    history.save(record("gone"), user_id=leaving.id)
    history.save(record("kept"), user_id=staying.id)
    store.delete_user(leaving.id)
    assert store.credentials("a@example.com") is None
    assert store.user_for_session("digest-a") is None
    assert [r.request_text for r in history.recent(10)] == ["kept"]
    assert store.credentials("b@example.com") is not None


def test_open_accounts_is_none_until_the_database_is_migrated(tmp_path) -> None:
    assert open_accounts(sqlite_url(tmp_path, "empty.db")) is None
    assert isinstance(open_accounts(migrate(tmp_path)), AccountStore)


def test_the_migration_keeps_old_comparisons_and_gives_them_no_owner(tmp_path) -> None:
    url = sqlite_url(tmp_path)
    config = alembic_config(url)
    command.upgrade(config, "0001")
    with create_engine(url).begin() as connection:
        connection.execute(
            text(
                "INSERT INTO comparisons (created_at, request_text, as_of, warnings) "
                "VALUES ('2026-12-01 00:00:00', 'old', '2026-12-01', '[]')"
            )
        )
    command.upgrade(config, "head")
    history = HistoryStore(url)
    assert [r.request_text for r in history.recent(10)] == ["old"]
    assert history.recent(10, user_id=1) == []


def test_the_migration_can_be_undone(tmp_path) -> None:
    url = migrate(tmp_path)
    command.downgrade(alembic_config(url), "0001")
    tables = inspect(create_engine(url))
    assert not tables.has_table("users")
    assert not tables.has_table("sessions")
    assert "user_id" not in [column["name"] for column in tables.get_columns("comparisons")]
