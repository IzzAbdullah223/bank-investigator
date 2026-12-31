"""The tools are tested on small made-up payments, so we know the right answers. No database needed."""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from investigator import money

START = datetime(2022, 9, 1)


def pay(id, sender, receiver, usd, hour):
    return {"id": id, "from_account": sender, "to_account": receiver, "usd": Decimal(usd),
            "amount": Decimal(usd), "currency": "US Dollar", "paid_at": START + timedelta(hours=hour)}


@pytest.fixture
def bank(monkeypatch):
    def use(payments):
        def payments_of(accounts, column, min_usd=500):
            return {a: [p for p in payments if p[column] == a and p["usd"] >= min_usd] for a in accounts}

        monkeypatch.setattr(money, "payments_of", payments_of)
        monkeypatch.setattr(money, "query", lambda sql, params: [p for p in payments if p["id"] == params[0]])

    return use


def test_finds_a_loop(bank):
    bank([pay(1, "A", "B", 10000, 1), pay(2, "B", "C", 9500, 5), pay(3, "C", "A", 9000, 9)])
    result = money.find_loops("A")
    assert result["loops_found"] == 1
    assert [p["payment_id"] for p in result["loops"][0]] == [1, 2, 3]


def test_finds_a_loop_that_started_at_another_account(bank):
    bank([pay(1, "B", "C", 10000, 1), pay(2, "C", "A", 9500, 5), pay(3, "A", "B", 9000, 9)])
    result = money.find_loops("A")
    assert [p["payment_id"] for p in result["loops"][0]] == [1, 2, 3]


def test_ignores_a_loop_that_goes_back_in_time(bank):
    bank([pay(1, "A", "B", 10000, 9), pay(2, "B", "C", 9500, 5), pay(3, "C", "A", 9000, 1)])
    assert money.find_loops("A")["loops_found"] == 0


def test_loop_search_stops_when_accounts_repeat(bank):
    bank([pay(1, "A", "B", 10000, 1), pay(2, "B", "C", 9500, 2), pay(3, "C", "B", 9400, 3)])
    assert money.find_loops("A")["loops_found"] == 0


def test_pass_through_matches_each_payment_once(bank):
    bank([pay(1, "X", "A", 10000, 1), pay(2, "Y", "A", 10000, 2), pay(3, "A", "Z", 9800, 5)])
    assert money.quick_pass_through("A")["pairs_found"] == 1


def test_pass_through_needs_similar_size_and_time(bank):
    bank([pay(1, "X", "A", 10000, 1), pay(2, "A", "Y", 4000, 5), pay(3, "A", "Z", 9900, 200)])
    assert money.quick_pass_through("A")["pairs_found"] == 0


def test_follow_payment_reports_return_to_sender(bank):
    bank([pay(1, "A", "B", 10000, 1), pay(2, "B", "C", 9500, 5), pay(3, "C", "A", 9000, 9)])
    result = money.follow_payment(1)
    assert result["came_back_to_sender"] and [s["step"] for s in result["steps"]] == [1, 2]


def test_compare_with_normal_ignores_regular_partners(bank):
    regular = [pay(i, "SHOP", "A", 9000, i) for i in range(1, 6)]
    bank(regular + [pay(10, "X", "A", 10000, 10), pay(11, "A", "Z", 9800, 20)])
    result = money.compare_with_normal("A")
    assert result["payments_to_or_from_regular_partners"] == 5
    assert [p["payment_id"] for p in result["one_time_received"] + result["one_time_sent"]] == [10, 11]
    assert len(result["one_time_money_passed_on_pairs"]) == 1
