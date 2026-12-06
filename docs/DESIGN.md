# Design: plan, data model and access rules


## 1. Inspection and stack decision

| Brief suggests | Available offline | Decision |
|---|---|---|
| React + TypeScript | React 19, TypeScript 6, esbuild 0.28 | **Used.** Bundled with esbuild |
| Tailwind CSS | tailwindcss 4.3 (core package, no CLI) | **Used.** A small build script calls Tailwind's `compile()` API directly |
| FastAPI | not installed; Starlette 1.7, Pydantic 2.13 and uvicorn are | **Starlette + Pydantic** (the two libraries FastAPI is built on). Routes and models port to FastAPI almost line for line |
| SQLAlchemy | not installed | **stdlib `sqlite3`** behind a repository layer. Every query is parameterised, and constraints and triggers live in `schema.sql` |
| Password hashing | `hashlib.scrypt` (stdlib) | scrypt with a per-user random salt, compared in constant time |
| Web page extraction | requests, BeautifulSoup, lxml | Used for public URL ingestion |

The built frontend (`backend/static/`) is committed, so running the app needs only Python. Node is needed only to rebuild the UI.

## 2. Implementation plan (priority order from the brief)

1. Schema with foreign keys, CHECK constraints and append-only triggers, plus seed data.
2. Authentication: provider interface, local password provider, server-side sessions, CSRF, admin CLI. **Separate from** access control.
3. Ingestion connectors, the mock extractor and risk detection.
4. Review and approval service with gates.
5. Visibility enforcement (one SQL rule) for the repository.
6. Audit events and provenance timeline.
7. React UI.
8. Tests (expected outcomes written first) and documentation.

## 3. Database relationships

```
Organisation 1─* Department 1─* ProjectTeam 1─* User
User 1─* InputNote 1─* KnowledgeNugget
User 1─* KnowledgeNugget (creator_id)
InputNote / KnowledgeNugget / User ─* AuditEvent   (nugget_id is NOT a foreign key: a rejected nugget is deleted, its audit event stays)
User 1─* UserIdentity     (future SSO subjects, e.g. Entra ID object id)
User 1─* AuthSession      (server-side sessions; token stored only as a hash)
```

Key constraints:

- `user.department_id` must match the department of `user.project_team_id`. A composite foreign key to `project_team(id, department_id)` enforces this, so the derived department stays consistent.
- `knowledge_nugget.status ∈ {PENDING, APPROVED, REJECTED}` and `sharing_scope ∈ {PRIVATE, PROJECT_TEAM, DEPARTMENT, ORGANISATION}`.
- `status='PENDING'` implies `sharing_scope='PRIVATE'`. **The database itself refuses a pending nugget with a wider scope.**
- `status='APPROVED'` implies `approved_by = creator_id` and `approved_at` is set (users approve only their own nuggets).
- `audit_event` rejects UPDATE and DELETE (triggers).
- `input_note.source_type ∈ {USER_INPUT, SYNTHETIC_EXAMPLE, WEB_PAGE}` plus the planned connector types.

## 4. Access-control rules

Authentication answers "who are you". It produces a user id and nothing else. Authorisation comes only from **database membership** (team, department) and the **admin-assigned `max_share_scope`**, never from identity-provider claims.

| Action | Allowed when |
|---|---|
| See or edit a PENDING nugget | viewer is its creator (otherwise **404**) |
| Approve or reject | viewer is its creator **and** status is PENDING |
| Change the scope of an APPROVED nugget | viewer is its creator |
| See an APPROVED nugget in the repository | PRIVATE: viewer is the creator · PROJECT_TEAM: viewer's team = creator's team · DEPARTMENT: viewer's department = creator's department · ORGANISATION: any active user in the organisation |
| See an input note's text | viewer is its submitter |
| See audit history | creator: everything about their own nuggets and inputs · other viewers of an approved nugget: only its approval and scope events, **without reasons or source text** |

Approval gates (checked on the server, in this order):

1. An explicit scope is required. There is no default, and an unknown value is refused.
2. The scope must be ≤ the user's `max_share_scope`.
3. If risk classification failed or is uncertain, **only PRIVATE** is allowed.
4. The current text is re-scanned. A HIGH finding (credential, injected instruction) means **only PRIVATE**.
5. A nugget that was HIGH risk when generated must have been **edited by the user** before it can go beyond PRIVATE.
6. MEDIUM or HIGH risk needs an explicit acknowledgement for any scope beyond PRIVATE.

Generation never publishes: new nuggets are always `PENDING` and `PRIVATE`. The suggested scope is advisory and capped at PROJECT_TEAM (the narrowest useful audience). Any risk finding drops the suggestion to PRIVATE.

## 5. Ingestion architecture

A `Connector` turns a request into a `SourceDocument`:

```
source_type, source_reference, title, text, retrieved_at, submitted_by, source_visibility, metadata
```

The knowledge service only ever sees `SourceDocument`s. Adding a connector never touches extraction, approval or access control.

- **Working now:** `USER_INPUT` (manual text), `SYNTHETIC_EXAMPLE`, `WEB_PAGE` (public URL).
- **Planned:** Gmail / Google Workspace, Outlook, SharePoint, Google Drive, internal repository. Each declares its minimal OAuth scopes and has `status="planned"`.
- **Rule for private sources:** `source_visibility="user_private"`. Being able to read the source does not grant a right to share it, so the suggested scope is capped at PRIVATE and a `PRIVATE_SOURCE` warning is added. Human review is still required.
- **Web page safeguards:**
  - http/https only, standard ports, no credentials in the URL;
  - the host must not resolve to a private, loopback, link-local or reserved address (SSRF guard), and every redirect is re-checked;
  - robots.txt is respected, and pages marked `noai` or `noindex` are refused;
  - HTML only, at most 2 MB and 10 s;
  - only a 5,000-character excerpt is stored, and the original URL is kept and shown.
