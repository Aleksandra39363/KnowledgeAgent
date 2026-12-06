-- Internal Knowledge Sharing & Governance Platform - SQLite schema.
-- Invariants that must hold whichever code path writes are enforced here.
PRAGMA foreign_keys = ON;
PRAGMA user_version = 2;

CREATE TABLE organisation (
  id    INTEGER PRIMARY KEY,
  name  TEXT NOT NULL UNIQUE
);

CREATE TABLE department (
  id               INTEGER PRIMARY KEY,
  name             TEXT NOT NULL,
  organisation_id  INTEGER NOT NULL REFERENCES organisation(id),
  UNIQUE (organisation_id, name)
);

CREATE TABLE project_team (
  id             INTEGER PRIMARY KEY,
  name           TEXT NOT NULL,
  department_id  INTEGER NOT NULL REFERENCES department(id),
  UNIQUE (department_id, name),
  UNIQUE (id, department_id)
);

-- "user" is reserved in SQL, hence app_user.
CREATE TABLE app_user (
  id               INTEGER PRIMARY KEY,
  name             TEXT NOT NULL,
  email            TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash    TEXT,                 -- NULL for SSO-only accounts (future)
  project_team_id  INTEGER NOT NULL,
  department_id    INTEGER NOT NULL,
  is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
  created_at       TEXT NOT NULL,
  -- department is derived from the team and kept consistent by this composite FK
  FOREIGN KEY (project_team_id, department_id) REFERENCES project_team(id, department_id)
);

-- Server-side sessions; only a SHA-256 of the session token is stored.
CREATE TABLE auth_session (
  token_hash  TEXT PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES app_user(id),
  csrf_token  TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  expires_at  TEXT NOT NULL
);

CREATE TABLE input_note (
  id                INTEGER PRIMARY KEY,
  user_id           INTEGER NOT NULL REFERENCES app_user(id),
  original_text     TEXT NOT NULL,       -- credentials masked before storage; purged when nothing derived from it remains
  source_type       TEXT NOT NULL CHECK (source_type IN
                      ('USER_INPUT','SYNTHETIC_EXAMPLE')),
  source_reference  TEXT,                -- example id
  source_title      TEXT,
  -- own: written by the submitter · public: public web · user_private / restricted: third-party private sources
  source_visibility TEXT NOT NULL DEFAULT 'own'
                      CHECK (source_visibility IN ('own','public','user_private','restricted')),
  content_sha256    TEXT NOT NULL,       -- fingerprint of the text as ingested (provenance)
  created_at        TEXT NOT NULL        -- ingestion timestamp
);

CREATE TABLE knowledge_nugget (
  -- AUTOINCREMENT: ids of rejected (deleted) nuggets are never reused, so their audit events
  -- can never be attached to a later nugget
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  input_id         INTEGER NOT NULL REFERENCES input_note(id),
  creator_id       INTEGER NOT NULL REFERENCES app_user(id),
  title            TEXT NOT NULL,
  content          TEXT NOT NULL,
  topic_tags       TEXT NOT NULL DEFAULT '[]',          -- JSON array
  status           TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
  sharing_scope    TEXT NOT NULL DEFAULT 'PRIVATE'
                     CHECK (sharing_scope IN ('PRIVATE','PROJECT_TEAM','DEPARTMENT','ORGANISATION')),
  risk_level       TEXT NOT NULL CHECK (risk_level IN ('LOW','MEDIUM','HIGH')),   -- current text
  initial_risk_level TEXT NOT NULL CHECK (initial_risk_level IN ('LOW','MEDIUM','HIGH')),
  risk_flags       TEXT NOT NULL DEFAULT '[]',          -- JSON array of categories
  risk_explanation TEXT NOT NULL DEFAULT '[]',          -- JSON array of {category, level, explanation, recommended_action}
  classification_ok INTEGER NOT NULL DEFAULT 1 CHECK (classification_ok IN (0,1)),
  suggested_scope  TEXT NOT NULL CHECK (suggested_scope IN ('PRIVATE','PROJECT_TEAM','DEPARTMENT','ORGANISATION')),
  scope_reasons    TEXT NOT NULL DEFAULT '[]',          -- JSON array: why suggested_scope was chosen
  -- frozen suggestion (provenance)
  suggested_title   TEXT NOT NULL,
  suggested_content TEXT NOT NULL,
  suggested_tags    TEXT NOT NULL DEFAULT '[]',
  extractor         TEXT NOT NULL,
  human_edited     INTEGER NOT NULL DEFAULT 0 CHECK (human_edited IN (0,1)),
  approved_by      INTEGER REFERENCES app_user(id),
  approved_at      TEXT,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL,
  -- generation is not publication: a pending nugget is always private
  CHECK (status <> 'PENDING' OR sharing_scope = 'PRIVATE'),
  -- users approve only their own nuggets, and an approval is always attributed and timed
  CHECK (status <> 'APPROVED' OR (approved_by = creator_id AND approved_at IS NOT NULL)),
  CHECK (approved_by IS NULL OR approved_by = creator_id)
);
CREATE INDEX idx_nugget_visibility ON knowledge_nugget(status, sharing_scope, creator_id);

CREATE TABLE audit_event (
  id              INTEGER PRIMARY KEY,
  input_id        INTEGER REFERENCES input_note(id),
  nugget_id       INTEGER,               -- deliberately not a FK: rejected nuggets are deleted, their event remains
  actor_id        INTEGER NOT NULL REFERENCES app_user(id),
  action          TEXT NOT NULL CHECK (action IN ('CREATED','EDITED','APPROVED','REJECTED','SCOPE_CHANGED')),
  previous_status TEXT,
  new_status      TEXT,
  previous_scope  TEXT,
  new_scope       TEXT,
  reason          TEXT,                  -- redacted; never source text
  timestamp       TEXT NOT NULL
);
CREATE INDEX idx_audit_nugget ON audit_event(nugget_id);

CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_event
BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_event
BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END;
-- Only pending nuggets can be deleted (= rejection). Approved knowledge is never silently removed.
CREATE TRIGGER nugget_delete_only_pending BEFORE DELETE ON knowledge_nugget
WHEN OLD.status <> 'PENDING'
BEGIN SELECT RAISE(ABORT, 'only pending nuggets can be deleted (rejected)'); END;
