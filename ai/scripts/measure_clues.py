"""Is a clue that sounds suspicious really a sign of laundering? Measured on all accounts except our cases and their rings.

This corrected our instructions: the agents treated a burst of one-time payers within minutes, and partners who deal with each
other, as signs of laundering. In this data the first is a sign of an ordinary customer, and the second says little about a
customer who is paid. Only for a customer who pays several accounts once is a shared next account a mild sign.
IBM's data is made by a program, so a real bank would have to measure this again on its own customers.

Run from the ai/ folder:  uv run python scripts/measure_clues.py
"""

import json
from pathlib import Path

import polars as pl
from prepare_data import load_payments, one_time_payments
from train_risk import describe_accounts, rings


def main() -> None:
    df = load_payments()
    ring_of = rings(df.filter(pl.col("laundering") == 1))
    touching = df.filter(pl.col("from_account").is_in(list(ring_of)) | pl.col("to_account").is_in(list(ring_of)))
    unclear = (set(touching["from_account"]) | set(touching["to_account"])) - set(ring_of)
    ours = {c["account"] for c in json.loads(Path("evals/answers.json").read_text())}
    our_rings = {ring_of[a] for a in ours if a in ring_of}
    skip = ours | unclear | {a for a, ring in ring_of.items() if ring in our_rings}
    accounts = describe_accounts(df).filter(~pl.col("account").is_in(list(skip)) & (pl.col("laundering") != 1))
    once = one_time_payments(df).join(accounts.select("account"), on="account", how="semi")
    links = pl.concat([df.select(pl.col(a).alias("partner"), pl.col(b).alias("third"))
                       for a, b in (("from_account", "to_account"), ("to_account", "from_account"))]).unique()
    met = once.select("account", "partner", "side").join(links, on="partner").filter(pl.col("third") != pl.col("account"))
    shared = met.group_by("account", "side", "third").agg(pl.col("partner").n_unique().alias("n")).group_by("account", "side").agg(pl.col("n").max().alias("shared"))
    mine = once.select("account", "partner").unique()
    direct = mine.join(links, on="partner").join(mine.rename({"partner": "third"}), on=["account", "third"]).group_by("account").len("direct")
    result = {}
    for side, words in (("received", "paid by 3+ one-time partners"), ("sent", "paid 3+ one-time partners")):
        group = (accounts.filter(pl.col(f"{side}_once") >= 3).join(direct, on="account", how="left")
                 .join(shared.filter(pl.col("side") == side).drop("side"), on="account", how="left").fill_null(0))
        for label, rows in (("laundering", group.filter(pl.col("laundering") >= 2)), ("ordinary", group.filter(pl.col("laundering") == 0))):
            result[f"{words}, {label}"] = {
                "accounts": rows.height, "all_within_an_hour": round(float((rows[f"{side}_span"] <= 60).mean()), 3),
                "two_partners_pay_each_other": round(float((rows["direct"] > 0).mean()), 3),
                "three_partners_share_another_account": round(float((rows["shared"] >= 3).mean()), 3)}
    print(json.dumps(result, indent=1))
    Path("evals/results/clues.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
