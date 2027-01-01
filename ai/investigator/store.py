"""Saves investigations and human decisions. Separate from db.py, so the agent's tools never get write access."""

import atexit
import os
from functools import lru_cache
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from . import db  # noqa: F401  (loads .env)
from .risk import risk_score
from .screening import screen
from .team import Investigation

DECISIONS_PER_DAY = 2000  # from all visitors together, so nobody can fill the database


@lru_cache(maxsize=1)
def pool() -> ConnectionPool:
    connections = ConnectionPool(
        os.environ["DATABASE_URL"], kwargs={"row_factory": dict_row, "prepare_threshold": None},
        check=ConnectionPool.check_connection, min_size=1, max_size=4, open=True,
    )
    atexit.register(connections.close)
    return connections


def run(sql: str, params: tuple = ()) -> list[dict]:
    with pool().connection() as conn:
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


LATEST = "SELECT DISTINCT ON (alert_id) * FROM {table} {where} ORDER BY alert_id, id DESC"


def list_alerts(visitor: UUID | None) -> list[dict]:
    """All cases, with what this visitor decided. Nobody sees the decisions of other visitors."""
    done = LATEST.format(table="investigations", where="WHERE status = 'done'")
    decided = LATEST.format(table="decisions", where="WHERE visitor = %s")
    return run(
        f"""SELECT a.id, a.account_id, a.reason, p.name_en AS customer, c.bank_name,
                   i.report->>'recommendation' AS recommendation, (i.report->>'risk_score')::int AS risk_score,
                   d.decision
            FROM alerts a JOIN accounts c ON c.id = a.account_id JOIN customers p ON p.account_id = a.account_id
            LEFT JOIN ({done}) i ON i.alert_id = a.id LEFT JOIN ({decided}) d ON d.alert_id = a.id
            WHERE a.demo ORDER BY a.id""", (visitor,))


def get_alert(alert_id: int, visitor: UUID | None = None) -> dict | None:
    with pool().connection() as conn:  # one connection for all three: the database is far away, so every trip counts
        alert = conn.execute(
            """SELECT a.id, a.account_id, a.reason, c.bank_name, to_jsonb(p) AS customer
               FROM alerts a JOIN accounts c ON c.id = a.account_id JOIN customers p ON p.account_id = a.account_id
               WHERE a.id = %s AND a.demo""", (alert_id,)).fetchone()
        if not alert:
            return None
        investigation = conn.execute(
            """SELECT id, live, model, events, report, unproven, cost_usd::float, seconds, created_at
               FROM investigations WHERE alert_id = %s AND status = 'done' ORDER BY id DESC LIMIT 1""", (alert_id,)).fetchone()
        decisions = conn.execute(
            "SELECT id, investigation_id, decision, note, ticket_url, created_at FROM decisions WHERE alert_id = %s AND visitor = %s ORDER BY id",
            (alert_id, visitor)).fetchall()
    return alert | {"risk_model": risk_score(alert["account_id"]), "name_check": screen(alert["customer"]), "investigation": investigation, "decisions": decisions}


def get_notes(alert_id: int) -> dict[int, str]:
    """The notes that senders wrote on this account's payments. Only the attack demo has some: IBM's data has no notes."""
    rows = run("""SELECT n.payment_id, n.note FROM payment_notes n JOIN payments p ON p.id = n.payment_id
                  JOIN alerts a ON a.account_id IN (p.from_account, p.to_account) WHERE a.id = %s""", (alert_id,))
    return {r["payment_id"]: r["note"] for r in rows}


def start_investigation(alert_id: int, model: str, daily_limit: int) -> int | None:
    """Reserve one of today's live runs. Returns None when they are used up."""
    with pool().connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(1)")  # two visitors cannot take the last run together
        row = conn.execute(
            """INSERT INTO investigations (alert_id, status, model)
               SELECT %s, 'running', %s
               WHERE (SELECT count(*) FROM investigations WHERE live AND created_at >= date_trunc('day', now())) < %s
               RETURNING id""", (alert_id, model, daily_limit)).fetchone()
        return row["id"] if row else None


def finish_investigation(investigation_id: int, events: list[dict], result: Investigation) -> None:
    run("""UPDATE investigations SET status = %s, events = %s, report = %s, unproven = %s, cost_usd = %s, seconds = %s
           WHERE id = %s""",
        ("done" if result.report else "failed", Jsonb(events), Jsonb(result.report.model_dump()) if result.report else None,
         len(result.unproven), result.cost_usd, result.seconds, investigation_id))


def fail_investigation(investigation_id: int) -> None:
    run("UPDATE investigations SET status = 'failed' WHERE id = %s AND status = 'running'", (investigation_id,))


def add_decision(alert_id: int, visitor: UUID, decision: str, note: str) -> dict | None:
    """Record what the human decided. Returns None without a finished investigation, or when today's decisions are used up."""
    rows = run(
        """INSERT INTO decisions (alert_id, investigation_id, visitor, decision, note)
           SELECT i.alert_id, i.id, %s, %s, %s FROM investigations i JOIN alerts a ON a.id = i.alert_id
           WHERE i.alert_id = %s AND i.status = 'done' AND a.demo
             AND (SELECT count(*) FROM decisions WHERE created_at >= date_trunc('day', now())) < %s
           ORDER BY i.id DESC LIMIT 1
           RETURNING id, investigation_id, decision, note, created_at""", (visitor, decision, note, alert_id, DECISIONS_PER_DAY))
    return rows[0] if rows else None


def find_ticket(alert_id: int) -> str | None:
    rows = run("SELECT ticket_url FROM decisions WHERE alert_id = %s AND ticket_url IS NOT NULL ORDER BY id LIMIT 1", (alert_id,))
    return rows[0]["ticket_url"] if rows else None


def set_ticket(decision_id: int, url: str) -> None:
    run("UPDATE decisions SET ticket_url = %s WHERE id = %s", (url, decision_id))
