"""Server-side sessions, CSRF tokens and login throttling."""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque

from ..db import in_hours, now
from ..models import User

COOKIE = "kgp_session"


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn: sqlite3.Connection, user_id: int, hours: int) -> tuple[str, str]:
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with conn:
        conn.execute("DELETE FROM auth_session WHERE expires_at < ?", (now(),))
        conn.execute("INSERT INTO auth_session (token_hash, user_id, csrf_token, created_at, expires_at)"
                     " VALUES (?,?,?,?,?)", (_h(token), user_id, csrf, now(), in_hours(hours)))
    return token, csrf


def destroy_session(conn: sqlite3.Connection, token: str | None) -> None:
    if token:
        with conn:
            conn.execute("DELETE FROM auth_session WHERE token_hash = ?", (_h(token),))


USER_SQL = """
SELECT u.id, u.name, u.email, u.project_team_id, u.department_id, d.organisation_id,
       t.name AS team_name, d.name AS department_name
FROM app_user u JOIN project_team t ON t.id = u.project_team_id JOIN department d ON d.id = u.department_id
"""


def load_user(conn: sqlite3.Connection, user_id: int) -> User | None:
    row = conn.execute(USER_SQL + " WHERE u.id = ? AND u.is_active = 1", (user_id,)).fetchone()
    if not row:
        return None
    return User(**dict(row))


def resolve(conn: sqlite3.Connection, token: str | None) -> tuple[User, str] | None:
    """Session token -> (active user, csrf token). Expired sessions and disabled users resolve to None."""
    if not token:
        return None
    row = conn.execute("SELECT user_id, csrf_token, expires_at FROM auth_session WHERE token_hash = ?",
                       (_h(token),)).fetchone()
    if not row or row["expires_at"] < now():
        return None
    user = load_user(conn, row["user_id"])
    return (user, row["csrf_token"]) if user else None


class LoginThrottle:
    """In-memory limit on failed logins per (email, client). Keeps brute force slow; resets on restart."""

    def __init__(self, max_failures: int, window_s: int):
        self.max, self.window = max_failures, window_s
        self._fails: dict[tuple[str, str], deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key):
        q = self._fails[key]
        while q and q[0] < time.monotonic() - self.window:
            q.popleft()
        return q

    def blocked(self, email: str, client: str) -> bool:
        with self._lock:
            return len(self._prune((email.lower(), client))) >= self.max

    def failure(self, email: str, client: str) -> None:
        with self._lock:
            self._prune((email.lower(), client)).append(time.monotonic())

    def success(self, email: str, client: str) -> None:
        with self._lock:
            self._fails.pop((email.lower(), client), None)
