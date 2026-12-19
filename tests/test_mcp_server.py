"""The MCP server over the real protocol (in memory), and its entry points."""

import asyncio
import json
import runpy

from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session as connect

from bestcart.mcp_server import server as server_module
from mcp_helpers import make_service


def inner(server: FastMCP):
    return getattr(server, "_mcp_server", server)


async def call(server: FastMCP, name: str, arguments: dict):
    async with connect(inner(server)) as client:
        return await client.call_tool(name, arguments)


async def tool_list(server: FastMCP):
    async with connect(inner(server)) as client:
        return (await client.list_tools()).tools


def payload(result) -> dict:
    assert not result.isError, result.content
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(result.content[0].text)


def test_the_server_exposes_exactly_the_three_tools(tmp_path) -> None:
    listed = asyncio.run(tool_list(server_module.build_server(make_service(tmp_path))))
    assert sorted(tool.name for tool in listed) == [
        "compare_prices",
        "explain_ranking",
        "list_platforms",
    ]
    assert all(tool.description for tool in listed)


def test_a_comparison_round_trips_through_the_protocol(tmp_path) -> None:
    server = server_module.build_server(make_service(tmp_path))
    result = asyncio.run(call(server, "compare_prices", {"request_text": "ice cream"}))
    body = payload(result)
    assert body["status"] == "done"
    assert [p["platform"] for p in body["ranking"]] == ["B", "A"]


def test_list_platforms_round_trips_through_the_protocol(tmp_path) -> None:
    server = server_module.build_server(make_service(tmp_path))
    body = payload(asyncio.run(call(server, "list_platforms", {})))
    assert body["platforms"][0] == {"platform": "A", "synthetic": True}


def test_a_failing_tool_is_reported_as_an_error_result(tmp_path) -> None:
    server = server_module.build_server(make_service(tmp_path))
    result = asyncio.run(call(server, "explain_ranking", {"history_id": 99}))
    assert result.isError


def test_main_builds_the_service_and_serves_over_stdio(monkeypatch, tmp_path) -> None:
    service = make_service(tmp_path)
    started = []
    monkeypatch.setattr(server_module, "default_deps", lambda: service.deps)
    monkeypatch.setattr(server_module, "open_history", lambda: None)
    monkeypatch.setattr(FastMCP, "run", lambda self, *args, **kwargs: started.append(self))
    server_module.main()
    assert len(started) == 1
    assert isinstance(started[0], FastMCP)
    assert service.deps.store is None


def test_python_dash_m_runs_main(monkeypatch) -> None:
    called = []
    monkeypatch.setattr(server_module, "main", lambda: called.append(True))
    runpy.run_module("bestcart.mcp_server", run_name="__main__")
    assert called == [True]
