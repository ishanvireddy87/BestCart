"""Helpers for API tests that need accounts: a migrated database, fixture platforms, people."""

import itertools
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent_fakes import fake_adapter, listing
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.api import app as api
from bestcart.db.store import HistoryStore
from bestcart.db.users import AccountStore
from bestcart.matching.embed import HashingEmbedder
from db_helpers import migrate

ICE = "Amul Vanilla Ice Cream"
EMAIL = "asha@example.com"
PASSWORD = "correct horse battery"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: int) -> None:
        self.now += timedelta(**kwargs)


def two_ice_platforms() -> dict:
    return {
        "A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)]),
    }


def parser_for(*names: str):
    request = ParsedRequest(lines=tuple(BasketLine(name=name) for name in names))
    return lambda text: request


@dataclass
class World:
    app: FastAPI
    clock: Clock
    accounts: AccountStore
    history: HistoryStore

    def client(self) -> TestClient:
        """A new browser: its own cookie jar, the same server."""
        return TestClient(self.app)


def make_world(tmp_path, adapters=None, parser=None) -> World:
    clock = Clock()
    url = migrate(tmp_path)
    accounts = AccountStore(url, now=clock)
    history = HistoryStore(url, now=clock)
    ids = (f"t{n}" for n in itertools.count())
    deps = api.Deps(
        adapters=adapters or two_ice_platforms(),
        embedder=HashingEmbedder(),
        parser=parser or parser_for(ICE),
        today=lambda: date(2026, 12, 9),
        new_id=lambda: next(ids),
        store=history,
        accounts=accounts,
    )
    return World(api.create_app(deps), clock, accounts, history)


def sign_up(client: TestClient, email: str = EMAIL, password: str = PASSWORD, name: str = "Asha"):
    return client.post(
        "/auth/signup", json={"email": email, "password": password, "display_name": name}
    )
