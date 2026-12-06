"""Audit events (append-only; UPDATE/DELETE are rejected by database triggers).

Events hold ids, statuses, scopes and a reason - never source text.
Callers pass reasons that were already checked, with sensitive values masked.
Visibility: a creator sees every event about their own nuggets; other readers of an approved
nugget see only its approval / scope events, without reasons.
"""
from __future__ import annotations

import sqlite3

from ..db import now
from ..models import User


def record(conn: sqlite3.Connection, *, actor: User, action: str, input_id: int | None, nugget_id: int | None,
           previous_status: str | None = None, new_status: str | None = None, previous_scope: str | None = None,
           new_scope: str | None = None, reason: str | None = None) -> None:
    conn.execute(
        "INSERT INTO audit_event (input_id, nugget_id, actor_id, action, previous_status, new_status,"
        " previous_scope, new_scope, reason, timestamp) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (input_id, nugget_id, actor.id, action, previous_status, new_status, previous_scope, new_scope,
         reason[:300] if reason else None, now()))


def own_events(conn: sqlite3.Connection, user: User, nugget_id: int | None = None) -> list[dict]:
    """Every event the user caused (they can only act on their own nuggets)."""
    sql = "SELECT * FROM audit_event WHERE actor_id = ?"
    params: list = [user.id]
    if nugget_id is not None:
        sql += " AND nugget_id = ?"
        params.append(nugget_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY id DESC LIMIT 500", params)]


def shared_events(conn: sqlite3.Connection, nugget_id: int) -> list[dict]:
    """Reduced history for readers who are not the creator."""
    return [{"action": r["action"], "new_status": r["new_status"], "new_scope": r["new_scope"],
             "timestamp": r["timestamp"]}
            for r in conn.execute("SELECT action, new_status, new_scope, timestamp FROM audit_event WHERE nugget_id = ?"
                                  " AND action IN ('APPROVED','SCOPE_CHANGED') ORDER BY id", (nugget_id,))]
