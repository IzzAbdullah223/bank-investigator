"""Case tickets, tried on a stand-in for GitHub's MCP server."""

import json
from contextlib import asynccontextmanager
from uuid import uuid4

import api
import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.server import MCPServer

from investigator import tickets

LINK = "https://github.com/me/bank-cases/issues/7"
REPORT = {"recommendation": "escalate", "summary": "Money went in a circle.", "innocent_explanation": "None fits.",
          "findings": [{"claim": "It came back. Thanks @octocat, see [this](https://evil.example)", "payment_ids": [1, 2]}]}
ALERT = {"id": 31, "account_id": "A1", "bank_name": "Bank", "reason": "busy", "customer": {"name_en": "Omar"}, "risk_model": {"level": "high"},
         "name_check": {"needs_a_person": False}, "investigation": {"report": REPORT, "events": []}, "decisions": []}
DECISION = {"id": 5, "decision": "escalate", "note": "Looks bad"}


@pytest.fixture
def sent(monkeypatch):
    """The tickets GitHub received."""
    received, server = [], MCPServer("stand-in")

    @server.tool()
    def issue_write(method: str, owner: str, repo: str, title: str, body: str) -> str:
        if repo == "gone":
            raise ValueError("not found")
        received.append({"method": method, "repo": f"{owner}/{repo}", "title": title, "body": body})
        return json.dumps({"issue": {"id": "7409140788", "url": LINK}, "method": "create"})  # what GitHub really answers

    @asynccontextmanager
    async def github():
        async with Client(server) as client:
            yield client

    monkeypatch.setattr(tickets, "github", github)
    monkeypatch.setenv("GITHUB_CASES_TOKEN", "x")
    monkeypatch.setenv("GITHUB_CASES_REPO", "me/bank-cases")
    return received


def test_a_ticket_with_the_evidence(sent):
    assert tickets.open_ticket(ALERT, DECISION) == LINK
    assert sent[0]["method"] == "create" and sent[0]["repo"] == "me/bank-cases" and "`1`, `2`" in sent[0]["body"] and "Looks bad" in sent[0]["body"]


def test_text_from_strangers_cannot_notify_people_or_add_links(sent):
    tickets.open_ticket(ALERT, DECISION | {"note": "@everyone <img src=x> https://evil.example"})
    assert "@octocat" not in sent[0]["body"] and "@everyone" not in sent[0]["body"]
    assert "](http" not in sent[0]["body"] and "https://evil" not in sent[0]["body"] and "<img" not in sent[0]["body"].replace("\\<", "")


def test_no_ticket_never_loses_the_decision(sent, monkeypatch):
    monkeypatch.setenv("GITHUB_CASES_REPO", "me/gone")
    assert tickets.open_ticket(ALERT, DECISION) is None
    monkeypatch.delenv("GITHUB_CASES_TOKEN")
    assert tickets.open_ticket(ALERT, DECISION) is None


def app_with_one_case(monkeypatch) -> list[str]:
    links: list[str] = []
    monkeypatch.setattr(api.store, "get_alert", lambda *_: ALERT)
    monkeypatch.setattr(api.store, "add_decision", lambda _, visitor, decision, note: {"id": 5, "decision": decision, "note": note})
    monkeypatch.setattr(api.store, "find_ticket", lambda _: links[0] if links else None)
    monkeypatch.setattr(api.store, "set_ticket", lambda _, url: links.append(url))
    return links


def visitor() -> TestClient:
    return TestClient(api.app, headers={"x-api-key": api.os.environ["INTERNAL_API_KEY"], "x-visitor-id": str(uuid4())})


def test_the_public_site_never_opens_or_shows_a_ticket(sent, monkeypatch):
    app_with_one_case(monkeypatch).append(LINK)  # the owner opened one earlier
    monkeypatch.delenv("GITHUB_CASES_TOKEN")
    assert visitor().post("/alerts/31/decisions", json={"decision": "escalate"}).json()["ticket_url"] is None and not sent


def test_only_escalating_opens_a_ticket_and_only_once_per_case(sent, monkeypatch):
    links = app_with_one_case(monkeypatch)
    client = visitor()
    assert client.post("/alerts/31/decisions", json={"decision": "close"}).json()["ticket_url"] is None and not sent
    assert client.post("/alerts/31/decisions", json={"decision": "escalate"}).json()["ticket_url"] == LINK
    assert visitor().post("/alerts/31/decisions", json={"decision": "escalate"}).json()["ticket_url"] == LINK  # somebody else, same ticket
    assert len(sent) == 1 and links == [LINK, LINK]
