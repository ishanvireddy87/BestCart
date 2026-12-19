"""The BestCart MCP server: the comparison agent as three tools over stdio.

Run it with: python -m bestcart.mcp_server
Anything printed to stdout would corrupt the protocol, so diagnostics must go to stderr.
"""

from typing import Any

from mcp.server.fastmcp import FastMCP

from bestcart.api.app import Service, default_deps
from bestcart.db.store import open_history
from bestcart.mcp_server import tools


def build_server(service: Service) -> FastMCP:
    server = FastMCP("bestcart")

    @server.tool()
    def list_platforms() -> dict[str, Any]:
        """List the platforms BestCart can compare and whether each is synthetic or live."""
        return tools.list_platforms(service)

    @server.tool()
    def compare_prices(
        request_text: str = "",
        as_of: str | None = None,
        thread_id: str | None = None,
        answer: str | None = None,
    ) -> dict[str, Any]:
        """Compare the landed cost of a shopping basket across platforms.

        Give the basket in plain words (items, sizes, card, first order, memberships) as
        request_text, and optionally as_of as an ISO date. All amounts are integer paise and
        every platform is labelled live or synthetic. If the result has status
        needs_clarification, call again with the returned thread_id and your answer.
        """
        return tools.compare_prices(service, request_text, as_of, thread_id, answer)

    @server.tool()
    def explain_ranking(history_id: int) -> dict[str, Any]:
        """Explain a saved comparison: its ranking, the extra cost of each platform over the
        cheapest (integer paise), and the stored explanation. Makes no model call."""
        return tools.explain_ranking(service, history_id)

    return server


def main() -> None:
    deps = default_deps()
    deps.store = open_history()
    build_server(Service(deps)).run()
