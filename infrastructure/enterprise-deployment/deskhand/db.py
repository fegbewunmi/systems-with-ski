"""The product's own database: one table of requests. Temporal keeps its own state separately."""
import json

import psycopg

from . import config

SCHEMA = """
create table if not exists requests (
    id text primary key,
    text text not null,
    status text not null,
    result jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
)"""


def _connect():
    return psycopg.connect(config.DATABASE_URL, connect_timeout=5)


def init() -> None:
    with _connect() as conn:
        conn.execute(SCHEMA)


def ping() -> bool:
    try:
        with _connect() as conn:
            conn.execute("select 1")
        return True
    except Exception:
        return False


def create_request(request_id: str, text: str) -> None:
    with _connect() as conn:
        conn.execute("insert into requests (id, text, status) values (%s, %s, 'running') on conflict (id) do nothing", (request_id, text))


def finish_request(request_id: str, status: str, result: dict) -> None:
    with _connect() as conn:
        conn.execute("update requests set status = %s, result = %s, updated_at = now() where id = %s", (status, json.dumps(result), request_id))


def get_request(request_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("select id, text, status, result from requests where id = %s", (request_id,)).fetchone()
    return {"id": row[0], "text": row[1], "status": row[2], "result": row[3]} if row else None
