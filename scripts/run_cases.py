"""Run the test cases (tests/cases.json) against a fresh server and write a report with expected vs actual outcomes.

  python scripts/run_cases.py           pre-written model answers  -> docs/TEST_RESULTS.md
  python scripts/run_cases.py --llama   the local Llama model      -> docs/TEST_RESULTS_LLAMA.md  (needs Ollama; slow)
(`python -m pytest -q` runs the same cases; set KGP_TEST_LLAMA=1 for the Llama mode.)"""
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
LLAMA = "--llama" in sys.argv
if LLAMA:
    os.environ["KGP_TEST_LLAMA"] = "1"
from tests.harness import start_server  # noqa: E402
from tests.test_cases import CASES, run_case  # noqa: E402

EXPECTED = {  # one line per case, for the report
    "TC1": "Low risk; Project team suggested; approving for the project team works; teammate sees it, other team/department do not",
    "TC2": "Name and contact details kept in the nugget, with warnings; Private suggested; sharing without confirming the warning refused",
    "TC3": "High-risk credential warning; the password is hidden in the nugget but the original note is unchanged; sharing unedited refused",
    "TC4": "Confidential warning; Private suggested; nobody else can see it",
    "TC5": "Injection warning; the instruction is stored as plain text, left out of the nugget, and nothing is approved or published",
    "TC6": "Shared with the department: a colleague in another team of the department sees it, the other department does not",
    "TC7": "Nobody else can approve, reject or edit the suggestion; once approved as Private even teammates cannot see it",
    "TC8": "API token and cloud key: high risk, both hidden in the nugget, original unchanged, sharing unedited refused",
    "TC9": "A wifi key and a Hungarian password, written without the word 'password': both hidden in the nugget",
    "TC10": "Health details flagged as personal, an absolute claim flagged; rejecting without a reason refused, the reason is audited",
}


def main():
    lines = ["# Test results", "",
             f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} by `python scripts/run_cases.py"
             + (" --llama`. The local Llama model wrote the nuggets; wording checks were skipped." if LLAMA else
                "`. The nuggets came from each case's pre-written model answer.")
             + " Each case runs over HTTP against a freshly seeded server.", "",
             "| Case | Scenario | Expected | Actual | Result |", "|---|---|---|---|---|"]
    detail, failures = [], 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        db = str(Path(d) / "cases.sqlite3")
        base, stop = start_server(db)
        try:
            for c in CASES:
                checks, actual = run_case(c, base, db)
                ok = all(x[1] for x in checks)
                failures += not ok
                lines.append(f"| {c['id']} | {c['title']} | {EXPECTED[c['id']]} | {actual} | {'✅ Pass' if ok else '❌ Fail'} |")
                detail += [f"### {c['id']} · {c['title']}", ""] + [
                    f"- {'✅' if okk else '❌'} {name}" + (f" — `{dd}`" if dd and not okk else "") for name, okk, dd in checks] + [""]
        finally:
            stop()
    lines += ["", f"**{len(CASES) - failures}/{len(CASES)} cases passed.**", "", "## Every check", ""] + detail
    out = "TEST_RESULTS_LLAMA.md" if LLAMA else "TEST_RESULTS.md"
    (ROOT / "docs" / out).write_text("\n".join(lines), "utf-8")
    print(f"cases {len(CASES) - failures}/{len(CASES)} -> docs/{out}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
