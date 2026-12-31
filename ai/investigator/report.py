"""The shape of the final report, and the check that its evidence is real."""

from typing import Literal

from pydantic import BaseModel, Field


class Finding(BaseModel):
    claim: str = Field(description="One fact about the money, in one plain sentence")
    payment_ids: list[int] = Field(description="The payments that prove the claim")


class Report(BaseModel):
    recommendation: Literal["escalate", "close"]
    risk_score: int = Field(description="0 = surely innocent, 100 = surely laundering")
    summary: str = Field(description="Two or three plain sentences for the bank employee who decides")
    findings: list[Finding]
    suspicious_payment_ids: list[int] = Field(
        description="Only the payments you believe are laundering, not every payment you mention. Empty if you close the alert"
    )
    innocent_explanation: str = Field(description="The best innocent explanation, and whether the evidence fits it")


class Check(BaseModel):
    finding: int = Field(description="The number of the finding in the investigator's report")
    verdict: Literal["holds", "weak", "wrong"]
    reason: str = Field(description="Why, in one or two plain sentences")
    payment_ids: list[int] = Field(description="The payments that show it")


class Review(BaseModel):
    """What the skeptic thinks of the investigator's report."""

    checks: list[Check]
    missed: list[Finding] = Field(description="Stronger signs of laundering that the investigator missed. Usually empty")
    strongest_point: str = Field(description="The best argument for the customer, in one or two plain sentences")
    recommendation: Literal["escalate", "close"]


class RuleQuote(BaseModel):
    rule_id: str = Field(description="The rule_id exactly as shown in a search result")
    quote: str = Field(description="One or two sentences copied word for word from that rule's text")
    why: str = Field(description="In one plain sentence: what this means for this case")


class RuleNotes(BaseModel):
    """What the UAE rules say about a case that goes to a specialist."""

    warning_signs: list[RuleQuote] = Field(description="Official warning signs that these payments match. Empty if none really match")
    duties: list[RuleQuote] = Field(description="What the bank must do now, the most urgent first. At most 4")


def unproven_findings(report: Report, seen_payment_ids: set[int]) -> list[Finding]:
    """Findings with no payment ids, or with ids the agent never saw in a tool result."""
    return [f for f in report.findings if not f.payment_ids or not set(f.payment_ids) <= seen_payment_ids]
