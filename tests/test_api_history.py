"""History through the API: saved after a finished run, listed, fetched, and fail-safe."""

import itertools
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from agent_fakes import fake_adapter, listing
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.api import app as api
from bestcart.db.store import HistoryStore
from bestcart.matching.embed import HashingEmbedder
from db_helpers import migrate

ICE = "Amul Vanilla Ice Cream"
TODAY = date(2026, 12, 9)


def two_ice_platforms() -> dict:
    return {
        "A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)]),
    }


def parser_for(*names: str):
    request = ParsedRequest(lines=tuple(BasketLine(name=name) for name in names))
    return lambda text: request


def make_deps(adapters, parser, store) -> api.Deps:
    ids = (f"t{n}" for n in itertools.count())
    return api.Deps(
        adapters=adapters,
        embedder=HashingEmbedder(),
        parser=parser,
        today=lambda: TODAY,
        new_id=lambda: next(ids),
        store=store,
    )


def client_with_history(tmp_path, adapters=None, parser=None) -> TestClient:
    deps = make_deps(adapters or two_ice_platforms(), parser or parser_for(ICE), None)
    deps.store = HistoryStore(migrate(tmp_path))
    return TestClient(api.create_app(deps))


def test_a_finished_comparison_is_saved_and_listed(tmp_path) -> None:
    client = client_with_history(tmp_path)
    body = client.post("/compare", json={"request_text": "ice cream"}).json()
    assert body["history_id"] == 1
    listed = client.get("/history").json()
    assert len(listed) == 1
    item = listed[0]
    assert item["request_text"] == "ice cream"
    assert item["as_of"] == "2026-12-09"
    assert [p["platform"] for p in item["platforms"]] == ["B", "A"]
    assert [p["total_paise"] for p in item["platforms"]] == [21000, 23000]
    assert client.get("/history/1").json() == item


def test_history_is_newest_first(tmp_path) -> None:
    client = client_with_history(tmp_path)
    client.post("/compare", json={"request_text": "first"})
    client.post("/compare", json={"request_text": "second"})
    assert [i["request_text"] for i in client.get("/history").json()] == ["second", "first"]
    assert len(client.get("/history?limit=1").json()) == 1


def test_unknown_history_and_bad_limits(tmp_path) -> None:
    client = client_with_history(tmp_path)
    assert client.get("/history/99").status_code == 404
    assert client.get("/history?limit=0").status_code == 422


def test_a_paused_run_is_saved_only_after_the_answer(tmp_path) -> None:
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    client = client_with_history(tmp_path, adapters, parser_for("Amul Milk"))
    first = client.post("/compare", json={"request_text": "amul milk"}).json()
    assert first["status"] == "needs_clarification"
    assert client.get("/history").json() == []
    done = client.post(f"/compare/{first['thread_id']}/answer", json={"answer": ICE}).json()
    assert done["history_id"] == 1
    saved = client.get("/history").json()
    assert saved[0]["request_text"] == "amul milk"
    assert saved[0]["as_of"] == "2026-12-09"


def test_without_a_database_history_is_off_but_comparing_works() -> None:
    client = TestClient(api.create_app(make_deps(two_ice_platforms(), parser_for(ICE), None)))
    body = client.post("/compare", json={"request_text": "ice cream"}).json()
    assert body["status"] == "done"
    assert body["history_id"] is None
    assert client.get("/history").status_code == 503
    assert client.get("/history/1").status_code == 503


def test_a_failing_database_never_breaks_a_comparison() -> None:
    class BrokenStore:
        def save(self, record):
            raise SQLAlchemyError("boom")

    deps = make_deps(two_ice_platforms(), parser_for(ICE), BrokenStore())
    body = TestClient(api.create_app(deps)).post("/compare", json={"request_text": "x"}).json()
    assert body["status"] == "done"
    assert body["history_id"] is None
    assert "history not saved: SQLAlchemyError" in body["warnings"]


def test_the_default_app_opens_the_history(tmp_path, monkeypatch) -> None:
    store = HistoryStore(migrate(tmp_path))
    deps = make_deps(two_ice_platforms(), parser_for(ICE), None)
    monkeypatch.setattr(api, "default_deps", lambda: deps)
    monkeypatch.setattr(api, "open_history", lambda: store)
    monkeypatch.setattr(api, "open_accounts", lambda: None)
    client = TestClient(api.create_app())
    assert client.post("/compare", json={"request_text": "x"}).json()["history_id"] == 1
