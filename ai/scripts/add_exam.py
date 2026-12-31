"""Add a second exam: 40 new cases, picked exactly like the first ones, from laundering cases that were never used.

The first exam failed, and its cases have been studied since. So the improved team needs cases that nobody has seen.
Nothing that is already in the database changes: saved investigations point to payment ids.

Run from the ai/ folder, once, before train_risk.py:  uv run python scripts/add_exam.py [--load]
"""

import json
import random
import sys
from pathlib import Path

import polars as pl
import psycopg
from dotenv import dotenv_values
from prepare_data import DATA, LARGE_USD, account_stats, in_words, label_evidence, load_payments, payments_around, pick_guilty, pick_innocent

PER_GROUP = 20
ANSWERS = Path("evals/answers.json")


def main() -> None:
    old = json.loads(ANSWERS.read_text())
    assert len(old) == 60, "the second exam was already added"
    random.seed(2027)
    skip = frozenset(c["account"] for c in old)
    df = load_payments()
    stats = account_stats(df)
    guilty = pick_guilty(stats, PER_GROUP, skip)
    innocent = pick_innocent(df, stats, guilty, skip)
    cases = [c | {"guilty": True} for c in guilty] + [c | {"guilty": False} for c in innocent]
    random.shuffle(cases)
    print("picked", len(guilty), "guilty and", len(innocent), "innocent, of which", sum(c["hard"] for c in innocent), "fool the simple rule")
    payments, full = payments_around(df, [c["account"] for c in cases])

    with psycopg.connect(dotenv_values(".env")["DATABASE_URL"]) as conn, conn.cursor() as cur:
        known = {row[0] for row in cur.execute("SELECT id FROM accounts")}
        complete = [row[0] for row in cur.execute("SELECT id FROM accounts WHERE complete")]
        # Every payment of a complete account is already loaded, so only payments between other accounts can be new.
        candidates = payments.filter(~pl.col("from_account").is_in(complete) & ~pl.col("to_account").is_in(complete))
        accounts = sorted((set(payments["from_account"]) | set(payments["to_account"])) - known)
        print("new payments:", candidates.height, "| new accounts:", len(accounts))
        if "--load" not in sys.argv:
            return
        info = pl.read_csv(DATA / "HI-Small_accounts.csv", infer_schema=False).unique("Account Number", keep="first", maintain_order=True)
        names = {r["Account Number"]: r for r in info.iter_rows(named=True)}
        with cur.copy("COPY accounts (id, bank_name, owner_id, owner_name, complete) FROM STDIN") as copy:
            for a in accounts:
                row = names.get(a, {})
                copy.write_row((a, row.get("Bank Name"), row.get("Entity ID"), row.get("Entity Name"), a in full))
        cur.execute("UPDATE accounts SET complete = true WHERE id = ANY(%s)", (sorted(full),))
        columns = ["paid_at", "from_account", "to_account", "amount", "currency", "usd"]
        with cur.copy(f"COPY payments ({', '.join(columns)}) FROM STDIN") as copy:
            for row in candidates.select(columns).iter_rows():
                copy.write_row(row)
        new = []
        for number, case in enumerate(cases, start=len(old) + 1):
            reason = f"{in_words(case['in_large'])} in and {in_words(case['out_large'])} out above ${LARGE_USD:,} between 1 and 10 Sep 2022."
            cur.execute("INSERT INTO alerts (id, account_id, reason, demo) VALUES (%s, %s, %s, false)", (number, case["account"], reason))
            new.append({"alert_id": number, "account": case["account"], "guilty": case["guilty"], "shape": case["shape"],
                        "hard": case.get("hard", False), "split": "exam2"})
        print("database size:", cur.execute("SELECT pg_size_pretty(pg_database_size(current_database()))").fetchone()[0])
    ANSWERS.write_text(json.dumps(old + new, indent=1))
    label_evidence(df)


if __name__ == "__main__":
    main()
