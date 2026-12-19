"""Shared setup for the MCP tests: a Service over fixture platforms and a scripted parser."""

import itertools
from datetime import date

from agent_fakes import fake_adapter, listing
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.api import app as api
from bestcart.db.store import HistoryStore
from bestcart.matching.embed import HashingEmbedder
from db_helpers import migrate

ICE = "Amul Vanilla Ice Cream"
TODAY = date(2026, 12, 9)


def two_platforms() -> dict:
    return {
        "A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)]),
    }


def make_service(tmp_path, adapters=None, names=(ICE,), history=True) -> api.Service:
    request = ParsedRequest(lines=tuple(BasketLine(name=name) for name in names))
    ids = (f"t{n}" for n in itertools.count())
    deps = api.Deps(
        adapters=adapters or two_platforms(),
        embedder=HashingEmbedder(),
        parser=lambda text: request,
        today=lambda: TODAY,
        new_id=lambda: next(ids),
        store=HistoryStore(migrate(tmp_path)) if history else None,
    )
    return api.Service(deps)
