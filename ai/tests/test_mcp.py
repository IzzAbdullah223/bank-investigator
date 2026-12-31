"""The MCP server, reached through a real client (no network, no AI)."""

import asyncio
import json

from mcp import Client

import mcp_server
from investigator.tools import TOOLS


def ask(*requests):
    async def go():
        async with Client(mcp_server.server) as client:
            tools = (await client.list_tools()).tools
            return tools, [await client.call_tool(name, inputs) for name, inputs in requests]
    return asyncio.run(go())


def test_the_same_tools_as_our_agents_and_all_of_them_only_read():
    tools, _ = ask()
    assert {t.name for t in tools} == {t.name for t in TOOLS} | {"search_rules", "list_alerts", "check_name"}
    assert all(t.annotations.read_only_hint and t.description for t in tools)


def test_a_client_can_start_an_investigation():
    _, (alerts, overview, wrong) = ask(("list_alerts", {}), ("get_account_overview", {"account_id": "80F034CC0"}), ("get_payments", {"account_id": "x", "direction": "sideways"}))
    assert len(alerts.structured_content["result"]) == 20
    assert json.loads(overview.content[0].text)["account"] == "80F034CC0"
    assert wrong.is_error
