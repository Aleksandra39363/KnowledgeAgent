# Architecture and data flow

![Architecture and data flow](architecture.png)

Source: [`architecture.mmd`](architecture.mmd) (Mermaid). The numbers on the arrows follow one note from capture to sharing.

Everything runs on one computer. The only AI model is a free open-weight model (Llama 3.2 3B) served by Ollama on the same machine; no text is sent to an outside service.

## Data-flow sketch

![Data-flow sketch](dataflow.png)

Source: [`dataflow.mmd`](dataflow.mmd). Circles are processing steps, cylinders are stored data, rectangles are people and the local model. Each arrow names the data that moves: the original note is stored unchanged (1), only the nugget has passwords hidden (3), every action is written to the audit trail (3, 4), and colleagues only ever receive approved nuggets within their scope (5).

## Layers

| Layer | Code | Responsibility |
|---|---|---|
| Frontend | `frontend/src` (React + TypeScript + Tailwind) | Four pages: Capture, Review & Approval, Knowledge Repository, Audit trail. It holds no rule it relies on; the server re-checks everything |
| HTTP and security | `backend/app.py`, `backend/auth/` | Sign-in (scrypt password hashes, login throttle), server-side sessions, CSRF token and anti-forgery header, input validation, security headers |
| Sources | `backend/ingestion/` | A typed note or a synthetic example, turned into one `SourceDocument` |
| Analysis | `backend/analysis/` | Who writes the nugget (`summarizer.py`: local model or mocked model output; `extractor.py`: rule fallback), what is sensitive (`detector.py`), hiding passwords (`base.py`), recognising repeats (`rules.py`) |
| Risk policy | `backend/risk/policy.py` | Risk level, suggested scope and the reasons for it, the sharing gate |
| Knowledge service | `backend/services/knowledge.py` | Capture, edit, approve, reject, change scope, repository, history. Each action is one database transaction **including its audit event** |
| Access rules | `backend/access.py` | One SQL visibility rule used by every list and detail view |
| Audit | `backend/services/audit.py` | Append-only events; each user sees their own trail |
| Data | `backend/schema.sql`, `db.py`, `seed.py`, `admin.py` | Constraints and triggers, the empty initial state (organisation, teams, 10 users), account administration |

## Data flow: capturing a note (arrows 1 to 5)

1. **Capture.** The browser sends a typed note or the id of a synthetic example. The session and CSRF token are checked. If the user still has an undecided suggestion, the request is refused (**409**): review comes first.
2. **Source.** The note or example becomes a `SourceDocument` (text, title, reference).
3. **Writing the nugget.** One nugget per note: a title, a 1-3 sentence summary and 1-4 tags, written by:
   - **mocked model output** for a synthetic example: its pre-written `mock_output`, instantly;
   - the **local open-weight model**, Llama 3.2 3B through Ollama (`http://127.0.0.1:11434`), for a note the user types;
   - the **rule-based extractor**, for a typed note when Ollama is not running.
4. **Checking.** Deterministic rules scan the original note and the summary for personal data, passwords and tokens, confidential topics, unsupported claims and injected instructions. Sentences that look like instructions to the system are removed from the summary. A nugget that repeats one the user can already see is left out.
5. **Saving.** In one transaction: the **original note unchanged**, the nugget with **passwords hidden** (`[redacted credential]`), its warnings, risk level, suggested scope with reasons, status `PENDING` and scope `PRIVATE`, and a `CREATED` audit event.

## Decisions (arrow 6)

| Action | Checks, in order | Result |
|---|---|---|
| **Edit** (Save and check) | Own pending nugget · re-scan the new text | Text and warnings saved together, `EDITED` event |
| **Approve** | Own pending nugget · a scope is given · checks completed · no high-risk content in the current text · a high-risk suggestion has been edited · warnings confirmed by the user | `APPROVED` event with scope and justification |
| **Reject** | Own pending nugget · **a reason of 3-300 characters** | Nugget deleted; `REJECTED` event with the reason. The original note is deleted when nothing derived from it remains |
| **Change scope** (repository) | Own approved nugget · the same sharing gate | `SCOPE_CHANGED` event |

Any user may choose any scope, including Organisation. What limits sharing is the content: high-risk text must be edited first, and every warning must be confirmed.

## Browsing (arrow 7)

The repository, the detail view and its history all use one SQL rule (`access.visible_where`):

| Scope | Who sees the nugget |
|---|---|
| Private | Only the author |
| Project team | Members of the author's project team |
| Department | Everyone in the author's department |
| Organisation | Everyone |

Pending and rejected nuggets are never shown. A nugget outside your scope returns **404**, whether you reach it through the page, a changed URL or the API.

## Adding a source

A new source only implements `fetch(payload, user)` and returns a `SourceDocument`. Analysis, the sharing gate, access rules and the audit trail stay as they are.

## Scaling path

- Replace SQLite with a server database behind `db.py`.
- Move sessions and the login throttle to a shared store.
- Run the model on a server with a GPU, or use a larger open-weight model, behind the same `summarise()` interface.
