"""Sign-in with email and password.

Authentication answers only "which provisioned account is this?" and returns a user id.
It never grants knowledge permissions: those come from team and department membership in the database
(see backend/access.py).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from .passwords import DUMMY_HASH, verify_password


@dataclass(frozen=True)
class AuthResult:
    ok: bool
    user_id: int | None = None


class LocalPasswordProvider:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def authenticate(self, email: str, password: str) -> AuthResult:
        row = self.conn.execute("SELECT id, password_hash, is_active FROM app_user WHERE email = ?",
                                (email.strip(),)).fetchone()
        if row is None:
            verify_password(password, DUMMY_HASH)        # equalise timing for unknown accounts
            return AuthResult(False)
        if not verify_password(password, row["password_hash"]) or not row["is_active"]:
            return AuthResult(False)                     # same answer for wrong password and disabled account
        return AuthResult(True, row["id"])
