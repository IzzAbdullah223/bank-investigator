"""The risk model's opinion of an account. The scores were calculated earlier by scripts/train_risk.py."""

from .db import query


def percent(share: float) -> str:
    return "fewer than 0.1%" if share < 0.001 else f"{share:.1%}"


def risk_score(account_id: str) -> dict:
    rows = query("SELECT * FROM risk_scores WHERE account_id = %s", (account_id,))
    if not rows:
        return {"account": account_id, "level": "not scored", "why": "Too few large payments, or too many partners, for the risk model."}
    row = rows[0]
    return {"account": account_id, "level": row["level"], "main_reasons": row["reasons"],
            "ordinary_accounts_that_score_this_high": percent(row["ordinary_share"]),
            "known_laundering_accounts_that_score_this_high": percent(row["guilty_share"])}


def in_words(score: dict) -> str:
    """The score as text for the agents."""
    if score["level"] == "not scored":
        return "Risk model: not scored."
    reasons = "; ".join(score["main_reasons"]) or "nothing stands out"
    return (f"Risk model: {score['level'].upper()}. Of ordinary accounts with this kind of alert, {score['ordinary_accounts_that_score_this_high']} score "
            f"this high or higher; of known laundering accounts, {score['known_laundering_accounts_that_score_this_high']} do. What raises the score: {reasons}.")
