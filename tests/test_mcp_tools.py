"""The three MCP tools, called directly against fixture platforms and a scripted parser."""

import pytest

from agent_fakes import fake_adapter, listing
from bestcart.api import app as api
from bestcart.db.records import ComparisonRecord, PlatformRecord
from bestcart.matching.embed import HashingEmbedder
from bestcart.mcp_server import tools
from mcp_helpers import ICE, TODAY, make_service, two_platforms


def assert_no_floats(value) -> None:
    assert not isinstance(value, float)
    if isinstance(value, dict):
        for item in value.values():
            assert_no_floats(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_floats(item)


def test_list_platforms_labels_each_platform(tmp_path) -> None:
    result = tools.list_platforms(make_service(tmp_path))
    assert result == {
        "platforms": [
            {"platform": "A", "synthetic": True},
            {"platform": "B", "synthetic": True},
        ]
    }


def test_compare_prices_returns_a_labelled_integer_ranking(tmp_path) -> None:
    result = tools.compare_prices(make_service(tmp_path), "ice cream")
    assert result["status"] == "done"
    assert [p["platform"] for p in result["ranking"]] == ["B", "A"]
    assert [p["total_paise"] for p in result["ranking"]] == [21000, 23000]
    assert result["data"] == {"live": [], "synthetic": ["A", "B"]}
    assert result["history_id"] == 1
    assert_no_floats(result)


def test_the_as_of_date_is_passed_through(tmp_path) -> None:
    service = make_service(tmp_path)
    tools.compare_prices(service, "ice cream", as_of="2026-12-01")
    assert tools.explain_ranking(service, 1)["as_of"] == "2026-12-01"


def test_a_bad_date_is_an_error(tmp_path) -> None:
    with pytest.raises(ValueError):
        tools.compare_prices(make_service(tmp_path), "ice cream", as_of="not-a-date")


def test_a_blank_request_is_an_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="request_text"):
        tools.compare_prices(make_service(tmp_path), "   ")


def test_thread_id_and_answer_must_come_together(tmp_path) -> None:
    with pytest.raises(ValueError, match="together"):
        tools.compare_prices(make_service(tmp_path), thread_id="t0")


def test_a_clarification_can_be_answered_in_a_second_call(tmp_path) -> None:
    only_a = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    service = make_service(tmp_path, only_a, names=("Amul Milk",))
    first = tools.compare_prices(service, "amul milk")
    assert first["status"] == "needs_clarification"
    done = tools.compare_prices(service, thread_id=first["thread_id"], answer=ICE)
    assert done["status"] == "done"
    assert done["history_id"] == 1


def test_an_unknown_thread_is_an_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="no run is waiting"):
        tools.compare_prices(make_service(tmp_path), thread_id="nope", answer="x")


def test_a_missing_model_is_a_clear_error(monkeypatch) -> None:
    def no_model():
        raise RuntimeError("no key")

    monkeypatch.setattr(api, "build_llm", no_model)
    deps = api.Deps(adapters=two_platforms(), embedder=HashingEmbedder(), parser=None)
    with pytest.raises(ValueError, match="model not configured"):
        tools.compare_prices(api.Service(deps), "ice cream")


def test_explain_ranking_reports_the_extra_cost_over_the_cheapest(tmp_path) -> None:
    service = make_service(tmp_path)
    tools.compare_prices(service, "ice cream")
    result = tools.explain_ranking(service, 1)
    assert result["request_text"] == "ice cream"
    assert result["explanation"]
    rows = [(r["rank"], r["platform"], r["extra_vs_cheapest_paise"]) for r in result["ranking"]]
    assert rows == [(1, "B", 0), (2, "A", 2000)]
    assert_no_floats(result)


def test_unpriced_platforms_have_no_rank_and_no_extra_cost(tmp_path) -> None:
    service = make_service(tmp_path)
    service.deps.store.save(
        ComparisonRecord(
            request_text="x",
            as_of=TODAY,
            platforms=(
                PlatformRecord(
                    platform="C",
                    synthetic=True,
                    complete=False,
                    missing=("Maggi",),
                    problem="down",
                ),
                PlatformRecord(platform="D", synthetic=False, complete=True, total_paise=100),
            ),
        )
    )
    result = tools.explain_ranking(service, 1)
    assert result["ranking"][0] == {
        "rank": None,
        "platform": "C",
        "synthetic": True,
        "total_paise": None,
        "extra_vs_cheapest_paise": None,
        "missing": ["Maggi"],
        "problem": "down",
    }
    assert (result["ranking"][1]["rank"], result["ranking"][1]["extra_vs_cheapest_paise"]) == (1, 0)
    assert result["data"] == {"live": ["D"], "synthetic": ["C"]}


def test_explaining_an_unknown_comparison_is_an_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="no such comparison"):
        tools.explain_ranking(make_service(tmp_path), 99)


def test_explaining_without_a_history_database_is_an_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="history is not set up"):
        tools.explain_ranking(make_service(tmp_path, history=False), 1)
