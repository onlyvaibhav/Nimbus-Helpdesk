"""Call each fixed MCP tool once to check the server connection."""

import asyncio
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

MCP_URL = os.getenv("MCP_SERVER_URL", "http://localhost:8000/mcp")


async def main() -> None:
    """List tools and call each one with the demo employee E102."""
    async with streamablehttp_client(MCP_URL) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Tools:", ", ".join(tool.name for tool in tools.tools))
            calls = [
                ("get_leave_balance", {"employee_id": "E102", "leave_year": 2026}),
                ("get_profile", {"employee_id": "E102"}),
                ("list_tickets", {"employee_id": "E102"}),
                ("create_ticket", {
                    "employee_id": "E102", "category": "IT", "title": "Smoke test",
                    "description": "Temporary MCP connectivity check", "priority": "P3",
                }),
            ]
            for name, arguments in calls:
                result = await session.call_tool(name, arguments)
                if result.isError:
                    raise RuntimeError(f"{name} failed: {result.content}")
                if name == "get_profile":
                    print(f"{name}: OK (profile fields returned)")
                else:
                    print(f"{name}: {result.structuredContent or result.content}")


if __name__ == "__main__":
    asyncio.run(main())
