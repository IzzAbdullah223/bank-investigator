"""Measure what accounts that trigger our alert rule usually look like, and save it for the agent.

No answers are used, and our 60 cases are left out.
Run from the ai/ folder:  uv run python scripts/measure_normal.py
"""

import json
from pathlib import Path

import polars as pl
from prepare_data import account_stats, load_payments, one_time_payments, passed_on

ACCOUNTS = 10_000


def main() -> None:
    df = load_payments()
    cases = [c["account"] for c in json.loads(Path("evals/answers.json").read_text())]
    accounts = account_stats(df).filter(~pl.col("account").is_in(cases)).sort("account").sample(ACCOUNTS, seed=1)["account"]
    # An account's usual currency is the one in most of its payments.
    usual = (
        pl.concat([df.select(pl.col(me).alias("account"), "currency") for me in ("from_account", "to_account")])
        .group_by("account", "currency").len().sort("len", "currency", descending=True).unique("account", keep="first")
        .select("account", pl.col("currency").alias("usual"))
    )
    once = one_time_payments(df).join(accounts.to_frame("account"), on="account", how="semi").join(usual, on="account")

    def spread(rows: pl.DataFrame) -> dict[str, float]:
        """For each number n: the share of accounts that have n or more."""
        counts = accounts.to_frame("account").join(rows.group_by("account").len(), on="account", how="left").fill_null(0)["len"]
        return {str(n): round(float((counts >= n).mean()), 4) for n in range(1, 11)}

    result = {
        "accounts_measured": ACCOUNTS,
        "one_time_partners": spread(once),
        "one_time_received": spread(once.filter(pl.col("side") == "received")),
        "one_time_sent": spread(once.filter(pl.col("side") == "sent")),
        "one_time_in_other_currency": spread(once.filter(pl.col("currency") != pl.col("usual"))),
        "one_time_money_passed_on": spread(passed_on(once)),
    }
    Path("investigator/normal.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
