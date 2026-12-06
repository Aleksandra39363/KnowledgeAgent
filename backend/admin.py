"""Administrator account provisioning (there is no self-registration).

  python -m backend.admin list-teams
  python -m backend.admin create-user --name "Jo Example" --email jo@aster.example --team 3
  python -m backend.admin reset-password --email jo@aster.example
  python -m backend.admin disable-user --email jo@aster.example      (also ends their sessions)

Passwords are read with getpass (never from the command line, so they do not land in shell history).
"""
from __future__ import annotations

import argparse
import getpass
import sys

from .auth.passwords import hash_password
from .config import Settings
from .db import connect, ensure_database, now

def _password() -> str:
    pw = getpass.getpass("New password (min 10 chars): ")
    if pw != getpass.getpass("Repeat: "):
        sys.exit("Passwords do not match.")
    return hash_password(pw)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="python -m backend.admin")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list-teams")
    c = sub.add_parser("create-user")
    c.add_argument("--name", required=True)
    c.add_argument("--email", required=True)
    c.add_argument("--team", type=int, required=True)
    for name in ("reset-password", "disable-user"):
        sub.add_parser(name).add_argument("--email", required=True)
    a = p.parse_args(argv)

    s = Settings()
    ensure_database(s.database)
    conn = connect(s.database)
    with conn:
        if a.cmd == "list-teams":
            for r in conn.execute("SELECT t.id, t.name, d.name FROM project_team t JOIN department d ON d.id=t.department_id"):
                print(f"{r[0]}: {r[1]} ({r[2]})")
        elif a.cmd == "create-user":
            team = conn.execute("SELECT department_id FROM project_team WHERE id=?", (a.team,)).fetchone()
            if not team:
                sys.exit("Unknown team id (see list-teams).")
            conn.execute("INSERT INTO app_user (name, email, password_hash, project_team_id, department_id,"
                         " created_at) VALUES (?,?,?,?,?,?)",
                         (a.name, a.email, _password(), a.team, team[0], now()))
            print("Account created.")
        else:
            uid = conn.execute("SELECT id FROM app_user WHERE email=?", (a.email,)).fetchone()
            if not uid:
                sys.exit("No such account.")
            uid = uid[0]
            if a.cmd == "reset-password":
                conn.execute("UPDATE app_user SET password_hash=? WHERE id=?", (_password(), uid))
                conn.execute("DELETE FROM auth_session WHERE user_id=?", (uid,))
            elif a.cmd == "disable-user":
                conn.execute("UPDATE app_user SET is_active=0 WHERE id=?", (uid,))
                conn.execute("DELETE FROM auth_session WHERE user_id=?", (uid,))
            print("Done.")


if __name__ == "__main__":
    main()
