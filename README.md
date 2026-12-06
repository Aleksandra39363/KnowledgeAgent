# Internal Knowledge Sharing & Governance Platform (prototype)

**The system proposes knowledge, humans control approval, and access is determined by need-to-know rather than convenience.**

This is a small, runnable web application. Employees capture notes or pick a synthetic example. Each note becomes one knowledge nugget that keeps people's names: for the synthetic examples it comes from **mocked model output** (pre-written answers), and for notes you write yourself a **free open-weight model running on your own computer** (Llama 3.2 3B through Ollama) writes it. **Deterministic rules** flag sensitive content, explain why, hide passwords in the nugget and recognise knowledge that already exists. No API key, no cost, and no text leaves the machine. Each user then edits, approves or rejects **their own** suggestions and chooses an explicit sharing scope. The server enforces who can see what.

> Prototype with synthetic data only. **It is not claimed to be completely secure** (see *Limitations*).

## Quick start

Requires **Python 3.10+**. The built frontend is included, so Node is **not** needed to run the app.

```bash
pip install -r requirements.txt
python -m backend                   # → http://127.0.0.1:8000
python -m backend --reset           # start again from the empty initial state (stop the server first)
```

### Optional: the local model (free, offline)

It writes the nuggets for notes you type yourself. The synthetic examples always use their mocked model output, so the demo is instant either way. Without Ollama, your own notes are summarised by the rules.

```powershell
winget install Ollama.Ollama        # or download from https://ollama.com
ollama pull llama3.2                # about 2 GB, once (the 3B model)
# Ollama then runs in the background; restart `python -m backend` and it is used automatically
```

| Setting | Default | Meaning |
|---|---|---|
| `KGP_SUMMARIZER` | `auto` | `auto` (synthetic examples: mocked output; your own notes: the local model if running, else the rules), `ollama`, `mock` or `rules` |
| `KGP_OLLAMA_MODEL` | `llama3.2` | Any model you pulled into Ollama |
| `KGP_OLLAMA_TIMEOUT` | `180` | Seconds per summary. On a laptop CPU one takes roughly 10 to 60 seconds |

```bash
python -m pytest -q                 # the 10 test cases (nuggets from pre-written model answers, ~5 s)
python scripts/run_cases.py         # same 10 cases, writes expected vs actual to docs/TEST_RESULTS.md
python scripts/run_cases.py --llama # same 10 cases with Llama writing the nuggets -> docs/TEST_RESULTS_LLAMA.md (Ollama, ~10 min)
```

An existing database is upgraded on first start, after a copy of the old version is saved next to it (`knowledge.sqlite3-v1-backup` or similar).

The populated synthetic database is `backend/data/knowledge.sqlite3`. It is created automatically if missing.

**Rebuilding the UI (optional):** `cd frontend && npm install && npm run build`. Output goes to `backend/static/`.

## Synthetic login credentials (local demonstration only)

The login page never lists accounts. These credentials exist only here, and every password is unique to its account.

| Name | Email | Password | Project team | Department |
|---|---|---|---|---|
| Anna Kerekes | anna.kerekes@aster.example | `Anna-Demo-2026!` | Installation Projects | Operations & Maintenance |
| Balázs Fodor | balazs.fodor@aster.example | `Balazs-Demo-2026!` | Installation Projects | Operations & Maintenance |
| Katalin Szűcs | katalin.szucs@aster.example | `Katalin-Demo-2026!` | Installation Projects | Operations & Maintenance |
| Cecília Halász | cecilia.halasz@aster.example | `Cecilia-Demo-2026!` | Maintenance Planning | Operations & Maintenance |
| Dániel Vass | daniel.vass@aster.example | `Daniel-Demo-2026!` | Maintenance Planning | Operations & Maintenance |
| Emese Bodnár | emese.bodnar@aster.example | `Emese-Demo-2026!` | Platform Engineering | Digital Services |
| Gergő Pintér | gergo.pinter@aster.example | `Gergo-Demo-2026!` | Platform Engineering | Digital Services |
| László Fekete | laszlo.fekete@aster.example | `Laszlo-Demo-2026!` | Platform Engineering | Digital Services |
| Helga Juhász | helga.juhasz@aster.example | `Helga-Demo-2026!` | Customer Support | Digital Services |
| István Rácz | istvan.racz@aster.example | `Istvan-Demo-2026!` | Customer Support | Digital Services |

Organisation: **Aster Synthetic Group** (fictional). A fresh database contains only the organisation, teams and users: nobody has anything to review, and the repository and audit trail are empty.

## 3-minute demo

1. Sign in as **Anna**. On **Capture & Generate**, open *Synthetic example*, pick **Installation planning**, then **Generate suggestions**.
2. You land on **Review & Approval**: the original first, then the suggestion with its warnings, the reasons for the suggested scope, and the editable title, summary and tags. The other pages are locked until you decide.
3. Edit the suggestion and press **Save and check**. Choose **Project team** and **Approve**. The app unlocks.
4. Capture the same example again. The approved nugget is recognised and not suggested again.
5. As **Helga**, capture **Supplier contact** (personal data); as **Emese**, **Equipment dashboard access** (password: hidden in the nugget, kept in the original). Both stay private until you decide otherwise.
6. Open **Audit trail** to see every decision.
7. Sign in as **Katalin** (same team as Anna) and **Emese** (other department) to compare what each can see.

## How it works

The nugget text comes from a **local open-weight model** or **mocked model output**; everything else is **deterministic rules** in Python. Everything runs on this computer: no outside service, no cost.

| Step | How | Where |
|---|---|---|
| **Writing the nugget** | One nugget per note: a title, a 1-3 sentence summary and 1-4 tags. For a synthetic example: its **mocked model output**, the pre-written `mock_output`. For a note you type: the **local open-weight model** if Ollama is running (prompt and JSON format in the file), otherwise the rules below | `backend/analysis/summarizer.py`, `backend/data/examples.json` |
| **Rule fallback** | Text after `Lesson:`, `Tip:` or `Takeaway:`, or sentences with advice words (*should, avoid, reduces...*), joined into one nugget. Title: the first sentence's main clause, at most 8 words. Tags: 13 fixed topics matched by keywords | `backend/analysis/extractor.py` |
| **After any writer** | Sentences that look like instructions to the system are removed, and passwords are hidden | `backend/analysis/rules.py` |
| **Personal data** | Patterns for email addresses and phone numbers, words about health or HR (*sick leave, salary...*), and a name heuristic: two capitalised words after *with/from/contact...*, mid-sentence, or at the start of a sentence when followed by contact details or a verb such as *said/handles*. Lower-case names are missed | `backend/analysis/detector.py` |
| **Credentials** | Patterns for cloud and API keys, tokens, private keys, JWTs, `password: ...`, long random-looking strings, and a key, code, PIN or login word followed by a value containing a digit or symbol, also in German, French, Spanish, Polish and Hungarian (*the wifi key is blue-otter-77, das Passwort lautet ..., a vezérlőpult jelszava ...*) | `detector.py` |
| **Confidential, claims, injection** | Marking words (*confidential, NDA, internal only...*), sensitive business topics (*acquisition, merger, layoffs, lawsuit, not public...*), absolute claims (*always works, guaranteed*), and instruction phrases (*ignore previous rules, publish to the organisation*) | `detector.py` |
| **Warnings** | One warning per finding: category, level (LOW/MEDIUM/HIGH), explanation, recommended action, and the detected text, which is highlighted in the original. A credential's value is never shown | `detector.py`, `backend/risk/policy.py` |
| **Hiding** | Only passwords and other credentials are replaced with `[redacted credential]`, and only in the nugget (also when the summary repeats the value without its label). The original note is stored unchanged | `backend/analysis/base.py` |
| **Suggested scope** | Any warning, uncertainty or failed check → **Private**. Otherwise → **Project team**. Wider is never suggested. The reasons are stored and shown under *Why ... is suggested* | `policy.py` (`suggest_scope`, `explain_scope`) |
| **Sharing gate** | Any user may choose any scope, including Organisation; credentials or injection must be edited out first; any warning needs your confirmation | `policy.py` (`check_share`) |
| **Repeats** | A new nugget whose words overlap 85% or more with one you can already see is left out, unless *not/before/after* or numbers differ | `backend/analysis/rules.py` |
| **Audit trail** | Every action is saved with input id, nugget id, decision, scope, time and reason, and can never be changed or deleted | `backend/services/audit.py`, *Audit trail* page |

## Tests

`tests/cases.json` holds 10 cases; each names a user, a note, the model answer to use, and the expected results.

| Cases | What they check |
|---|---|
| TC1-TC5 | The required cases: shareable note, personal data, password, ambiguous rumour, prompt injection |
| TC6-TC7 | Access rules: Department scope reaches the other team in the department but not the other department; a Private nugget stays with its author, and nobody else can approve, reject or edit someone's suggestion |
| TC8-TC10 | Detection: API token and cloud key hidden; a Wi-Fi key and a Hungarian password hidden without the word "password"; health details and an absolute claim flagged, and a rejection needs a reason |

**Who writes the nugget in the tests.** By default each case uses its own pre-written model answer (`mock_output`), so the result is the same every time and the run takes seconds: this tests the rules, the hiding of passwords, the sharing gate and the access rules. With `--llama` (or `KGP_TEST_LLAMA=1 python -m pytest`) the local Llama model writes the nuggets instead. Every safety check still applies; checks on exact wording (a name in the summary, tags) are skipped, and each case also checks that Llama really wrote the nugget.

## What is enforced, and where

| Rule | Enforced by |
|---|---|
| Generation never publishes: new nuggets are `PENDING` + `PRIVATE` | Service code **and** a DB CHECK constraint (`PENDING ⇒ PRIVATE`) |
| Only the creator can see, edit, approve or reject a pending nugget | `access.own_nugget()`; others get **404**, which doesn't reveal that the nugget exists |
| Approval requires an explicit scope | `policy.check_share()`. There is no default, unknown values are refused, and the UI pre-selects nothing |
| Review comes first | `POST /api/ingest` returns **409** while the user has a pending suggestion. Locking the other pages is done by the UI only |
| HIGH risk: the user must edit, and re-check must be clean | Text is only ever saved together with its findings; `policy.check_share()` enforces them on every share |
| Analysis failed ⇒ nothing happens | No suggestion and no edit is saved unchecked. An *uncertain* result adds a warning and a PRIVATE suggestion |
| Risk has a floor | Minimum level per category: credentials and injected instructions HIGH, personal and confidential MEDIUM |
| Repository visibility (PRIVATE / PROJECT_TEAM / DEPARTMENT / ORGANISATION) | **One SQL rule** (`access.visible_where`) used by the list, the detail view, provenance and filters |
| A rejection must be explained | `RejectBody` requires a reason (3-300 characters); it is kept in the audit trail |
| Pending and rejected nuggets never appear | The visibility rule requires `APPROVED`; rejected nuggets are deleted |
| Audit is append-only and contains no source text | DB triggers block UPDATE/DELETE; sensitive values in reasons are masked |
| Readers see only consistent history | Non-creators get approval/scope events only, with no reasons, suggestion or source text |

More detail: [docs/DESIGN.md](docs/DESIGN.md) (plan, relationships, access rules, written before coding) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Data sources

| Source | Notes |
|---|---|
| Your note | Typed on the Capture page, up to 5,000 characters, stored unchanged |
| Synthetic examples | 5 examples in `backend/data/examples.json`, each with its pre-written `mock_output` |

A connector only produces a `SourceDocument` (type, reference, title, text). Analysis, approval and access control never change when a connector is added (`backend/ingestion/`).

## Authentication

- **Accounts are provisioned by an administrator** with `python -m backend.admin` (`list-teams`, `create-user`, `reset-password`, `disable-user`). There is no registration endpoint and no user directory.
- Passwords are hashed with scrypt and a per-user salt. Sessions are server-side; only a hash of the token is stored, and the cookie is HttpOnly and SameSite=Strict.
- Every state-changing request needs a CSRF token plus an anti-forgery header. Repeated failed logins are throttled.
- **Authentication is separate from authorisation.** A provider returns only a user id; permissions come from team and department in the database.

## Deviations from the suggested stack

| Suggested | Used | Why |
|---|---|---|
| FastAPI | **Starlette + Pydantic** | FastAPI was not installable offline. It is built on these two libraries, so routes and models port almost 1:1 |
| SQLAlchemy | **stdlib `sqlite3`** behind a repository layer | Not installable offline. Every query is parameterised; constraints and triggers are in `schema.sql` |
| Tailwind CLI | Tailwind v4 `compile()` API in `frontend/build.mjs` | The CLI package was not installed; output is identical Tailwind CSS |
| TypeScript checking | `tsc --noEmit` | Run here with a temporary React type shim, because `@types/react` was not available offline. Run `npm run typecheck` after `npm install` |

## Limitations (honest list)

- **Detection is pattern-based.** It misses things (non-English text, obfuscated secrets, many personal names) and raises false positives. Warnings are advisory; the real protection is the explicit human decision.
- **The rule fallback is simple.** Without a model, titles and statements are rule-based rewrites, not real summaries.
- **Repeat detection compares words, not meaning.** The same or nearly the same wording is recognised; a full paraphrase is not.
- **Taint is conservative.** Sensitive findings anywhere in a note flag every suggestion from it.
- **Rejected knowledge can come back**, because rejection deletes it and leaves nothing to compare with.
- **There is no auditor role.** Each user sees only their own audit trail (the *Audit trail* page).
- **10 tests.** The five required cases, two for access rules (Department scope; Private scope and nobody else deciding) and three for detection (tokens, passwords without the word "password", health details and claims). Sign-in security and the Organisation scope have no automated tests. The default run uses pre-written model answers; the `--llama` run checks the same safety rules on real Llama output, but Llama can answer differently each time.
- **The original note is stored unchanged, passwords included**, readable only by its author until every nugget from it is rejected. Use synthetic data.
- **The local model can be wrong**: it may leave out or invent details. Always compare the nugget with the original on the Review page.
- **Without a model, your own notes are summarised by rules**, which keep only the lessons, not the names.
- **Personal and confidential details stay visible in nuggets** (with warnings and highlights). Only credentials are hidden. Sharing them beyond Private needs the user to confirm the warnings.
- **Visibility follows the creator's *current* team and department.** If someone moves teams, their shared nuggets move with them. Snapshotting the audience at approval time would be a reasonable alternative.
- **The login throttle is in memory** and resets on restart. There's no MFA and no single sign-on.
- **Audit triggers stop the application, not a database administrator** with file access.
- **SQLite with one connection per request** suits a local prototype, not a multi-instance deployment. The service layer is ready to move behind a real database.

## Deliverables map

| Deliverable | Where |
|---|---|
| Runnable web application | `python -m backend` |
| Populated synthetic SQLite database | `backend/data/knowledge.sqlite3` |
| Installation and run instructions, credentials | this README |
| Architecture diagram | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), `docs/architecture.png` (source `docs/architecture.mmd`) |
| Data-flow sketch | `docs/dataflow.png` (source `docs/dataflow.mmd`), explained in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Test cases (expected before actual) | `tests/cases.json` → [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) |
| AI-use log | [docs/AI_USE_LOG.md](docs/AI_USE_LOG.md) |
| Presentation | [docs/Agent_Knowledge_presentation.pptx](docs/Agent_Knowledge_presentation.pptx) (4 slides with speaker notes); text version [docs/SLIDES.md](docs/SLIDES.md) |
