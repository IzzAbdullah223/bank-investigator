"""Plain code that does the exact work: totals, tracing and loops. No AI in this file."""

import json
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from .db import query

SMALL_PAYMENT_USD = 300
FOLLOW_WITHIN = timedelta(hours=96)
HUB_PARTNERS = 60
SAME_MONEY = (0.75, 1.25)  # how similar two payments must be to count as "maybe the same money"


def show(p: dict) -> dict:
    """A payment as the agent sees it."""
    return {
        "payment_id": p["id"],
        "time": p["paid_at"].strftime("%Y-%m-%d %H:%M"),
        "from": p["from_account"],
        "to": p["to_account"],
        "amount": f"{p['amount']:,.2f} {p['currency']}",
        "usd": round(float(p["usd"]), 2),
    }


def account_overview(account_id: str) -> dict:
    rows = query("SELECT * FROM accounts WHERE id = %s", (account_id,))
    if not rows:
        return {"error": f"No account {account_id}. Use an account id you have seen in a result."}
    account = rows[0]
    totals = query(
        """SELECT CASE WHEN to_account = %(a)s THEN 'received' ELSE 'sent' END AS direction,
                  count(*) AS payments,
                  count(DISTINCT CASE WHEN to_account = %(a)s THEN from_account ELSE to_account END) AS other_accounts,
                  round(sum(usd))::float AS total_usd, round(max(usd))::float AS largest_usd,
                  round((percentile_cont(0.5) WITHIN GROUP (ORDER BY usd))::numeric)::float AS middle_usd,
                  array_agg(DISTINCT currency) AS currencies,
                  to_char(min(paid_at), 'YYYY-MM-DD HH24:MI') AS first, to_char(max(paid_at), 'YYYY-MM-DD HH24:MI') AS last
           FROM payments WHERE from_account = %(a)s OR to_account = %(a)s GROUP BY 1""",
        {"a": account_id},
    )
    owned = query("SELECT id FROM accounts WHERE owner_id = %s AND id <> %s ORDER BY id LIMIT 20", (account["owner_id"], account_id))
    return {
        "account": account_id,
        "bank": account["bank_name"],
        "owner": account["owner_name"],
        "other_accounts_of_same_owner": [r["id"] for r in owned],
        "history_complete": account["complete"],
        "activity": {t.pop("direction"): t for t in totals},
    }


def list_payments(account_id: str, direction: str, min_usd: float = 0, limit: int = 40) -> dict:
    column = {"received": "to_account", "sent": "from_account"}[direction]
    rows = query(
        f"SELECT *, count(*) OVER () AS total FROM payments WHERE {column} = %s AND usd >= %s ORDER BY usd DESC, id LIMIT %s",
        (account_id, min_usd, min(limit, 60)),
    )
    total = rows[0]["total"] if rows else 0
    rows.sort(key=lambda p: (p["paid_at"], p["id"]))
    return {"total_matching": total, "shown": len(rows), "payments": [show(p) for p in rows]}


def payments_of(accounts: list[str], column: str, min_usd: float = SMALL_PAYMENT_USD) -> dict[str, list[dict]]:
    grouped = defaultdict(list)
    if accounts:
        rows = query(f"SELECT * FROM payments WHERE {column} = ANY(%s) AND usd >= %s ORDER BY paid_at, id", (accounts, min_usd))
        for p in rows:
            grouped[p[column]].append(p)
    return grouped


def follow_payment(payment_id: int, max_steps: int = 5) -> dict:
    """Follow one payment forward: at each step, find a later payment of a similar size (75-125%) within 96 hours."""
    start = query("SELECT * FROM payments WHERE id = %s", (payment_id,))
    if not start:
        return {"error": f"No payment {payment_id}."}
    origin = start[0]["from_account"]
    steps, layer, seen, returned = [], start, {start[0]["id"]}, False
    for number in range(1, min(max_steps, 8) + 1):
        sent = payments_of(sorted({p["to_account"] for p in layer}), "from_account")
        following = []
        for p in layer:
            for q in sent[p["to_account"]]:
                in_time = p["paid_at"] < q["paid_at"] <= p["paid_at"] + FOLLOW_WITHIN
                if q["id"] not in seen and in_time and SAME_MONEY[0] <= float(q["usd"] / p["usd"]) <= SAME_MONEY[1]:
                    seen.add(q["id"])
                    following.append(q)
        if not following:
            break
        returned = returned or any(q["to_account"] == origin for q in following)
        steps.append({"step": number, "matches": len(following), "payments": [show(q) for q in following[:12]]})
        layer = following[:30]
    return {"start": show(start[0]), "came_back_to_sender": returned, "steps": steps,
            "note": "Similar size and time only means the money may be the same money."}


def extend_paths(account_id: str, forward: bool, max_steps: int, hubs: set[str]) -> dict[str, list[dict]]:
    """Walk away from the account, later in time (forward) or earlier (backward).

    Returns the shortest path to each account reached. Payments in a path are always in time order.
    """
    near, far = ("from_account", "to_account") if forward else ("to_account", "from_account")
    paths = [[p] for p in payments_of([account_id], near)[account_id]]
    reached: dict[str, list[dict]] = {}
    seen = {path[0]["id"] for path in paths}
    for _ in range(max_steps):
        for path in paths:
            reached.setdefault((path[-1] if forward else path[0])[far], path)
        ends = sorted({(path[-1] if forward else path[0])[far] for path in paths} - {account_id})
        nearby = payments_of(ends, near)
        longer = []
        for path in paths:
            last = path[-1] if forward else path[0]
            options = nearby.get(last[far], [])
            if len({q[far] for q in options}) > HUB_PARTNERS:
                hubs.add(last[far])
                continue
            visited = {q[near] for q in path}
            for q in options:
                gap = q["paid_at"] - last["paid_at"] if forward else last["paid_at"] - q["paid_at"]
                in_time = timedelta(0) < gap <= FOLLOW_WITHIN
                if not in_time or not SAME_MONEY[0] <= float(q["usd"] / last["usd"]) <= SAME_MONEY[1]:
                    continue
                new_path = path + [q] if forward else [q] + path
                if q[far] == account_id:
                    reached.setdefault(account_id, new_path)  # back home: a full circle
                elif q[far] not in visited and q["id"] not in seen:
                    seen.add(q["id"])
                    longer.append(new_path)
        paths = longer[:3000]
        if not paths:
            break
    return reached


def find_loops(account_id: str, max_steps: int = 8) -> dict:
    """Find money that moves in a circle through this account, at any point of the circle."""
    hubs: set[str] = set()
    after = extend_paths(account_id, True, max_steps, hubs)
    before = extend_paths(account_id, False, max_steps, hubs)
    loops = []
    if account_id in after:  # the money left and came back
        loops.append(after[account_id])
    for meeting in sorted(set(after) & set(before) - {account_id}):  # the circle started somewhere else
        first, second = before[meeting], after[meeting]
        middle = [p["from_account"] for p in first[1:]] + [p["to_account"] for p in second[:-1]]
        ratio = float(second[0]["usd"] / first[-1]["usd"])
        in_time = timedelta(0) < second[0]["paid_at"] - first[-1]["paid_at"] <= FOLLOW_WITHIN
        if in_time and SAME_MONEY[0] <= ratio <= SAME_MONEY[1] and len(middle) == len(set(middle)):
            loops.append(first + second)
    loops.sort(key=len)
    return {"loops_found": len(loops), "loops": [[show(p) for p in loop] for loop in loops[:4]],
            "busy_accounts_not_followed": sorted(hubs)[:10]}


def quick_pass_through(account_id: str) -> dict:
    """Pairs where money came in and a similar amount left within 96 hours."""
    received = payments_of([account_id], "to_account")[account_id]
    sent = payments_of([account_id], "from_account")[account_id]
    pairs, used = [], set()
    for p in received:
        for q in sent:
            in_time = p["paid_at"] < q["paid_at"] <= p["paid_at"] + FOLLOW_WITHIN
            if q["id"] not in used and in_time and SAME_MONEY[0] <= float(q["usd"] / p["usd"]) <= SAME_MONEY[1]:
                used.add(q["id"])
                hours = round((q["paid_at"] - p["paid_at"]).total_seconds() / 3600, 1)
                pairs.append({"received": show(p), "sent": show(q), "hours_between": hours})
                break
    return {"payments_received_over_300": len(received), "payments_sent_over_300": len(sent),
            "pairs_found": len(pairs), "pairs": pairs[:15]}


def compare_with_normal(account_id: str) -> dict:
    """Count the account's one-time partners, and say how common that is among ordinary accounts."""
    normal = json.loads((Path(__file__).parent / "normal.json").read_text())
    received = payments_of([account_id], "to_account")[account_id]
    sent = payments_of([account_id], "from_account")[account_id]
    times = Counter([p["from_account"] for p in received] + [p["to_account"] for p in sent])
    once_in = [p for p in received if times[p["from_account"]] == 1]
    once_out = [p for p in sent if times[p["to_account"]] == 1]
    currencies = Counter(p["currency"] for p in received + sent)
    usual = max(currencies, key=lambda c: (currencies[c], c), default=None)
    other_currency = [p for p in once_in + once_out if p["currency"] != usual]
    passed_on = []
    for p in once_in:
        later = [q for q in once_out if timedelta(0) < q["paid_at"] - p["paid_at"] <= FOLLOW_WITHIN
                 and SAME_MONEY[0] <= float(q["usd"] / p["usd"]) <= SAME_MONEY[1]]
        if later:
            passed_on.append({"received": show(p), "sent": show(later[0])})

    def share(name: str, count: int) -> str:
        if count == 0:
            return "0, like most ordinary accounts"
        return f"{count}. {normal[name][str(min(count, 10))]:.1%} of ordinary accounts have {min(count, 10)} or more"

    regular = len(received) + len(sent) - len(once_in) - len(once_out)
    return {
        "compared_with": f"{normal['accounts_measured']:,} other accounts that triggered the same kind of alert",
        "payments_to_or_from_regular_partners": regular,
        "one_time_partners": share("one_time_partners", len(once_in) + len(once_out)),
        "one_time_partners_who_paid_in": share("one_time_received", len(once_in)),
        "one_time_partners_who_were_paid": share("one_time_sent", len(once_out)),
        "usual_currency": usual,
        "one_time_payments_in_another_currency": share("one_time_in_other_currency", len(other_currency)),
        "one_time_money_passed_on": share("one_time_money_passed_on", len(passed_on)),
        "one_time_received": [show(p) for p in once_in[:20]],
        "one_time_sent": [show(p) for p in once_out[:20]],
        "one_time_money_passed_on_pairs": passed_on[:10],
    }


def compare_partners(account_id: str) -> dict:
    """Everyone this account deals with: how often, how much, and how busy they are themselves."""
    rows = query(
        """WITH mine AS (
             SELECT CASE WHEN from_account = %(a)s THEN to_account ELSE from_account END AS partner,
                    from_account = %(a)s AS sent, usd, paid_at, id
             FROM payments WHERE from_account = %(a)s OR to_account = %(a)s)
           SELECT partner, count(*) FILTER (WHERE sent) AS sent_to, count(*) FILTER (WHERE NOT sent) AS received_from,
                  round(sum(usd))::float AS total_usd, count(DISTINCT paid_at::date) AS active_days,
                  (array_agg(mine.id ORDER BY usd DESC))[1:5] AS payment_ids, a.owner_name AS owner,
                  (SELECT count(DISTINCT to_account) FROM payments WHERE from_account = partner) AS partner_pays_accounts,
                  (SELECT count(DISTINCT from_account) FROM payments WHERE to_account = partner) AS partner_receives_from_accounts,
                  a.complete AS history_complete
           FROM mine JOIN accounts a ON a.id = partner
           GROUP BY partner, a.owner_name, a.complete ORDER BY sum(usd) DESC LIMIT 40""",
        {"a": account_id},
    )
    return {"partners": rows}
