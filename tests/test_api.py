"""The HTTP API, driven by a scripted parser and fixture platforms. No model, no network."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from agent_fakes import fake_adapter, listing
from bestcart.agent.explain import template_explainer
from bestcart.agent.graph import ParserUnavailable
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.api import app as api
from bestcart.matching.embed import HashingEmbedder

ICE = "Amul Vanilla Ice Cream"
NOODLES = "Maggi Masala Noodles"
TODAY = date(2026, 12, 9)


def parser_for(*names: str):
    request = ParsedRequest(lines=tuple(BasketLine(name=name) for name in names))
    return lambda text: request


def client_for(adapters: dict, parser, **extra) -> TestClient:
    deps = api.Deps(
        adapters=adapters,
        embedder=HashingEmbedder(),
        parser=parser,
        today=lambda: TODAY,
        new_id=lambda: "t1",
        **extra,
    )
    return TestClient(api.create_app(deps))


def two_ice_platforms() -> dict:
    return {
        "A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 21000)]),
    }


def assert_no_floats(value) -> None:
    assert not isinstance(value, float)
    if isinstance(value, dict):
        for item in value.values():
            assert_no_floats(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_floats(item)


def test_health() -> None:
    client = client_for(two_ice_platforms(), parser_for(ICE))
    assert client.get("/health").json() == {"status": "ok"}


def test_platforms_are_listed_with_their_labels() -> None:
    client = client_for(two_ice_platforms(), parser_for(ICE))
    body = client.get("/platforms").json()
    assert body == [
        {"platform": "A", "synthetic": True},
        {"platform": "B", "synthetic": True},
    ]


def test_compare_ranks_and_labels_the_data() -> None:
    client = client_for(two_ice_platforms(), parser_for(ICE))
    response = client.post("/compare", json={"request_text": "ice cream"})
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "done"
    assert [r["platform"] for r in body["ranking"]] == ["B", "A"]
    assert [r["total_paise"] for r in body["ranking"]] == [21000, 23000]
    assert body["ranking"][1]["fees_total_paise"] == 3000
    assert body["data"] == {"live": [], "synthetic": ["A", "B"]}
    assert body["explanation"]
    assert_no_floats(body)


def test_an_explicit_date_is_accepted() -> None:
    client = client_for(two_ice_platforms(), parser_for(ICE))
    response = client.post("/compare", json={"request_text": "ice cream", "as_of": "2026-12-09"})
    assert response.json()["status"] == "done"


def test_a_live_platform_is_labelled_live() -> None:
    adapters = two_ice_platforms()
    adapters["A"].synthetic = False
    body = client_for(adapters, parser_for(ICE)).post("/compare", json={"request_text": "x"}).json()
    assert body["data"] == {"live": ["A"], "synthetic": ["B"]}
    flags = {r["platform"]: r["synthetic"] for r in body["ranking"]}
    assert flags == {"A": False, "B": True}


def test_a_platform_missing_an_item_is_reported_not_ranked() -> None:
    adapters = {
        "A": fake_adapter(
            "A",
            [listing("A", "a1", ICE, "1 L", 20000), listing("A", "a2", NOODLES, "70 g", 1500)],
        ),
        "B": fake_adapter("B", [listing("B", "b1", ICE, "1 L", 15000)]),
    }
    body = (
        client_for(adapters, parser_for(ICE, NOODLES))
        .post("/compare", json={"request_text": "both"})
        .json()
    )
    assert [r["platform"] for r in body["ranking"]] == ["A", "B"]
    assert body["ranking"][0]["total_paise"] == 21500
    assert body["ranking"][1]["complete"] is False
    assert body["ranking"][1]["total_paise"] is None
    assert body["ranking"][1]["missing"] == [NOODLES]
    assert_no_floats(body)


def test_clarification_round_trip() -> None:
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    client = client_for(adapters, parser_for("Amul Milk"))
    first = client.post("/compare", json={"request_text": "amul milk"}).json()
    assert first["status"] == "needs_clarification"
    assert first["thread_id"] == "t1"
    assert "Amul Milk" in first["question"]
    assert first["options"]
    second = client.post("/compare/t1/answer", json={"answer": ICE}).json()
    assert second["status"] == "done"
    assert second["ranking"][0]["total_paise"] == 23000
    again = client.post("/compare/t1/answer", json={"answer": ICE})
    assert again.status_code == 404


def test_skipping_the_only_item_is_an_error_status() -> None:
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)])}
    client = client_for(adapters, parser_for("Amul Milk"))
    client.post("/compare", json={"request_text": "amul milk"})
    body = client.post("/compare/t1/answer", json={"answer": "skip"}).json()
    assert body["status"] == "error"
    assert "no items left" in body["error"]


def test_an_unknown_thread_is_a_404() -> None:
    client = client_for(two_ice_platforms(), parser_for(ICE))
    assert client.post("/compare/nope/answer", json={"answer": "x"}).status_code == 404


def test_a_model_outage_is_an_error_status() -> None:
    def broken(text: str) -> ParsedRequest:
        raise ParserUnavailable("model down")

    client = client_for(two_ice_platforms(), broken)
    body = client.post("/compare", json={"request_text": "x"}).json()
    assert body["status"] == "error"
    assert "model down" in body["error"]


@pytest.mark.parametrize("text", ["", "x" * 501])
def test_invalid_requests_are_rejected(text: str) -> None:
    client = client_for(two_ice_platforms(), parser_for(ICE))
    assert client.post("/compare", json={"request_text": text}).status_code == 422


def test_a_missing_model_is_a_503(monkeypatch) -> None:
    def no_key():
        raise RuntimeError("GOOGLE_API_KEY is not set")

    monkeypatch.setattr(api, "build_llm", no_key)
    client = client_for(two_ice_platforms(), None)
    response = client.post("/compare", json={"request_text": "x"})
    assert response.status_code == 503
    assert "model not configured" in response.json()["detail"]


def test_the_configured_model_is_used_when_no_parser_is_given(monkeypatch) -> None:
    monkeypatch.setattr(api, "build_llm", lambda: object())
    monkeypatch.setattr(api, "claude_parser", lambda llm, platforms: parser_for(ICE))
    monkeypatch.setattr(api, "make_explainer", lambda llm: template_explainer)
    client = client_for(two_ice_platforms(), None)
    assert client.post("/compare", json={"request_text": "x"}).json()["status"] == "done"


def test_question_parts_accepts_text_or_a_dict() -> None:
    assert api.question_parts("Which one?") == ("Which one?", ())
    assert api.question_parts({"question": "Which?", "options": ["a", "b"]}) == (
        "Which?",
        ("a", "b"),
    )


def test_default_deps_use_the_flag_gated_adapters(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setattr(api, "build_adapters", lambda: {"A": sentinel})
    monkeypatch.setattr(api, "SentenceTransformerEmbedder", lambda: "embedder")
    deps = api.default_deps()
    assert deps.adapters == {"A": sentinel}
    assert deps.embedder == "embedder"
    assert deps.parser is None
