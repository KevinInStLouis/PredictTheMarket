# memory.py
from __future__ import annotations

import json
import sqlite3
import datetime as dt
from typing import Any, Dict, Optional


def iso_local(ts: Optional[dt.datetime] = None) -> str:
    return (ts or dt.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")


def init_memory_tables(conn: sqlite3.Connection) -> None:
    """
    Creates memory tables if missing.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS heartbeat_memory (
            mem_key TEXT PRIMARY KEY,
            mem_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS heartbeat_memory_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            mem_key TEXT NOT NULL,
            action TEXT NOT NULL,
            payload TEXT
        );
        """
    )
    conn.commit()


def _ensure_row(conn: sqlite3.Connection, key: str) -> None:
    row = conn.execute(
        "SELECT 1 FROM heartbeat_memory WHERE mem_key=?",
        (key,),
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO heartbeat_memory (mem_key, mem_json, updated_at) VALUES (?, ?, ?)",
            (key, "{}", iso_local()),
        )
        conn.commit()


def read_memory(conn: sqlite3.Connection, key: str = "global") -> Dict[str, Any]:
    _ensure_row(conn, key)
    row = conn.execute(
        "SELECT mem_json FROM heartbeat_memory WHERE mem_key=?",
        (key,),
    ).fetchone()
    if not row:
        return {}
    try:
        return json.loads(row["mem_json"]) if isinstance(row, sqlite3.Row) else json.loads(row[0])
    except Exception:
        return {}


def update_memory_merge(conn: sqlite3.Connection, key: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    """
    Shallow merge: for each k in updates, memory[k] = updates[k].
    """
    if not isinstance(updates, dict):
        updates = {}

    current = read_memory(conn, key)
    current.update(updates)

    conn.execute(
        "UPDATE heartbeat_memory SET mem_json=?, updated_at=? WHERE mem_key=?",
        (json.dumps(current, ensure_ascii=False), iso_local(), key),
    )
    conn.execute(
        "INSERT INTO heartbeat_memory_log (ts, mem_key, action, payload) VALUES (?, ?, ?, ?)",
        (iso_local(), key, "merge", json.dumps(updates, ensure_ascii=False)),
    )
    conn.commit()
    return current
