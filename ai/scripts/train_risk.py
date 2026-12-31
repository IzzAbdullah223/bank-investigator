"""Train the risk model on the full IBM data and save a score for every account in the database.

This is traditional machine learning, not a language model: 38 numbers about an account go in, one risk score comes out.
The agents are good at explaining payments, but they guess how rare something is. This model has measured it.

What keeps it honest:
- All our cases are left out of the training, together with every account in the same laundering ring.
- Payment type and dates are not used, because they give the answer away in this data set.
- Every number printed here comes from accounts the model had not seen (cross-validation). Rings are never split.
- It never prints how it does on our cases: the exam does that.

Run from the ai/ folder:  uv run python scripts/train_risk.py [--load]
"""

import json
import sys
from pathlib import Path

import numpy as np
import polars as pl
import psycopg
from dotenv import dotenv_values
from prepare_data import MIN_CHAIN_USD, account_stats, load_payments, one_time_payments, passed_on
from psycopg.types.json import Jsonb
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

CATCH_HIGH = 0.80  # "high" starts where 80% of known laundering accounts are caught
CATCH_LOW = 0.85  # "low" is where ordinary accounts become more common than laundering ones: 15% of launderers still score this low
GROUPS = {  # what people read -> the numbers behind it
    "the number and size of its payments": ["out_partners", "out_count", "out_large", "out_usd", "in_partners", "in_count", "in_large", "in_usd"],
    "how many accounts paid it only once, and how close together in time": ["received_once", "received_span", "received_gap"],
    "how many accounts it paid only once, and how close together in time": ["sent_once", "sent_span", "sent_gap"],
    "the amounts of its one-time payments": [f"{s}_{x}" for s in ("received", "sent") for x in ("uneven", "middle", "total")],
    "the currencies of its one-time payments": [f"{s}_{x}" for s in ("received", "sent") for x in ("unusual_currency", "currencies")],
    "what its one-time partners do themselves": [f"{s}_partner_{x}" for s in ("received", "sent") for x in ("once_out", "once_in", "partners", "fewest", "payments")],
    "one-time money passed on in a similar amount": ["passed", "passed_minutes", "passed_difference", "passed_currency"],
}
NUMBERS = [name for names in GROUPS.values() for name in names]


def describe_accounts(df: pl.DataFrame) -> pl.DataFrame:
    """One row of numbers for every account that triggers our alert rule."""
    stats, once = account_stats(df), one_time_payments(df)
    links = pl.concat([df.select(pl.col(a).alias("account"), pl.col(b).alias("other"), "currency")
                       for a, b in (("from_account", "to_account"), ("to_account", "from_account"))])
    usual = (links.group_by("account", "currency").len().sort("len", "currency", descending=True).unique("account", keep="first")
             .select("account", pl.col("currency").alias("usual")))
    partner_facts = links.group_by("account").agg(pl.col("other").n_unique().alias("partners"), pl.len().alias("payments")).join(
        once.group_by("account").agg((pl.col("side") == "sent").sum().alias("once_out"), (pl.col("side") == "received").sum().alias("once_in")),
        on="account", how="left").fill_null(0)
    rows = (once.join(stats.select("account"), on="account", how="semi").join(usual, on="account")
            .join(partner_facts.rename({"account": "partner"}), on="partner"))
    table = stats
    for side in ("received", "sent"):
        table = table.join(rows.filter(pl.col("side") == side).sort("paid_at").group_by("account").agg(
            pl.len().alias("once"), (pl.col("paid_at").max() - pl.col("paid_at").min()).dt.total_minutes().alias("span"),
            pl.col("paid_at").diff().dt.total_minutes().median().alias("gap"),
            (pl.col("usd").std() / pl.col("usd").mean()).alias("uneven"), pl.col("usd").median().alias("middle"), pl.col("usd").sum().alias("total"),
            (pl.col("currency") != pl.col("usual")).sum().alias("unusual_currency"), pl.col("currency").n_unique().alias("currencies"),
            pl.col("once_out").mean().alias("partner_once_out"), pl.col("once_in").mean().alias("partner_once_in"),
            pl.col("partners").mean().alias("partner_partners"), pl.col("partners").min().alias("partner_fewest"), pl.col("payments").mean().alias("partner_payments"),
        ).select("account", pl.exclude("account").name.prefix(f"{side}_")), on="account", how="left")
    table = table.join(passed_on(once).group_by("account").agg(
        pl.len().alias("passed"), (pl.col("paid_at_right") - pl.col("paid_at")).dt.total_minutes().min().alias("passed_minutes"),
        (pl.col("usd_right") / pl.col("usd") - 1).abs().min().alias("passed_difference"),
        (pl.col("currency") != pl.col("currency_right")).sum().alias("passed_currency")), on="account", how="left")
    return table.with_columns(pl.col("received_once", "sent_once", "passed").fill_null(0)).with_columns(
        (pl.col("out_bad") + pl.col("in_bad")).alias("laundering"),
        ((pl.col("received_once") + pl.col("sent_once") >= 3) | (pl.col("passed") >= 1)).alias("fools_rule")).sort("account")


def rings(bad: pl.DataFrame) -> dict[str, str]:
    """Account -> the name of its laundering ring. Accounts that sent laundering money to each other share a ring."""
    leader: dict[str, str] = {}

    def find(a: str) -> str:
        leader.setdefault(a, a)
        while leader[a] != a:
            leader[a] = leader[leader[a]]
            a = leader[a]
        return a

    for a, b in bad.select("from_account", "to_account").iter_rows():
        leader[find(a)] = find(b)
    return {a: find(a) for a in list(leader)}


def new_model() -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, l2_regularization=1, class_weight="balanced", random_state=0)


def numbers(table: pl.DataFrame) -> np.ndarray:
    return table.select(NUMBERS).to_numpy().astype(float)


def reasons(model: HistGradientBoostingClassifier, x: np.ndarray, ordinary: np.ndarray) -> list[list[str]]:
    """Which groups of numbers raise the score, the strongest first.

    Two questions for each group: how much does the score fall if this account had ordinary numbers there, and how much does an
    ordinary account's score rise if it had this account's numbers there? One alone is not enough: when several things are wrong,
    fixing a single one barely changes the score.
    """
    def score(rows: np.ndarray) -> np.ndarray:
        return model.decision_function(rows)

    pull = {}
    for label, names in GROUPS.items():
        columns = [NUMBERS.index(n) for n in names]
        total = np.zeros(len(x))
        for example in ordinary:
            without = x.copy()
            without[:, columns] = example[columns]
            only_this = np.tile(example, (len(x), 1))
            only_this[:, columns] = x[:, columns]
            total += (score(x) - score(without)) + (score(only_this) - score(example[None, :]))
        pull[label] = total / (2 * len(ordinary))
    return [[label for label in sorted(pull, key=lambda name: -pull[name][i])[:3] if pull[label][i] > 0.5] for i in range(len(x))]


def main() -> None:
    df = load_payments()
    table = describe_accounts(df)
    bad = df.filter(pl.col("laundering") == 1)
    ring_of = rings(bad)
    touching = df.filter(pl.col("from_account").is_in(list(ring_of)) | pl.col("to_account").is_in(list(ring_of)))
    unclear = (set(touching["from_account"]) | set(touching["to_account"])) - set(ring_of)  # deals with a launderer: guilty or not?
    ours = {c["account"] for c in json.loads(Path("evals/answers.json").read_text())}
    our_rings = {ring_of[a] for a in ours if a in ring_of}
    table = table.with_columns(pl.Series("ring", [ring_of.get(a, a) for a in table["account"]]))
    train = table.filter(~pl.col("account").is_in(list(ours)) & ~pl.col("ring").is_in(list(our_rings))
                         & ((pl.col("laundering") >= 2) | ((pl.col("laundering") == 0) & ~pl.col("account").is_in(list(unclear)))))
    x, guilty = numbers(train), (train["laundering"] >= 2).to_numpy()
    print(f"trained on {len(guilty):,} accounts, {guilty.sum()} of them laundering, {len(NUMBERS)} numbers each")

    unseen = np.zeros(len(guilty))
    for known, rest in StratifiedGroupKFold(5, shuffle=True, random_state=0).split(x, guilty, train["ring"].to_numpy()):
        unseen[rest] = new_model().fit(x[known], guilty[known]).decision_function(x[rest])
    tricky = train["fools_rule"].to_numpy()
    high, low = np.quantile(unseen[guilty], 1 - CATCH_HIGH), np.quantile(unseen[guilty], 1 - CATCH_LOW)

    def measure(alarm: np.ndarray) -> dict:
        return {"guilty_caught": round(float(alarm[guilty].mean()), 3), "innocent_cleared": round(float(1 - alarm[~guilty].mean()), 3),
                "tricky_innocent_cleared": round(float(1 - alarm[~guilty & tricky].mean()), 3), "alarms_that_are_right": round(float(guilty[alarm].mean()), 3)}

    result = {"accounts": len(guilty), "guilty": int(guilty.sum()), "numbers": len(NUMBERS), "auc": round(float(roc_auc_score(guilty, unseen)), 3),
              "model_high": measure(unseen >= high), "model_high_or_medium": measure(unseen >= low), "simple_rule": measure(tricky)}
    print(json.dumps(result, indent=1))
    Path("evals/results/risk-model.json").write_text(json.dumps(result, indent=1))

    if "--load" not in sys.argv:
        return
    model = new_model().fit(x, guilty)
    with psycopg.connect(dotenv_values(".env")["DATABASE_URL"]) as conn, conn.cursor() as cur:
        loaded = {row[0] for row in cur.execute("SELECT id FROM accounts")}
        wanted = table.filter(pl.col("account").is_in(list(loaded)))
        own = numbers(wanted)
        scores = model.decision_function(own)
        # An account the model was trained on gets the score from when it was unseen.
        earlier = dict(zip(train["account"], unseen))
        scores = np.array([earlier.get(a, s) for a, s in zip(wanted["account"], scores)])
        ordinary = x[~guilty][np.random.default_rng(0).choice((~guilty).sum(), 60, replace=False)]
        why = reasons(model, own, ordinary)
        cur.execute(Path("scripts/risk_scores.sql").read_text())
        innocent_sorted, guilty_sorted = np.sort(unseen[~guilty]), np.sort(unseen[guilty])
        with cur.copy("COPY risk_scores (account_id, level, ordinary_share, guilty_share, reasons) FROM STDIN") as copy:
            for account, score, because in zip(wanted["account"], scores, why):
                level = "high" if score >= high else "medium" if score >= low else "low"
                ordinary_share = 1 - np.searchsorted(innocent_sorted, score) / len(innocent_sorted)
                guilty_share = 1 - np.searchsorted(guilty_sorted, score) / len(guilty_sorted)
                copy.write_row((account, level, round(float(ordinary_share), 4), round(float(guilty_share), 4), Jsonb(because)))
        missing = ours - set(wanted["account"])
    print("saved scores for", wanted.height, "accounts | our cases without a score:", len(missing))


if __name__ == "__main__":
    main()
