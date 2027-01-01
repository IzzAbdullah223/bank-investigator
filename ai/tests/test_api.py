"""The API's rules, checked without the database or any paid AI call."""

import os

os.environ["INTERNAL_API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
from investigator.report import Report  # noqa: E402
from investigator.team import Investigation  # noqa: E402

VISITOR = "7b0c2f0e-5a53-4c0e-9d5a-0f5f7a1f2b11"
client = TestClient(api.app, headers={"x-api-key": "test-key", "x-visitor-id": VISITOR})
CLEAR = {"name_check": {"needs_a_person": False}, "investigation": {}, "decisions": []}
REPORT = Report(recommendation="close", risk_score=10, summary="Fine.", findings=[], suspicious_payment_ids=[], innocent_explanation="Salary.")


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    """The same settings for every test, whatever is in .env. No test may ever open a real ticket."""
    monkeypatch.setenv("LIVE_RUNS_PER_DAY", "5")
    monkeypatch.delenv("GITHUB_CASES_TOKEN", raising=False)


def test_refuses_calls_without_the_key():
    assert TestClient(api.app).get("/alerts").status_code == 401


def test_decision_must_be_one_of_the_three(monkeypatch):
    monkeypatch.setattr(api.store, "get_alert", lambda *_: CLEAR)
    monkeypatch.setattr(api.store, "add_decision", lambda *_: {"id": 1})
    assert client.post("/alerts/1/decisions", json={"decision": "delete"}).status_code == 422
    assert client.post("/alerts/1/decisions", json={"decision": "close"}).status_code == 201


def test_closing_a_possible_sanctions_match_needs_a_reason(monkeypatch):
    monkeypatch.setattr(api.store, "get_alert", lambda *_: CLEAR | {"name_check": {"needs_a_person": True}})
    monkeypatch.setattr(api.store, "add_decision", lambda *_: {"id": 1})
    assert client.post("/alerts/1/decisions", json={"decision": "close", "note": "  "}).status_code == 422
    assert client.post("/alerts/1/decisions", json={"decision": "close", "note": "Different passport"}).status_code == 201
    assert client.post("/alerts/1/decisions", json={"decision": "escalate"}).status_code == 201


def test_cannot_decide_before_an_investigation(monkeypatch):
    monkeypatch.setattr(api.store, "get_alert", lambda *_: CLEAR | {"investigation": None})
    assert client.post("/alerts/1/decisions", json={"decision": "close"}).status_code == 409


def test_too_many_decisions_in_one_day_are_refused(monkeypatch):
    monkeypatch.setattr(api.store, "get_alert", lambda *_: CLEAR)
    monkeypatch.setattr(api.store, "add_decision", lambda *_: None)
    assert client.post("/alerts/1/decisions", json={"decision": "close"}).status_code == 429


def test_everybody_gets_only_their_own_decisions(monkeypatch):
    asked = []
    monkeypatch.setattr(api.store, "list_alerts", lambda visitor: asked.append(visitor) or [])
    monkeypatch.setattr(api.store, "get_alert", lambda _, visitor: asked.append(visitor) or CLEAR)
    monkeypatch.setattr(api.store, "add_decision", lambda _, visitor, *rest: asked.append(visitor) or {"id": 1})
    client.get("/alerts")
    client.get("/alerts/1")
    client.post("/alerts/1/decisions", json={"decision": "close"})
    assert [str(v) for v in asked] == [VISITOR] * 4


def test_a_decision_needs_a_real_visitor_id(monkeypatch):
    monkeypatch.setattr(api.store, "get_alert", lambda *_: CLEAR)
    nobody = TestClient(api.app, headers={"x-api-key": "test-key"})
    assert nobody.get("/alerts/1").status_code == 200  # looking is fine
    assert nobody.post("/alerts/1/decisions", json={"decision": "close"}).status_code == 400
    assert nobody.post("/alerts/1/decisions", json={"decision": "close"}, headers={"x-visitor-id": "1 OR 1=1"}).status_code == 422


@pytest.mark.parametrize("setting", [None, "", "0"])
def test_live_runs_are_off_unless_switched_on(monkeypatch, setting):
    monkeypatch.delenv("LIVE_RUNS_PER_DAY") if setting is None else monkeypatch.setenv("LIVE_RUNS_PER_DAY", setting)
    monkeypatch.setattr(api.store, "get_alert", lambda *_: CLEAR)
    monkeypatch.setattr(api.store, "start_investigation", lambda *_: pytest.fail("must not start"))
    assert client.get("/alerts/1").json()["live_runs"] is False
    assert client.post("/alerts/1/investigate").status_code == 403


def test_daily_limit_stops_the_agent_from_starting(monkeypatch):
    monkeypatch.setattr(api.store, "get_alert", lambda _: {"id": 1})
    monkeypatch.setattr(api.store, "start_investigation", lambda *_: None)
    monkeypatch.setattr(api, "investigate_live", lambda _: (_ for _ in ()).throw(AssertionError("must not run")))
    assert client.post("/alerts/1/investigate").status_code == 429


def run_stream(monkeypatch, agent):
    saved, failed = [], []
    monkeypatch.setattr(api.store, "get_alert", lambda _: {"id": 1})
    monkeypatch.setattr(api.store, "start_investigation", lambda *_: 7)
    monkeypatch.setattr(api.store, "finish_investigation", lambda run_id, events, result: saved.append((run_id, events)))
    monkeypatch.setattr(api.store, "fail_investigation", failed.append)
    monkeypatch.setattr(api, "investigate_live", agent)
    return client.post("/alerts/1/investigate").text, saved, failed


def test_stream_sends_steps_then_the_report_and_saves_them(monkeypatch):
    monkeypatch.setattr(api.store, "get_notes", lambda _: {})
    step = {"type": "tool_call", "id": "a", "tool": "find_loops", "input": {}}

    def agent(_, notes, first_model):
        yield step
        yield Investigation(alert_id=1, model="m", report=REPORT)

    text, saved, _ = run_stream(monkeypatch, agent)
    assert text.index("find_loops") < text.index('"report"')
    assert saved == [(7, [step])]


def test_a_crash_is_reported_without_leaking_details(monkeypatch):
    def agent(_, notes, first_model):
        yield {"type": "tool_call", "id": "a", "tool": "find_loops", "input": {}}
        raise RuntimeError("secret database password")

    text, saved, failed = run_stream(monkeypatch, agent)
    assert "error" in text and "secret" not in text
    assert saved == [] and failed == [7]
