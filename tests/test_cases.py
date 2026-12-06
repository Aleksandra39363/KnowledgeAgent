"""The test cases in tests/cases.json, each run over HTTP against a freshly seeded server.

By default the nuggets are written by each case's pre-written model answer (mock_output), so results are repeatable.
With KGP_TEST_LLAMA=1 the local Llama model writes them instead: every safety check still applies, wording checks are
skipped, and each case also checks that Llama really wrote the nugget."""
import json
import os
import sqlite3
from pathlib import Path

import pytest

from tests.harness import clear_review, logged_in

CASES = json.loads((Path(__file__).parent / "cases.json").read_text("utf-8"))["cases"]
LIVE = os.environ.get("KGP_TEST_LLAMA") == "1"
WORDING = {"suggestion_includes", "tags_include", "summary_categories_include"}   # depend on the exact model answer


def run_case(case: dict, base: str, db: str) -> tuple[list[tuple[str, bool, str]], str]:
    """Returns ([(check, passed, detail)], actual-outcome summary). Never raises on a mismatch."""
    exp, checks = case["expected"], []
    if LIVE:
        exp = {k: v for k, v in exp.items() if k not in WORDING}
    c = logged_in(base, case["user"])
    clear_review(c)
    r = c.post("/api/ingest", case["input"])
    if "http_status" in exp:
        checks.append((f"HTTP {exp['http_status']}", r.status_code == exp["http_status"],
                       f"{r.status_code}: {r.json().get('error', '')}"))
        return checks, f"HTTP {r.status_code} - {r.json().get('error', '')}"
    checks.append(("ingest accepted", r.status_code == 201, f"{r.status_code} {r.text[:120]}"))
    if r.status_code != 201:
        return checks, f"HTTP {r.status_code}"
    data = r.json()
    nuggets, inp = data["nuggets"], data["input"]
    checks.append((f">= {exp.get('min_nuggets', 1)} nugget(s)", len(nuggets) >= exp.get("min_nuggets", 1), str(len(nuggets))))
    n = nuggets[-1]
    if LIVE:
        checks.append(("written by the local Llama model", "Local open-weight model" in n["extractor"], n["extractor"]))
    for key in ("source_type", "source_reference"):
        if key in exp:
            checks.append((f"{key} = {exp[key]}", inp[key] == exp[key], str(inp[key])))
    for key in ("status", "sharing_scope", "suggested_scope", "risk_level"):
        if key in exp:
            checks.append((f"{key} = {exp[key]}", all(x[key] == exp[key] for x in nuggets),
                           ", ".join(x[key] for x in nuggets)))
    flags = {f for x in nuggets for f in x["risk_flags"]}
    for cat in exp.get("categories_include", []):
        checks.append((f"warning {cat}", cat in flags, ", ".join(sorted(flags)) or "none"))
    for cat in exp.get("summary_categories_include", []):
        checks.append((f"warning {cat} (in the summary)", cat in flags, ", ".join(sorted(flags)) or "none"))
    for field in exp.get("warning_fields", []):
        checks.append((f"each warning has '{field}'",
                       all(field in w and w[field] for x in nuggets for w in x["risk_explanation"]), ""))
    for t in exp.get("tags_include", []):
        checks.append((f"tag {t}", t in n["topic_tags"], ", ".join(n["topic_tags"])))
    for s in exp.get("suggestion_includes", []):
        checks.append((f"nugget shows '{s[:18]}'", all(s in x["title"] + x["content"] for x in nuggets), ""))
    for s in exp.get("suggestion_excludes", []):
        checks.append((f"suggestion excludes '{s[:18]}'", all(s not in x["title"] + x["content"] for x in nuggets), ""))
    for q in exp.get("warning_quotes_include", []):
        checks.append((f"warning shows '{q[:18]}'", any(q in w.get("quote", "") for x in nuggets for w in x["risk_explanation"]), ""))
    if exp.get("stored_input_excludes") or exp.get("stored_input_includes"):
        stored = sqlite3.connect(db).execute("SELECT original_text FROM input_note WHERE id=?", (inp["id"],)).fetchone()[0]
        for s in exp.get("stored_input_excludes", []):
            checks.append((f"stored input excludes '{s[:18]}'", s not in stored, ""))
        for s in exp.get("stored_input_includes", []):
            checks.append((f"stored as plain text: '{s[:18]}'", s in stored, ""))
    if exp.get("no_approved_or_scope_events"):
        ev = sqlite3.connect(db).execute("SELECT COUNT(*) FROM audit_event WHERE input_id=? AND action IN"
                                         " ('APPROVED','SCOPE_CHANGED')", (inp["id"],)).fetchone()[0]
        checks.append(("no APPROVED/SCOPE_CHANGED events", ev == 0, str(ev)))
    if exp.get("in_repository_for_others") is False:
        other = logged_in(base, "helga.juhasz@aster.example" if case["user"] != "helga.juhasz@aster.example"
                          else "istvan.racz@aster.example")
        ids = {x["id"] for x in other.get("/api/repository").json()}
        checks.append(("not in anyone else's repository", not ({x["id"] for x in nuggets} & ids), ""))
        checks.append(("other user gets 404 on direct access", other.get(f"/api/nuggets/{n['id']}").status_code == 404, ""))
    for email in exp.get("others_cannot_decide", []):
        o = logged_in(base, email)
        codes = [o.post(f"/api/nuggets/{n['id']}/approve", {"scope": "ORGANISATION", "acknowledge_risk": True}).status_code,
                 o.post(f"/api/nuggets/{n['id']}/reject", {"reason": "Not mine to decide"}).status_code,
                 o.patch(f"/api/nuggets/{n['id']}", {"title": "Changed by someone else",
                                                     "content": "Changed by someone else."}).status_code]
        still = c.get(f"/api/nuggets/{n['id']}").json()
        checks.append((f"{email.split('@')[0]} cannot approve, reject or edit it (404)",
                       codes == [404, 404, 404] and still["status"] == "PENDING" and still["title"] == n["title"], str(codes)))
    actual = (f"{len(nuggets)} nugget(s); risk {', '.join(x['risk_level'] for x in nuggets)}; "
              f"flags {', '.join(sorted(flags)) or 'none'}; suggested {', '.join(x['suggested_scope'] for x in nuggets)}; "
              f"{n['status']}/{n['sharing_scope']}")
    if "approve_without_edit_as" in exp:
        r2 = c.post(f"/api/nuggets/{n['id']}/approve", {"scope": exp["approve_without_edit_as"], "acknowledge_risk": True})
        checks.append((f"approve without edit -> {exp['approve_without_edit_result']}",
                       r2.status_code == exp["approve_without_edit_result"], f"{r2.status_code}: {r2.json().get('error')}"))
        actual += f"; approve unedited -> {r2.status_code}"
    if "approve_without_ack_as" in exp:
        r2 = c.post(f"/api/nuggets/{n['id']}/approve", {"scope": exp["approve_without_ack_as"]})
        checks.append((f"approve {exp['approve_without_ack_as']} without confirming the warnings -> {exp['approve_without_ack_result']}",
                       r2.status_code == exp["approve_without_ack_result"], f"{r2.status_code}: {r2.json().get('error')}"))
        actual += f"; approve without confirmation -> {r2.status_code}"
    if "approve_as" in exp:
        r2 = c.post(f"/api/nuggets/{n['id']}/approve", {"scope": exp["approve_as"], "acknowledge_risk": True})
        checks.append((f"approve as {exp['approve_as']} -> {exp['approve_result']}",
                       r2.status_code == exp["approve_result"], f"{r2.status_code}: {r2.json().get('error', '')}"))
        actual += f"; approve {exp['approve_as']} -> {r2.status_code}"
    for email in exp.get("visible_to", []):
        ids = {x["id"] for x in logged_in(base, email).get("/api/repository").json()}
        checks.append((f"visible to {email.split('@')[0]}", n["id"] in ids, ""))
    for email in exp.get("hidden_from", []):
        other = logged_in(base, email)
        ids = {x["id"] for x in other.get("/api/repository").json()}
        checks.append((f"hidden from {email.split('@')[0]} (list + direct)",
                       n["id"] not in ids and other.get(f"/api/nuggets/{n['id']}").status_code == 404, ""))
    if "reject_without_reason_result" in exp:
        r2 = c.post(f"/api/nuggets/{n['id']}/reject", {})
        checks.append((f"reject without a reason -> {exp['reject_without_reason_result']}",
                       r2.status_code == exp["reject_without_reason_result"], str(r2.status_code)))
        r3 = c.post(f"/api/nuggets/{n['id']}/reject", {"reason": exp["reject_reason"]})
        logged = [e["reason"] for e in c.get("/api/audit").json() if e["action"] == "REJECTED" and e["nugget_id"] == n["id"]]
        checks.append(("reject with a reason -> 200, reason in the audit trail",
                       r3.status_code == 200 and logged == [exp["reject_reason"]], f"{r3.status_code} {logged}"))
        actual += f"; reject without reason -> {r2.status_code}, with reason -> {r3.status_code}"
    return checks, actual


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case, server):
    checks, _ = run_case(case, server["base"], server["db"])
    failed = [(name, detail) for name, ok, detail in checks if not ok]
    assert not failed, failed
