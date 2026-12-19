r"""Start the MCP server as a child process over stdio and call it like a real client would.

The real-data flags are forced off for the child, so this is synthetic-only and needs no key.
Run: python evals\mcp_smoke.py
"""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CHILD_ENV = {
    **os.environ,
    "BESTCART_ENV": "hosted",
    "BESTCART_ENABLE_SWIGGY_MCP": "false",
    "BESTCART_ENABLE_INSTAMART_MCP": "false",
    "BESTCART_ENABLE_SCREENSHOT_CAPTURE": "false",
}


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "bestcart.mcp_server"], env=CHILD_ENV
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        listed = await session.list_tools()
        print("tools:", sorted(tool.name for tool in listed.tools))
        platforms = await session.call_tool("list_platforms", {})
        shown = platforms.structuredContent or platforms.content[0].text
        print("list_platforms:", json.dumps(shown))
        missing = await session.call_tool("explain_ranking", {"history_id": 999999})
        print("explain_ranking(999999) reported as an error:", missing.isError)


asyncio.run(main())
