import json
import sys

import numpy as np
import polars as pl

from investigator import risk, team

sys.path.insert(0, "scripts")
from train_risk import GROUPS, NUMBERS, reasons, rings  # noqa: E402

ROW = {"level": "high", "ordinary_share": 0.0002, "guilty_share": 0.527, "reasons": ["the number and size of its payments"]}


def test_the_score_in_words(monkeypatch):
    monkeypatch.setattr(risk, "query", lambda *_: [ROW])
    text = risk.in_words(risk.risk_score("A"))
    assert "HIGH" in text and "fewer than 0.1%" in text and "52.7%" in text and "number and size" in text
    monkeypatch.setattr(risk, "query", lambda *_: [])
    assert risk.in_words(risk.risk_score("A")) == "Risk model: not scored."


def test_every_agent_gets_the_score_with_the_alert(monkeypatch):
    monkeypatch.setattr(risk, "query", lambda *_: [ROW])
    monkeypatch.setattr(team, "query", lambda *_: [{"account_id": "A", "reason": "busy"}])
    asked = []
    monkeypatch.setattr(team, "run_agent", lambda agent, instructions, question, *_, **__: asked.append(question) or team.AgentRun(agent))
    team.investigate(1, with_rules=False)
    assert "Risk model: HIGH" in asked[0]


def test_accounts_linked_by_laundering_money_share_a_ring():
    ring_of = rings(pl.DataFrame({"from_account": ["A", "B", "X"], "to_account": ["B", "C", "Y"]}))
    assert ring_of["A"] == ring_of["B"] == ring_of["C"] != ring_of["X"] == ring_of["Y"]


def test_the_reason_is_the_group_that_moves_the_score():
    class OnlyLooksAtPassedMoney:
        def decision_function(self, x):
            return x[:, NUMBERS.index("passed")]

    account = np.zeros((1, len(NUMBERS)))
    account[0, NUMBERS.index("passed")] = 3
    assert reasons(OnlyLooksAtPassedMoney(), account, np.zeros((5, len(NUMBERS)))) == [["one-time money passed on in a similar amount"]]


def test_the_model_never_sees_the_answer_the_payment_type_or_dates():
    assert not any(word in name for name in NUMBERS for word in ("bad", "laundering", "format", "paid_at", "day"))
    assert len(NUMBERS) == len(set(NUMBERS)) == sum(map(len, GROUPS.values()))
