"""SQLite storage for runs, each stage's output and the audit log."""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id TEXT NOT NULL,
    title TEXT NOT NULL,
    brief TEXT NOT NULL,
    status TEXT NOT NULL,            -- working, awaiting_review, completed, failed, stopped
    current_stage INTEGER NOT NULL DEFAULT 0,
    warnings TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stage_outputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    stage_index INTEGER NOT NULL,
    agent_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    status TEXT NOT NULL,            -- awaiting_review, approved, rejected, failed, stopped
    output TEXT,
    quality TEXT NOT NULL DEFAULT '[]',
    tool_calls TEXT NOT NULL DEFAULT '[]',
    feedback TEXT,
    error TEXT,
    edited INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);
"""

JSON_COLUMNS = {"warnings", "output", "quality", "tool_calls"}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def db_path():
    return os.environ.get("DATABASE_PATH", str(ROOT / "instance" / "app.db"))


def connect():
    path = db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    with connect() as connection:
        connection.executescript(SCHEMA)


def _to_dict(row):
    if row is None:
        return None
    item = dict(row)
    for key in JSON_COLUMNS & item.keys():
        if item[key] is not None:
            item[key] = json.loads(item[key])
    return item


def execute(sql, params=()):
    with connect() as connection:
        cursor = connection.execute(sql, params)
        return cursor.lastrowid


def fetch_one(sql, params=()):
    with connect() as connection:
        return _to_dict(connection.execute(sql, params).fetchone())


def fetch_all(sql, params=()):
    with connect() as connection:
        return [_to_dict(r) for r in connection.execute(sql, params).fetchall()]


def dumps(value):
    return json.dumps(value, ensure_ascii=False)
