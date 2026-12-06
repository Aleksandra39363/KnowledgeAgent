"""Central knowledge service. Every public method: authorise, change state, write the audit
event - in one transaction. Connectors and the analyst are injected, so new sources
or another analyst never change the approval or access-control logic here."""
from __future__ import annotations

import hashlib
import json
import sqlite3

from .. import access
from ..access import NotFound
from ..analysis.base import AnalysisFailed, Analyst, clean_tags, mask, require_located
from ..db import now, transaction
from ..ingestion.base import ConnectorRegistry, IngestionError, SourceDocument
from ..models import ApproveBody, EditBody, IngestBody, RejectBody, RiskLevel, Scope, ScopeBody, User
from ..risk import policy
from ..risk.policy import ShareRefused
from . import audit

PURGED = "[source text removed: every nugget derived from it was rejected]"
REASON_UNCHECKED = "[reason not kept: it could not be checked for sensitive data]"
REVIEW_FIRST = "Finish your review first: approve or reject every pending suggestion before capturing something new."
MAX_SUGGESTIONS = 6


class KnowledgeService:
    """Analysis always happens outside a transaction, so it never holds the database lock. Whatever
    could have changed meanwhile is re-checked inside the transaction."""

    def __init__(self, conn: sqlite3.Connection, registry: ConnectorRegistry, analyst: Analyst):
        self.conn, self.registry, self.analyst = conn, registry, analyst

    # ----------------------------------------------------------------- ingest
    def _require_review_done(self, user: User) -> None:
        if self.conn.execute("SELECT 1 FROM knowledge_nugget WHERE creator_id = ? AND status = 'PENDING'",
                             (user.id,)).fetchone():
            raise ShareRefused(REVIEW_FIRST, 409)

    def ingest(self, user: User, body: IngestBody) -> dict:
        self._require_review_done(user)
        connector = self.registry.get(body.source_type)
        doc: SourceDocument = connector.fetch(body.model_dump(), user)
        known = self.repository(user)           # only what this user may read anyway
        # the user's own nuggets are also compared as first suggested, so an edited one is still recognised
        before_edit = dict(self.conn.execute(
            "SELECT id, suggested_content FROM knowledge_nugget WHERE creator_id = ?", (user.id,)).fetchall())
        result = self.analyst.analyse(doc.text, doc.title, [
            {"id": n["id"], "content": n["content"], "suggested_content": before_edit.get(n["id"])} for n in known])
        require_located("\n".join([doc.title or "", doc.text]), result.note_findings)
        sensitive = [*result.note_findings, *(f for s in result.suggestions for f in s.findings)]
        titles = {n["id"]: n["title"] for n in known}
        fresh, repeated, seen = [], [], set()
        for s in result.suggestions:
            key = " ".join(s.content.lower().split())
            if s.duplicate_of in titles:
                repeated.append(titles[s.duplicate_of])
            elif len(key) >= 10 and s.title.strip() and key not in seen:
                seen.add(key)
                fresh.append(s)
        repeated = list(dict.fromkeys(repeated))
        if not fresh and repeated:
            raise IngestionError("Nothing new: this knowledge is already in your repository as "
                                 + ", ".join(f"“{t}”" for t in repeated) + ".")
        if not fresh:
            raise IngestionError("No reusable knowledge was found in this input. Nothing was saved.")

        def hide_secrets(t: str | None) -> str | None:         # credentials never appear in a nugget
            return mask(t, sensitive, (policy.SECRET,)) if t else t

        ts = now()
        with transaction(self.conn):
            self._require_review_done(user)                    # a second tab may have captured meanwhile
            cur = self.conn.execute(
                "INSERT INTO input_note (user_id, original_text, source_type, source_reference, source_title,"
                " content_sha256, created_at) VALUES (?,?,?,?,?,?,?)",
                (user.id, doc.text, doc.source_type.value, doc.source_reference,          # the original, unchanged
                 doc.title, hashlib.sha256(doc.text.encode()).hexdigest(), ts))
            input_id = cur.lastrowid
            ids = []
            for s in fresh[:MAX_SUGGESTIONS]:
                a = policy.assess(s, result.note_findings, sensitive)
                # only credentials are hidden; personal and confidential details stay visible, with warnings
                title = hide_secrets(s.title)[:150]
                content = hide_secrets(s.content)[:2000]
                tags = json.dumps(clean_tags([hide_secrets(t) for t in s.topic_tags]))
                cur = self.conn.execute(
                    "INSERT INTO knowledge_nugget (input_id, creator_id, title, content, topic_tags, status,"
                    " sharing_scope, risk_level, initial_risk_level, risk_flags, risk_explanation, classification_ok,"
                    " suggested_scope, scope_reasons, suggested_title, suggested_content, suggested_tags, extractor,"
                    " created_at, updated_at) VALUES (?,?,?,?,?,'PENDING','PRIVATE',?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (input_id, user.id, title, content, tags, a.level.value, a.level.value, json.dumps(a.flags),
                     json.dumps(a.findings), int(a.classification_ok), policy.suggest_scope(a).value,
                     json.dumps(policy.explain_scope(a)), title, content,
                     tags, result.producer_label or self.analyst.label, ts, ts))
                nid = cur.lastrowid
                ids.append(nid)
                audit.record(self.conn, actor=user, action="CREATED", input_id=input_id, nugget_id=nid,
                             new_status="PENDING", new_scope="PRIVATE",
                             reason=f"Suggested by {result.producer or self.analyst.id}; risk {a.level.value}")
        return {"input": self.get_input(user, input_id), "nuggets": [self.get_own(user, i) for i in ids],
                "already_known": repeated}

    # ----------------------------------------------------------------- reads
    def get_input(self, user: User, input_id: int) -> dict:
        row = self.conn.execute("SELECT * FROM input_note WHERE id = ? AND user_id = ?", (input_id, user.id)).fetchone()
        if not row:
            raise NotFound("input")
        return dict(row)

    def _serialise(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        for k in ("topic_tags", "risk_flags", "risk_explanation", "suggested_tags"):
            d[k] = json.loads(d[k])
        d["classification_ok"] = bool(d["classification_ok"])
        d["human_edited"] = bool(d["human_edited"])
        d["scope_reasons"] = json.loads(d["scope_reasons"])
        return d

    def get_own(self, user: User, nugget_id: int) -> dict:
        return self._serialise(access.own_nugget(self.conn, user, nugget_id))

    def pending(self, user: User) -> list[dict]:
        rows = self.conn.execute("SELECT n.*, i.source_type, i.source_reference, i.source_title,"
                                 " i.original_text, i.created_at AS input_created_at FROM knowledge_nugget n"
                                 " JOIN input_note i ON i.id = n.input_id WHERE n.creator_id = ? AND n.status = 'PENDING'"
                                 " ORDER BY n.created_at DESC, n.id DESC", (user.id,)).fetchall()
        return [self._serialise(r) for r in rows]

    # ------------------------------------------------------------------ edit
    def _clean_reason(self, reason: str | None) -> str | None:
        """Free-text reasons go into a permanent log, so sensitive values are masked first. If that fails,
        the decision still goes ahead and only the reason is dropped."""
        if not reason:
            return None
        try:
            found = self.analyst.check(reason).findings
            require_located(reason, found)
        except AnalysisFailed:
            return REASON_UNCHECKED
        return mask(reason, found)

    def edit(self, user: User, nugget_id: int, body: EditBody) -> dict:
        n = access.own_nugget(self.conn, user, nugget_id, "PENDING")
        if (body.title, body.content, body.topic_tags) == (n["title"], n["content"], json.loads(n["topic_tags"])):
            raise ShareRefused("Nothing changed.")
        checked = self.analyst.check("\n".join([body.title, body.content, *body.topic_tags]))
        reason = self._clean_reason(body.reason)
        tags = body.topic_tags or clean_tags([mask(t, checked.findings, (policy.SECRET,)) for t in checked.topic_tags])
        a = policy.after_edit(checked.findings, json.loads(n["risk_explanation"]))
        with transaction(self.conn):
            cur = self.conn.execute(
                "UPDATE knowledge_nugget SET title=?, content=?, topic_tags=?, human_edited=1, risk_level=?,"
                " risk_flags=?, risk_explanation=?, updated_at=? WHERE id=? AND status='PENDING'",
                (body.title, body.content, json.dumps(tags), a.level.value, json.dumps(a.flags),
                 json.dumps(a.findings), now(), nugget_id))
            if cur.rowcount == 0:                              # decided in another tab meanwhile
                raise NotFound("nugget")
            audit.record(self.conn, actor=user, action="EDITED", input_id=n["input_id"], nugget_id=nugget_id,
                         previous_status="PENDING", new_status="PENDING", previous_scope="PRIVATE",
                         new_scope="PRIVATE", reason=reason)
        return self.get_own(user, nugget_id)

    # -------------------------------------------------------------- decisions
    def _gate(self, user: User, n: sqlite3.Row, scope: Scope | None, acknowledged: bool) -> None:
        """Uses the findings stored with the text: the text only ever changes together with its findings."""
        current = policy.current_text(json.loads(n["risk_explanation"]), bool(n["human_edited"]))
        if not n["classification_ok"]:
            current.classification_ok = False
        policy.check_share(user, scope, current=current, initial_level=RiskLevel(n["initial_risk_level"]),
                           human_edited=bool(n["human_edited"]), acknowledged=acknowledged)

    def approve(self, user: User, nugget_id: int, body: ApproveBody) -> dict:
        seen = access.own_nugget(self.conn, user, nugget_id, "PENDING")
        self._gate(user, seen, body.scope, body.acknowledge_risk)
        reason = self._clean_reason(body.justification)
        ts = now()
        with transaction(self.conn):
            n = access.own_nugget(self.conn, user, nugget_id, "PENDING")
            if any(n[k] != seen[k] for k in ("title", "content", "topic_tags")):
                raise ShareRefused("This suggestion was edited meanwhile. Review the new text first.", 409)
            self.conn.execute("UPDATE knowledge_nugget SET status='APPROVED', sharing_scope=?, approved_by=?,"
                              " approved_at=?, updated_at=? WHERE id=? AND status='PENDING'",
                              (body.scope.value, user.id, ts, ts, nugget_id))
            audit.record(self.conn, actor=user, action="APPROVED", input_id=n["input_id"], nugget_id=nugget_id,
                         previous_status="PENDING", new_status="APPROVED", previous_scope="PRIVATE",
                         new_scope=body.scope.value, reason=reason)
        return self.get_own(user, nugget_id)

    def reject(self, user: User, nugget_id: int, body: RejectBody) -> dict:
        """Rejection deletes the nugget; a minimal audit event (ids, statuses, optional reason) remains."""
        access.own_nugget(self.conn, user, nugget_id, "PENDING")
        reason = self._clean_reason(body.reason)
        with transaction(self.conn):
            n = access.own_nugget(self.conn, user, nugget_id, "PENDING")
            self.conn.execute("DELETE FROM knowledge_nugget WHERE id = ? AND status = 'PENDING'", (nugget_id,))
            audit.record(self.conn, actor=user, action="REJECTED", input_id=n["input_id"], nugget_id=nugget_id,
                         previous_status="PENDING", new_status="REJECTED", previous_scope="PRIVATE",
                         new_scope=None, reason=reason)
            left = self.conn.execute("SELECT COUNT(*) FROM knowledge_nugget WHERE input_id = ?",
                                     (n["input_id"],)).fetchone()[0]
            if left == 0:                                # nothing derived remains -> drop the source text
                self.conn.execute("UPDATE input_note SET original_text = ? WHERE id = ?", (PURGED, n["input_id"]))
        return {"id": nugget_id, "status": "REJECTED", "deleted": True}

    def change_scope(self, user: User, nugget_id: int, body: ScopeBody) -> dict:
        n = access.own_nugget(self.conn, user, nugget_id, "APPROVED")
        if body.scope.value == n["sharing_scope"]:
            raise ShareRefused("The nugget already has this scope.")
        self._gate(user, n, body.scope, body.acknowledge_risk)
        reason = self._clean_reason(body.reason)
        with transaction(self.conn):
            self.conn.execute("UPDATE knowledge_nugget SET sharing_scope=?, updated_at=? WHERE id=?",
                              (body.scope.value, now(), nugget_id))
            audit.record(self.conn, actor=user, action="SCOPE_CHANGED", input_id=n["input_id"], nugget_id=nugget_id,
                         previous_status="APPROVED", new_status="APPROVED", previous_scope=n["sharing_scope"],
                         new_scope=body.scope.value, reason=reason)
        return self.get_own(user, nugget_id)

    # ------------------------------------------------------------- repository
    REPO_SELECT = ("SELECT n.id, n.title, n.content, n.topic_tags, n.sharing_scope, n.risk_level, n.approved_at,"
                   " n.human_edited, n.creator_id, c.name AS creator_name, t.name AS team_name, cd.id AS department_id,"
                   " cd.name AS department_name, i.source_type ")
    REPO_JOINS = " JOIN project_team t ON t.id = c.project_team_id JOIN input_note i ON i.id = n.input_id"

    def repository(self, user: User, *, q: str = "", topic: str = "", department_id: int | None = None,
                   scope: str = "") -> list[dict]:
        where, params = access.visible_where(user)
        if q:
            where += " AND (n.title LIKE ? ESCAPE '\\' OR n.content LIKE ? ESCAPE '\\')"
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            params += [like, like]
        if topic:
            where += " AND EXISTS (SELECT 1 FROM json_each(n.topic_tags) WHERE json_each.value = ?)"
            params.append(topic)
        if department_id:
            where += " AND cd.id = ?"
            params.append(department_id)
        if scope:
            where += " AND n.sharing_scope = ?"
            params.append(scope)
        rows = self.conn.execute(f"{self.REPO_SELECT} {access.VISIBLE_FROM}{self.REPO_JOINS} WHERE {where}"
                                 " ORDER BY n.approved_at DESC, n.id DESC", params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["topic_tags"] = json.loads(d["topic_tags"])
            d["is_mine"] = d["creator_id"] == user.id
            d["human_edited"] = bool(d["human_edited"])
            out.append(d)
        return out

    def facets(self, user: User) -> dict:
        items = self.repository(user)
        return {"topics": sorted({t for i in items for t in i["topic_tags"]}),
                "departments": sorted({(i["department_id"], i["department_name"]) for i in items}),
                "scopes": sorted({i["sharing_scope"] for i in items}, key=lambda s: Scope(s).rank)}

    def get_visible(self, user: User, nugget_id: int) -> dict:
        where, params = access.visible_where(user)
        row = self.conn.execute(f"{self.REPO_SELECT} {access.VISIBLE_FROM}{self.REPO_JOINS} WHERE n.id = ? AND {where}",
                                [nugget_id, *params]).fetchone()
        if not row:
            raise NotFound("nugget")
        d = dict(row)
        d["topic_tags"] = json.loads(d["topic_tags"])
        d["is_mine"] = d["creator_id"] == user.id
        d["human_edited"] = bool(d["human_edited"])
        return d

    # ------------------------------------------------------------------ audit
    def audit_trail(self, user: User) -> list[dict]:
        """The user's own audit events. Nobody can see another user's trail."""
        return audit.own_events(self.conn, user)

    # ------------------------------------------------------------- provenance
    def provenance(self, user: User, nugget_id: int) -> dict:
        """Timeline: original input → suggestion → human edit → approval → final scope.
        The creator sees everything; other authorised readers see only what the shared scope implies."""
        mine = self.conn.execute("SELECT * FROM knowledge_nugget WHERE id = ? AND creator_id = ?",
                                 (nugget_id, user.id)).fetchone()
        if mine:
            n = self._serialise(mine)
            inp = dict(self.conn.execute("SELECT * FROM input_note WHERE id = ?", (n["input_id"],)).fetchone())
            events = audit.own_events(self.conn, user, nugget_id)
            return {"viewer": "creator", "nugget": n, "input": inp, "events": list(reversed(events)),
                    "steps": _steps_creator(n, inp, list(reversed(events)))}
        if not access.can_view(self.conn, user, nugget_id):
            raise NotFound("nugget")
        n = self.get_visible(user, nugget_id)
        events = audit.shared_events(self.conn, nugget_id)
        return {"viewer": "reader", "nugget": n, "events": events, "steps": _steps_reader(n, events)}


def _steps_creator(n: dict, inp: dict, events: list[dict]) -> list[dict]:
    approved = next((e for e in events if e["action"] == "APPROVED"), None)
    edits = [e for e in events if e["action"] == "EDITED"]
    return [
        {"step": "Original input", "kind": "input", "at": inp["created_at"],
         "detail": f"{inp['source_type'].replace('_', ' ').title()}"
                   + (f" · {inp['source_reference']}" if inp["source_reference"] else ""), "text": inp["original_text"]},
        {"step": "Suggestion", "kind": "suggestion", "at": n["created_at"], "detail": n["extractor"],
         "title": n["suggested_title"], "text": n["suggested_content"], "tags": n["suggested_tags"]},
        {"step": "Human-edited version", "kind": "edit", "at": edits[-1]["timestamp"] if edits else None,
         "detail": f"{len(edits)} edit(s)" if edits else "Not edited - suggestion text kept",
         "title": n["title"] if edits else None, "text": n["content"] if edits else None},
        {"step": "Approval decision", "kind": "approval", "at": approved["timestamp"] if approved else None,
         "detail": ("Approved by you" + (f" · “{approved['reason']}”" if approved and approved["reason"] else ""))
                   if approved else "Pending your review"},
        {"step": "Final sharing scope", "kind": "scope", "at": n["updated_at"] if approved else None,
         "detail": _scope_text(n["sharing_scope"]) if approved else "Private (pending review)"},
    ]


def _steps_reader(n: dict, events: list[dict]) -> list[dict]:
    approved = next((e for e in events if e["action"] == "APPROVED"), None)
    return [
        {"step": "Original input", "kind": "input", "at": None, "detail": "Creator's own source (not shared)"},
        {"step": "Suggestion", "kind": "suggestion", "at": None, "detail": "Visible to the creator only"},
        {"step": "Human-edited version", "kind": "edit", "at": None,
         "detail": "Edited by the creator before approval" if n["human_edited"] else "Approved without edits"},
        {"step": "Approval decision", "kind": "approval", "at": approved["timestamp"] if approved else n["approved_at"],
         "detail": f"Approved by {n['creator_name']}"},
        {"step": "Final sharing scope", "kind": "scope", "at": None, "detail": _scope_text(n["sharing_scope"])},
    ]


def _scope_text(scope: str) -> str:
    return {"PRIVATE": "Private - only the author", "PROJECT_TEAM": "Project team - members of the author's team",
            "DEPARTMENT": "Department - everyone in the author's department",
            "ORGANISATION": "Organisation - every member"}[scope]
