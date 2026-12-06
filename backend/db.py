"""SQLite access. Every query in the code base uses ? placeholders - no string-built SQL with user input."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA.read_text("utf-8"))


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def in_hours(h: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=h)).isoformat(timespec="seconds")


@contextmanager
def transaction(conn: sqlite3.Connection):
    """All writes of one business action (state change + audit event) commit together or not at all."""
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def ensure_database(path: str | Path) -> bool:
    """Create and seed on first run. Returns True if it seeded."""
    path = Path(path)
    if path.exists():
        return False
    from .seed import seed            # local import avoids a cycle
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        seed(conn)
    finally:
        conn.close()
    return True
