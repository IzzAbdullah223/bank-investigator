"""Open a case ticket in a private GitHub repo, through GitHub's own MCP server. A real bank would use its case system here.

Only a person's click on "Escalate" gets here. The agents have no tool for it and never see the token, so nothing that
somebody writes to them can open a ticket. The token itself can only write issues, in that one repo.
"""

import asyncio
import json
import logging
import os
import re
from contextlib import asynccontextmanager

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

SERVER = "https://api.githubcopilot.com/mcp/"
SECONDS = 15
log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def github():
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_CASES_TOKEN']}", "X-MCP-Tools": "issue_write"}  # ask for one tool only
    async with httpx2.AsyncClient(headers=headers, timeout=SECONDS) as http, Client(streamable_http_client(SERVER, http_client=http)) as client:
        yield client


def plain(text: str) -> str:
    """Visitors and the AI wrote this text: it must not notify people (@name), add links or change the page."""
    text = re.sub(r"([\\`*_{}\[\]()<>#!|~])", r"\\\1", " ".join(text.split()))
    return text.replace("@", "@\u200b").replace("://", ":\u200b//")


def write_ticket(alert: dict, decision: dict) -> tuple[str, str]:
    report = alert["investigation"]["report"]
    rules = next((e["rules"] for e in alert["investigation"]["events"] if e["type"] == "rules"), {"duties": []})
    lines = [
        "> Demo with made-up customers and IBM's generated payments. Not a real case.", "",
        f"**Customer:** {plain(alert['customer']['name_en'])}, account `{alert['account_id']}` at {plain(alert['bank_name'])}",
        f"**Why it was flagged:** {plain(alert['reason'])}",
        f"**Risk model:** {alert['risk_model']['level']}",
        f"**Sanctions check:** {'possible match, not cleared' if alert['name_check']['needs_a_person'] else 'no match that needs a check'}",
        f"**Decided by a person:** escalate{', ' + chr(34) + plain(decision['note']) + chr(34) if decision['note'] else ''}", "",
        f"## What the agents found (they suggested: {report['recommendation']})", plain(report["summary"]), "",
        *(f"- {plain(f['claim'])} Payments: {', '.join(f'`{i}`' for i in f['payment_ids'][:10])}" for f in report["findings"]), "",
        "## The innocent explanation", plain(report["innocent_explanation"]),
    ]
    if rules["duties"]:
        lines += ["", "## What the bank must do", *(f"- [ ] {plain(d['why'])} ({plain(d['source'])}, {plain(d['place'])})" for d in rules["duties"])]
    return f"Case {alert['id']}: possible money laundering, account {alert['account_id']}", "\n".join(lines)


def switched_on() -> bool:
    """Off without these two settings. The public site does not have them, so strangers cannot open tickets."""
    return bool(os.environ.get("GITHUB_CASES_TOKEN") and os.environ.get("GITHUB_CASES_REPO"))


def open_ticket(alert: dict, decision: dict) -> str | None:
    """Returns the link to the ticket. None if it did not work: the decision is already saved and must not be lost."""
    if not switched_on():
        return None
    owner, repo = os.environ["GITHUB_CASES_REPO"].split("/")
    title, body = write_ticket(alert, decision)

    async def send() -> str:
        async with github() as client:
            result = await client.call_tool("issue_write", {"method": "create", "owner": owner, "repo": repo, "title": title, "body": body})
        text = result.content[0].text
        if result.is_error:
            raise RuntimeError(text[:200])
        link = json.loads(text).get("issue", {}).get("url", "")
        if not re.fullmatch(rf"https://github\.com/{re.escape(owner)}/{re.escape(repo)}/issues/\d+", link, re.I):
            raise RuntimeError(f"unexpected answer from GitHub: {text[:200]}")
        return link

    try:
        return asyncio.run(asyncio.wait_for(send(), SECONDS))
    except Exception as error:
        log.error("No ticket for alert %s: %s %s", alert["id"], type(error).__name__, str(error)[:300])
        return None
