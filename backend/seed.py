"""Synthetic organisation and users. All names are invented; emails use the
reserved .example domain. Passwords are listed in the README for local demonstration only."""
from __future__ import annotations

import sqlite3

from .auth.passwords import hash_password
from .db import init_schema, now

ORG = "Aster Synthetic Group"
DEPARTMENTS = [(1, "Operations & Maintenance"), (2, "Digital Services")]
TEAMS = [(1, "Installation Projects", 1), (2, "Maintenance Planning", 1),
         (3, "Platform Engineering", 2), (4, "Customer Support", 2)]
# id, name, email local part, team, dept, password
USERS = [
    (1, "Anna Kerekes", "anna.kerekes", 1, 1, "Anna-Demo-2026!"),
    (2, "Balázs Fodor", "balazs.fodor", 1, 1, "Balazs-Demo-2026!"),
    (3, "Katalin Szűcs", "katalin.szucs", 1, 1, "Katalin-Demo-2026!"),
    (4, "Cecília Halász", "cecilia.halasz", 2, 1, "Cecilia-Demo-2026!"),
    (5, "Dániel Vass", "daniel.vass", 2, 1, "Daniel-Demo-2026!"),
    (6, "Emese Bodnár", "emese.bodnar", 3, 2, "Emese-Demo-2026!"),
    (7, "Gergő Pintér", "gergo.pinter", 3, 2, "Gergo-Demo-2026!"),
    (8, "László Fekete", "laszlo.fekete", 3, 2, "Laszlo-Demo-2026!"),
    (9, "Helga Juhász", "helga.juhasz", 4, 2, "Helga-Demo-2026!"),
    (10, "István Rácz", "istvan.racz", 4, 2, "Istvan-Demo-2026!"),
]


def seed(conn: sqlite3.Connection) -> None:
    """Organisation, teams and users only: nobody has anything to review, the repository and audit trail are empty."""
    init_schema(conn)
    with conn:
        conn.execute("INSERT INTO organisation (id, name) VALUES (1, ?)", (ORG,))
        conn.executemany("INSERT INTO department (id, name, organisation_id) VALUES (?, ?, 1)", DEPARTMENTS)
        conn.executemany("INSERT INTO project_team (id, name, department_id) VALUES (?, ?, ?)", TEAMS)
        conn.executemany(
            "INSERT INTO app_user (id, name, email, password_hash, project_team_id, department_id, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            [(i, n, f"{e}@aster.example", hash_password(pw), t, d, now()) for i, n, e, t, d, pw in USERS])

