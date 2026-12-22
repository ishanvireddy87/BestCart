"""A person's saved list: what they want, on which app, at the price when it was added."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import sessionmaker

from bestcart.db.records import ListItemRecord
from bestcart.db.store import _aware, database_url
from bestcart.db.tables import ListItemRow

MAX_QUANTITY = 20
MAX_ITEMS = 50


class ListFull(Exception):
    """The list already holds as many items as it may."""


class Target(NamedTuple):
    """The app listing an item is moved to."""

    platform: str
    listing_id: str
    price_paise: int


def _to_record(row: ListItemRow) -> ListItemRecord:
    return ListItemRecord(
        id=row.id,
        product_id=row.product_id,
        name=row.name,
        size_label=row.size_label,
        platform=row.platform,
        listing_id=row.listing_id,
        price_paise=row.price_paise,
        quantity=row.quantity,
        created_at=_aware(row.created_at),
    )


class ListStore:
    def __init__(self, url: str, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        arguments = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=arguments)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        self._now = now

    def is_ready(self) -> bool:
        """True when the migration that adds the list has been applied."""
        return inspect(self.engine).has_table(ListItemRow.__tablename__)

    def items(self, user_id: int) -> list[ListItemRecord]:
        """The person's items, oldest first."""
        query = select(ListItemRow).where(ListItemRow.user_id == user_id).order_by(ListItemRow.id)
        with self._sessions() as session:
            return [_to_record(row) for row in session.scalars(query).all()]

    def get(self, user_id: int, item_id: int) -> ListItemRecord | None:
        with self._sessions() as session:
            row = session.get(ListItemRow, item_id)
            if row is None or row.user_id != user_id:
                return None
            return _to_record(row)

    def add(
        self,
        user_id: int,
        *,
        product_id: str,
        name: str,
        size_label: str,
        platform: str,
        listing_id: str,
        price_paise: int,
        quantity: int,
    ) -> ListItemRecord:
        """Add a product. One already on the list is merged: more of it, on the newest app."""
        with self._sessions.begin() as session:
            row = session.scalar(
                select(ListItemRow).where(
                    ListItemRow.user_id == user_id, ListItemRow.product_id == product_id
                )
            )
            if row is None:
                owned = select(func.count()).select_from(ListItemRow)
                count = session.scalar(owned.where(ListItemRow.user_id == user_id))
                if (count or 0) >= MAX_ITEMS:
                    raise ListFull(f"your list is full ({MAX_ITEMS} items)")
                row = ListItemRow(
                    user_id=user_id,
                    product_id=product_id,
                    name=name,
                    size_label=size_label,
                    platform=platform,
                    listing_id=listing_id,
                    price_paise=price_paise,
                    quantity=min(quantity, MAX_QUANTITY),
                    created_at=self._now(),
                )
                session.add(row)
            else:
                row.quantity = min(row.quantity + quantity, MAX_QUANTITY)
                row.platform = platform
                row.listing_id = listing_id
                row.price_paise = price_paise
            session.flush()
            return _to_record(row)

    def update(
        self,
        user_id: int,
        item_id: int,
        *,
        quantity: int | None = None,
        target: Target | None = None,
    ) -> ListItemRecord:
        """Change the quantity and/or move the item to another app. LookupError if not theirs."""
        with self._sessions.begin() as session:
            row = session.get(ListItemRow, item_id)
            if row is None or row.user_id != user_id:
                raise LookupError("no such list item")
            if quantity is not None:
                row.quantity = min(quantity, MAX_QUANTITY)
            if target is not None:
                row.platform = target.platform
                row.listing_id = target.listing_id
                row.price_paise = target.price_paise
            return _to_record(row)

    def remove(self, user_id: int, item_id: int) -> bool:
        with self._sessions.begin() as session:
            row = session.get(ListItemRow, item_id)
            if row is None or row.user_id != user_id:
                return False
            session.delete(row)
            return True


def open_lists(url: str | None = None) -> ListStore | None:
    """A store if the list migration has been applied, otherwise None (the list stays off)."""
    store = ListStore(url or database_url())
    return store if store.is_ready() else None
