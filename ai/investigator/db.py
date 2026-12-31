"""Read-only access to Postgres. The agents can look, but they can never change data."""

import atexit
import os
from functools import lru_cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

load_dotenv(Path(__file__).parent.parent / ".env")


def make_read_only(conn: psycopg.Connection) -> None:
    conn.read_only = True


@lru_cache(maxsize=1)
def pool() -> ConnectionPool:
    """Several connections, because the model often asks for several tools at the same time."""
    connections = ConnectionPool(
        os.environ["DATABASE_URL"],
        kwargs={"row_factory": dict_row, "prepare_threshold": None},
        configure=make_read_only,
        check=ConnectionPool.check_connection,
        min_size=1,
        max_size=16,
        open=True,
    )
    atexit.register(connections.close)
    return connections


def query(sql: str, params: tuple | dict = ()) -> list[dict]:
    with pool().connection() as conn:
        return conn.execute(sql, params).fetchall()
