"""Accounts and sessions. Passwords arrive already hashed; this store never sees a plain one."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, delete, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from bestcart.db.records import Credentials, UserRecord
from bestcart.db.store import _aware, database_url
from bestcart.db.tables import ComparisonRow, ListItemRow, SessionRow, UserRow


def _to_user(row: UserRow) -> UserRecord:
    return UserRecord(
        id=row.id,
        email=row.email,
        display_name=row.display_name,
        theme=row.theme,
        bank=row.bank,
        memberships=tuple(row.memberships),
        first_order=row.first_order,
        created_at=_aware(row.created_at),
    )


class AccountStore:
    def __init__(self, url: str, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        arguments = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=arguments)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        self._now = now

    def is_ready(self) -> bool:
        """True when the migrations that add accounts have been applied."""
        tables = inspect(self.engine)
        return tables.has_table("users") and tables.has_table("sessions")

    def create_user(self, email: str, password_hash: str, display_name: str) -> UserRecord | None:
        """The new account, or None if that email already has one."""
        row = UserRow(
            email=email,
            password_hash=password_hash,
            display_name=display_name,
            theme="system",
            bank=None,
            memberships=[],
            first_order=False,
            created_at=self._now(),
            failed_logins=0,
            locked_until=None,
        )
        try:
            with self._sessions.begin() as session:
                session.add(row)
                session.flush()
                return _to_user(row)
        except IntegrityError:
            return None

    def credentials(self, email: str) -> Credentials | None:
        with self._sessions() as session:
            row = session.scalar(select(UserRow).where(UserRow.email == email))
            if row is None:
                return None
            locked = row.locked_until is not None and _aware(row.locked_until) > self._now()
            return Credentials(user=_to_user(row), password_hash=row.password_hash, locked=locked)

    def record_failed_login(self, user_id: int, max_attempts: int, lock_for: timedelta) -> None:
        with self._sessions.begin() as session:
            row = session.get(UserRow, user_id)
            if row is None:
                return
            row.failed_logins += 1
            if row.failed_logins >= max_attempts:
                row.locked_until = self._now() + lock_for
                row.failed_logins = 0

    def clear_failed_logins(self, user_id: int) -> None:
        with self._sessions.begin() as session:
            row = session.get(UserRow, user_id)
            if row is not None:
                row.failed_logins = 0
                row.locked_until = None

    def create_session(self, user_id: int, token_hash: str, lifetime: timedelta) -> None:
        now = self._now()
        with self._sessions.begin() as session:
            session.add(
                SessionRow(
                    user_id=user_id,
                    token_hash=token_hash,
                    created_at=now,
                    expires_at=now + lifetime,
                )
            )

    def user_for_session(self, token_hash: str) -> UserRecord | None:
        """The signed-in person for a session token hash; an expired session is removed."""
        query = (
            select(SessionRow, UserRow)
            .join(UserRow, UserRow.id == SessionRow.user_id)
            .where(SessionRow.token_hash == token_hash)
        )
        with self._sessions.begin() as session:
            found = session.execute(query).first()
            if found is None:
                return None
            stored, user = found
            if _aware(stored.expires_at) <= self._now():
                session.delete(stored)
                return None
            return _to_user(user)

    def end_session(self, token_hash: str) -> None:
        with self._sessions.begin() as session:
            session.execute(delete(SessionRow).where(SessionRow.token_hash == token_hash))

    def update_settings(
        self,
        user_id: int,
        *,
        display_name: str,
        theme: str,
        bank: str | None,
        memberships: tuple[str, ...],
        first_order: bool,
    ) -> UserRecord | None:
        with self._sessions.begin() as session:
            row = session.get(UserRow, user_id)
            if row is None:
                return None
            row.display_name = display_name
            row.theme = theme
            row.bank = bank
            row.memberships = list(memberships)
            row.first_order = first_order
            return _to_user(row)

    def delete_user(self, user_id: int) -> None:
        """Remove the account, its sessions, its list and every comparison it owns."""
        has_list = inspect(self.engine).has_table(ListItemRow.__tablename__)
        with self._sessions.begin() as session:
            owned = session.scalars(
                select(ComparisonRow).where(ComparisonRow.user_id == user_id)
            ).all()
            for comparison in owned:
                session.delete(comparison)
            session.execute(delete(SessionRow).where(SessionRow.user_id == user_id))
            if has_list:
                session.execute(delete(ListItemRow).where(ListItemRow.user_id == user_id))
            session.execute(delete(UserRow).where(UserRow.id == user_id))


def open_accounts(url: str | None = None) -> AccountStore | None:
    """A store if the accounts migration has been applied, otherwise None (accounts stay off)."""
    store = AccountStore(url or database_url())
    return store if store.is_ready() else None
