"""The tools the agent can ask for. The model only asks: this code runs them and sends back the result."""

import json
from typing import Annotated, Literal

from langchain.tools import tool
from pydantic import Field

from . import money, risk

AccountId = Annotated[str, Field(description="An account id exactly as shown in a result, e.g. 803A568D0")]


def answer(result: dict) -> str:
    return json.dumps(result, default=str)


@tool
def get_account_overview(account_id: AccountId) -> str:
    """Start here for any account: its bank and owner, totals received and sent, and the owner's other accounts."""
    return answer(money.account_overview(account_id))


@tool
def get_payments(
    account_id: AccountId,
    direction: Literal["received", "sent"],
    min_usd: Annotated[float, Field(description="Hide payments smaller than this many US dollars")] = 0,
) -> str:
    """List an account's payments in time order. If there are too many, only the 40 largest are shown."""
    return answer(money.list_payments(account_id, direction, min_usd))


@tool
def get_partners(account_id: AccountId) -> str:
    """List everyone the account pays or is paid by, how often, and how many accounts each of them deals with."""
    return answer(money.compare_partners(account_id))


@tool
def compare_with_normal(account_id: AccountId) -> str:
    """Compare the account with ordinary ones: how many partners it dealt with only once, and whether that money moved on."""
    return answer(money.compare_with_normal(account_id))


@tool
def find_pass_through(account_id: AccountId) -> str:
    """Find money that arrived and left again within 96 hours in a similar amount."""
    return answer(money.quick_pass_through(account_id))


@tool
def follow_payment(payment_id: Annotated[int, Field(description="A payment_id from an earlier result")]) -> str:
    """Follow one payment forward through later payments of a similar size, up to 5 steps."""
    return answer(money.follow_payment(payment_id))


@tool
def find_loops(account_id: AccountId) -> str:
    """Find money that travels through other accounts in a circle that includes this account."""
    return answer(money.find_loops(account_id))


@tool
def get_risk_score(account_id: AccountId) -> str:
    """What the bank's risk model thinks of any account: high, medium or low, how rare that is, and what raises the score."""
    return answer(risk.risk_score(account_id))


TOOLS = [get_account_overview, get_payments, get_partners, compare_with_normal, find_pass_through, follow_payment, find_loops, get_risk_score]
