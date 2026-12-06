"""Authorisation rules: the single source of truth for who may see or change what.

Inputs are only the authenticated user's database membership (team, department, organisation).
Nothing here depends on how the user authenticated. Every user may choose any sharing scope.
"""
from __future__ import annotations

import sqlite3

from .models import SCOPE_ORDER, User


class NotFound(LookupError):
    """Used for 'does not exist' AND 'not yours / not visible', so existence is never revealed."""


def visible_where(user: User) -> tuple[str, list]:
    """SQL condition (aliases n = nugget, c = creator, cd = creator's department) for APPROVED nuggets
    `user` may read. The repository list, the detail view and the API all use this one rule."""
    return ("n.status = 'APPROVED' AND ("
            " (n.sharing_scope = 'PRIVATE' AND n.creator_id = ?)"
            " OR (n.sharing_scope = 'PROJECT_TEAM' AND c.project_team_id = ?)"
            " OR (n.sharing_scope = 'DEPARTMENT' AND c.department_id = ?)"
            " OR (n.sharing_scope = 'ORGANISATION' AND cd.organisation_id = ?))",
            [user.id, user.project_team_id, user.department_id, user.organisation_id])


VISIBLE_FROM = ("FROM knowledge_nugget n JOIN app_user c ON c.id = n.creator_id "
                "JOIN department cd ON cd.id = c.department_id")


def own_nugget(conn: sqlite3.Connection, user: User, nugget_id: int, status: str | None = None) -> sqlite3.Row:
    """The user's own nugget (optionally in a given status), else NotFound."""
    row = conn.execute("SELECT * FROM knowledge_nugget WHERE id = ? AND creator_id = ?", (nugget_id, user.id)).fetchone()
    if row is None or (status and row["status"] != status):
        raise NotFound("nugget")
    return row


def can_view(conn: sqlite3.Connection, user: User, nugget_id: int) -> bool:
    where, params = visible_where(user)
    return conn.execute(f"SELECT 1 {VISIBLE_FROM} WHERE n.id = ? AND {where}", [nugget_id, *params]).fetchone() is not None


def scope_options() -> list[dict]:
    return [{"scope": s.value, "label": s.value.replace("_", " ").capitalize()} for s in SCOPE_ORDER]
