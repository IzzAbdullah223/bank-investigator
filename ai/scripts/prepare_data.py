"""Pick the investigation cases from the IBM data and load them into Postgres.

Rules that keep the test honest:
- The answer (laundering or not) is never written to the database. It goes to evals/answers.json.
- Payment type is dropped: 87% of laundering payments are ACH, so it would give the answer away.
- Payments after 10 Sep are dropped: normal activity stops there, so the date would give it away.
- Guilty and innocent cases trigger the same alert rule and have a similar number and size of payments.
- Two out of three innocent cases fool the best simple rule we found: "3+ one-time partners, or one-time money passed on".
  In the full data about 4 in 5 accounts that this rule flags are innocent, so the cases must contain them.

Run from the ai/ folder:  uv run python scripts/prepare_data.py --load
"""

import json
import random
import re
import sys
from pathlib import Path

import polars as pl
import psycopg
from dotenv import dotenv_values

DATA = Path("../data")
CASES_PER_GROUP = 30
DEV_PER_GROUP = 10
LARGE_USD = 5000
MIN_LARGE = 4  # alert rule: at least this many large payments in, or out
MAX_PARTNERS = 60  # bigger accounts are hubs (shops, exchanges): do not follow money through them
STEPS = 3
CHAIN_STEPS = 8
MIN_CHAIN_USD = 300
random.seed(7)


def in_words(count: int) -> str:
    return f"{count} payment" if count == 1 else f"{count} payments"


def load_payments() -> pl.DataFrame:
    names = ["paid_at", "from_bank", "from_account", "to_bank", "to_account", "received",
             "received_currency", "amount", "currency", "format", "laundering"]
    text = {name: pl.String for name in ["from_bank", "from_account", "to_bank", "to_account"]}
    df = pl.read_csv(DATA / "HI-Small_Trans.csv", has_header=False, skip_rows=1,
                     new_columns=names, schema_overrides=text)
    df = df.filter(pl.col("paid_at") < "2022/09/11")
    df = df.with_columns(pl.col("paid_at").str.to_datetime("%Y/%m/%d %H:%M"))
    # Exchange rates come from the data itself: payments that were converted to US dollars.
    rates = (
        df.filter((pl.col("currency") != pl.col("received_currency"))
                  & (pl.col("received_currency") == "US Dollar") & (pl.col("amount") > 10))
        .group_by("currency").agg((pl.col("received") / pl.col("amount")).median().alias("rate"))
    )
    df = df.join(rates, on="currency", how="left")
    df = df.with_columns((pl.col("amount") * pl.col("rate").fill_null(1.0)).round(2).alias("usd"))
    # Money moved to yourself, and reinvestments, say nothing about who you pay.
    return df.filter((pl.col("from_account") != pl.col("to_account")) & (pl.col("format") != "Reinvestment"))


def account_stats(df: pl.DataFrame) -> pl.DataFrame:
    def side(me: str, other: str, name: str) -> pl.DataFrame:
        return df.group_by(me).agg(
            pl.col(other).n_unique().alias(f"{name}_partners"),
            pl.len().alias(f"{name}_count"),
            (pl.col("usd") > LARGE_USD).sum().alias(f"{name}_large"),
            pl.col("usd").sum().alias(f"{name}_usd"),
            pl.col("laundering").sum().alias(f"{name}_bad"),
        ).rename({me: "account"})

    stats = side("from_account", "to_account", "out").join(
        side("to_account", "from_account", "in"), on="account", how="full", coalesce=True
    ).fill_null(0)
    return stats.filter(
        ((pl.col("in_large") >= MIN_LARGE) | (pl.col("out_large") >= MIN_LARGE))
        & (pl.col("in_partners") + pl.col("out_partners") <= MAX_PARTNERS)
    )


def labeled_cases() -> list[tuple[str, list[list[str]]]]:
    text = (DATA / "HI-Small_Patterns.txt").read_text()
    found = re.findall(r"BEGIN LAUNDERING ATTEMPT - ([A-Z\-]+)[^\n]*\n(.*?)\nEND", text, re.S)
    return [(shape, [line.split(",") for line in body.split("\n")]) for shape, body in found]


def pick_guilty(stats: pl.DataFrame, count: int = CASES_PER_GROUP, skip: frozenset[str] = frozenset()) -> list[dict]:
    """One account from each labeled laundering case. `skip`: accounts whose whole case was used before."""
    triggered = {row["account"]: row for row in stats.iter_rows(named=True)}
    by_shape: dict[str, list[dict]] = {}
    for shape, rows in labeled_cases():
        rows = [r for r in rows if r[0] < "2022/09/11" and r[2] != r[4]]
        if len(rows) < 5 or skip & {a for r in rows for a in (r[2], r[4])}:
            continue
        counts: dict[str, int] = {}
        for r in rows:
            counts[r[2]] = counts.get(r[2], 0) + 1
            counts[r[4]] = counts.get(r[4], 0) + 1
        options = [a for a, n in counts.items() if a in triggered and n >= 2]
        if options:
            subject = max(options, key=lambda a: (counts[a], a))
            by_shape.setdefault(shape, []).append({**triggered[subject], "shape": shape})
    print("usable guilty cases:", {shape: len(cases) for shape, cases in by_shape.items()})
    # Take turns between shapes so no single shape dominates.
    picked, used = [], set()
    for cases in by_shape.values():
        random.shuffle(cases)
    while len(picked) < count and any(by_shape.values()):
        for cases in by_shape.values():
            if cases and len(picked) < count:
                case = cases.pop()
                if case["account"] not in used:
                    used.add(case["account"])
                    picked.append(case)
    return picked


def one_time_payments(df: pl.DataFrame) -> pl.DataFrame:
    """Payments with a partner the account dealt with only once (payments of MIN_CHAIN_USD or more)."""
    df = df.filter(pl.col("usd") >= MIN_CHAIN_USD)
    return pl.concat([
        df.select(pl.col(me).alias("account"), pl.col(other).alias("partner"), "paid_at", "usd", "currency", pl.lit(side).alias("side"))
        for me, other, side in (("from_account", "to_account", "sent"), ("to_account", "from_account", "received"))
    ]).filter(pl.len().over("account", "partner") == 1)


def passed_on(once: pl.DataFrame) -> pl.DataFrame:
    """One-time money that left again within 96 hours, in a similar amount, to another one-time partner."""
    minutes = (pl.col("paid_at_right") - pl.col("paid_at")).dt.total_minutes()
    return once.filter(pl.col("side") == "received").join(once.filter(pl.col("side") == "sent"), on="account").filter(
        (minutes > 0) & (minutes <= 96 * 60) & (pl.col("usd_right") / pl.col("usd")).is_between(0.75, 1.25)
    ).unique(["account", "partner"])


def pick_innocent(df: pl.DataFrame, stats: pl.DataFrame, guilty: list[dict], skip: frozenset[str] = frozenset()) -> list[dict]:
    bad = df.filter(pl.col("laundering") == 1)
    bad_accounts = set(bad["from_account"]) | set(bad["to_account"])
    near_bad = df.filter(pl.col("from_account").is_in(list(bad_accounts)) | pl.col("to_account").is_in(list(bad_accounts)))
    excluded = bad_accounts | set(near_bad["from_account"]) | set(near_bad["to_account"]) | skip
    pool = stats.filter(~pl.col("account").is_in(list(excluded)))
    print("innocent accounts to choose from:", pool.height)
    keys = ["in_partners", "out_partners", "in_count", "out_count", "in_usd", "out_usd"]
    once = one_time_payments(df)
    pool = (pool.join(once.group_by("account").len("one_time"), on="account", how="left")
            .join(passed_on(once).group_by("account").len("passed_on"), on="account", how="left").fill_null(0))
    fools_the_rule = (pl.col("one_time") >= 3) | (pl.col("passed_on") >= 1)
    print("innocent accounts that fool the rule:", pool.filter(fools_the_rule).height)
    picked, used = [], set()
    for number, case in enumerate(guilty):  # find the most similar innocent account for each guilty one
        hard = number % 3 != 0
        choices = pool.filter(fools_the_rule if hard else ~fools_the_rule)
        distance = pl.sum_horizontal([((pl.col(k) + 1).log() - pl.lit(case[k] + 1).log()).abs() for k in keys])
        for row in choices.with_columns(distance.alias("d")).sort("d", "account").head(80).iter_rows(named=True):
            if row["account"] not in used:
                used.add(row["account"])
                picked.append({**row, "shape": None, "hard": hard})
                break
    return picked


def accounts_on_money_chains(df: pl.DataFrame, subjects: list[str], small: pl.DataFrame) -> set[str]:
    """Accounts reached by similar-sized payments, CHAIN_STEPS forward and backward in time.

    Long loops leave the STEPS neighbourhood. The same rule runs for guilty and innocent subjects.
    """
    large_enough = df.filter(pl.col("usd") >= MIN_CHAIN_USD).with_row_index("row")
    found: set[str] = set()
    for near, far, sign in (("from_account", "to_account", 1), ("to_account", "from_account", -1)):
        steps = large_enough.select("row", pl.col(near).alias("near"), pl.col(far).alias("far"), "paid_at", "usd")
        layer = steps.filter(pl.col("near").is_in(subjects))
        seen = layer.select("row")
        for _ in range(CHAIN_STEPS):
            found |= set(layer["far"])
            before = layer.select(pl.col("far").alias("near"), pl.col("paid_at").alias("t"), pl.col("usd").alias("u"))
            hours = (pl.col("paid_at") - pl.col("t")).dt.total_minutes() * sign / 60
            layer = (
                steps.join(before.join(small, left_on="near", right_on="a", how="semi"), on="near")
                .filter((hours > 0) & (hours <= 96) & (pl.col("usd") / pl.col("u")).is_between(0.75, 1.25))
                .select(steps.columns).unique("row").join(seen, on="row", how="anti")
            )
            seen = pl.concat([seen, layer.select("row")])
    return found & set(small["a"])


def payments_around(df: pl.DataFrame, subjects: list[str]) -> tuple[pl.DataFrame, set[str]]:
    """All payments of every account within STEPS of a subject, without going through hubs."""
    partners = pl.concat([
        df.select(pl.col("from_account").alias("a"), pl.col("to_account").alias("b")),
        df.select(pl.col("to_account").alias("a"), pl.col("from_account").alias("b")),
    ]).unique()
    small = partners.group_by("a").len().filter(pl.col("len") <= MAX_PARTNERS).select("a")
    partners = partners.join(small, on="a")
    small_set = set(small["a"])
    full, layer = set(subjects), set(subjects)
    for _ in range(STEPS):
        reached = set(partners.filter(pl.col("a").is_in(list(layer)))["b"])
        layer = {a for a in reached if a in small_set} - full
        full |= layer
    full |= accounts_on_money_chains(df, subjects, small)
    rows = df.filter(pl.col("from_account").is_in(list(full)) | pl.col("to_account").is_in(list(full)))
    return rows.sort("paid_at", "from_account", "to_account", "amount"), full


def load_database(payments: pl.DataFrame, full: set[str], alerts: list[tuple]) -> None:
    seen = set(payments["from_account"]) | set(payments["to_account"])
    info = pl.read_csv(DATA / "HI-Small_accounts.csv", infer_schema=False).unique("Account Number", keep="first", maintain_order=True)
    names = {r["Account Number"]: r for r in info.iter_rows(named=True) if r["Account Number"] in seen}
    with psycopg.connect(dotenv_values(".env")["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(Path("scripts/schema.sql").read_text())
        cur.execute(Path("scripts/app_tables.sql").read_text())
        with cur.copy("COPY accounts (id, bank_name, owner_id, owner_name, complete) FROM STDIN") as copy:
            for account in sorted(seen):
                row = names.get(account, {})
                copy.write_row((account, row.get("Bank Name"), row.get("Entity ID"), row.get("Entity Name"), account in full))
        columns = ["paid_at", "from_account", "to_account", "amount", "currency", "usd"]
        with cur.copy(f"COPY payments ({', '.join(columns)}) FROM STDIN") as copy:
            for row in payments.select(columns).iter_rows():
                copy.write_row(row)
        cur.executemany("INSERT INTO alerts (id, account_id, reason, demo) VALUES (%s, %s, %s, %s)", alerts)
        cur.execute("SELECT pg_size_pretty(pg_database_size(current_database()))")
        print("database size:", cur.fetchone()[0])


def label_evidence(df: pl.DataFrame) -> None:
    """Add the ids of each guilty account's laundering payments to the answers, to check the agent's reasons."""
    path = Path("evals/answers.json")
    answers = json.loads(path.read_text())
    bad = df.filter(pl.col("laundering") == 1)
    with psycopg.connect(dotenv_values(".env")["DATABASE_URL"]) as conn:
        for case in answers:
            mine = bad.filter((pl.col("from_account") == case["account"]) | (pl.col("to_account") == case["account"]))
            ids = []
            for r in mine.iter_rows(named=True):
                found = conn.execute(
                    "SELECT id FROM payments WHERE from_account = %s AND to_account = %s AND paid_at = %s AND amount = %s",
                    (r["from_account"], r["to_account"], r["paid_at"], round(r["amount"], 2))).fetchall()
                ids += [row[0] for row in found]
            case["laundering_payment_ids"] = sorted(set(ids))
    path.write_text(json.dumps(answers, indent=1))


def main() -> None:
    df = load_payments()
    stats = account_stats(df)
    guilty = pick_guilty(stats)
    innocent = pick_innocent(df, stats, guilty)
    print("picked:", len(guilty), "guilty,", len(innocent), "innocent")
    for name, group in (("guilty", guilty), ("innocent", innocent)):
        middle = {k: round(float(pl.Series([c[k] for c in group]).median()), 1)
                  for k in ["in_partners", "out_partners", "in_count", "out_count", "in_usd", "out_usd"]}
        print(f"  {name:8} median:", middle)

    cases = [{**c, "guilty": True, "split": "dev" if i < DEV_PER_GROUP else "test"} for i, c in enumerate(guilty)]
    cases += [{**c, "guilty": False, "split": "dev" if i < DEV_PER_GROUP else "test"} for i, c in enumerate(innocent)]
    random.shuffle(cases)
    alerts, answers = [], []
    for number, case in enumerate(cases, start=1):
        reason = (f"{in_words(case['in_large'])} in and {in_words(case['out_large'])} out "
                  f"above ${LARGE_USD:,} between 1 and 10 Sep 2022.")
        alerts.append((number, case["account"], reason, case["split"] == "dev"))
        answers.append({"alert_id": number, "account": case["account"], "guilty": case["guilty"],
                        "shape": case["shape"], "hard": case.get("hard", False), "split": case["split"]})
    payments, full = payments_around(df, [c["account"] for c in cases])
    print("payments to load:", payments.height, "| accounts with full history:", len(full))
    if "--load" in sys.argv:
        load_database(payments, full, alerts)
        Path("evals/answers.json").write_text(json.dumps(answers, indent=1))
        print("loaded", len(alerts), "alerts")
    if "--load" in sys.argv or "--label" in sys.argv:
        label_evidence(df)


if __name__ == "__main__":
    main()
