"""HTTP layer (Starlette + Pydantic). Thin: authenticate, validate, call the service, map errors.

FastAPI is built on exactly these two libraries; each route here maps 1:1 to a FastAPI route
if FastAPI becomes available.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import access
from .access import NotFound
from .analysis.base import AnalysisFailed
from .analysis.rules import RuleAnalyst
from .analysis.summarizer import MockedModel, OllamaModel
from .auth import sessions
from .auth.providers import LocalPasswordProvider
from .config import Settings
from .db import connect, ensure_database
from .ingestion.base import ConnectorRegistry, IngestionError
from .ingestion.connectors import ManualTextConnector, SyntheticExampleConnector
from .models import ApproveBody, EditBody, IngestBody, LoginBody, RejectBody, ScopeBody, User
from .risk.policy import ShareRefused
from .services.knowledge import KnowledgeService

STATIC = Path(__file__).resolve().parent / "static"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def build_registry() -> tuple[ConnectorRegistry, SyntheticExampleConnector]:
    reg = ConnectorRegistry()
    examples = SyntheticExampleConnector()
    for c in (ManualTextConnector(), examples):
        reg.register(c)
    return reg, examples


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp


def create_app(settings: Settings | None = None, *, analyst=None) -> Starlette:
    s = settings or Settings()
    ensure_database(s.database)
    registry, examples = build_registry()
    models = {"ollama": [OllamaModel(s.ollama_url, s.ollama_model, s.ollama_timeout_s)],
              "mock": [MockedModel(examples.examples.values())], "rules": []}
    # synthetic examples: their pre-written answer; notes the user writes: Llama; Llama not running: the rules
    models["auto"] = models["mock"] + models["ollama"]
    if s.summarizer not in models:
        raise ValueError("KGP_SUMMARIZER must be auto, ollama, mock or rules")
    analyst = analyst or RuleAnalyst(models[s.summarizer])
    throttle = sessions.LoginThrottle(s.login_max_failures, s.login_window_s)

    def db() -> sqlite3.Connection:
        return connect(s.database)

    def err(status: int, message: str, **extra) -> JSONResponse:
        return JSONResponse({"error": message, **extra}, status_code=status)

    async def parse(request: Request, model):
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise ShareRefused("Expected a JSON body.", 415)
        try:
            return model.model_validate(json.loads(await request.body() or b"{}"))
        except json.JSONDecodeError:
            raise ShareRefused("Malformed JSON.", 400)

    def handler(fn, *, auth=True):
        """Wrap an endpoint: open a DB connection, authenticate, enforce CSRF, map domain errors."""
        async def endpoint(request: Request):
            conn = db()
            try:
                if request.method in UNSAFE and request.headers.get("x-requested-with") != "kgp":
                    return err(403, "Missing anti-forgery header.")
                user = None
                if auth:
                    resolved = sessions.resolve(conn, request.cookies.get(sessions.COOKIE))
                    if not resolved:
                        return err(401, "Sign in required.")
                    user, csrf = resolved
                    if request.method in UNSAFE and request.headers.get("x-csrf-token") != csrf:
                        return err(403, "Invalid or missing CSRF token.")
                return await fn(request, conn, user)
            except NotFound:
                return err(404, "Not found.")
            except ShareRefused as e:
                return err(e.http_status, str(e))
            except AnalysisFailed as e:
                return err(503, str(e))
            except IngestionError as e:
                return err(422, str(e))
            except ValidationError as e:     # never echo submitted values (could be a password)
                return err(422, "Invalid input.", details=[
                    {"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in e.errors()])
            finally:
                conn.close()
        return endpoint

    def svc(conn) -> KnowledgeService:
        return KnowledgeService(conn, registry, analyst)

    def user_json(u: User, csrf: str | None = None) -> dict:
        d = {"id": u.id, "name": u.name, "email": u.email, "team": u.team_name, "department": u.department_name}
        if csrf:
            d["csrf_token"] = csrf
        return d

    # ------------------------------------------------------------------ auth
    async def login(request, conn, _):
        body = await parse(request, LoginBody)
        client = request.client.host if request.client else "?"
        if throttle.blocked(body.email, client):
            return err(429, "Too many failed attempts. Try again later.")
        result = LocalPasswordProvider(conn).authenticate(body.email, body.password)
        if not result.ok:
            throttle.failure(body.email, client)
            return err(401, "Email or password is incorrect.")       # same message for unknown, wrong, disabled
        throttle.success(body.email, client)
        token, csrf = sessions.create_session(conn, result.user_id, s.session_hours)
        resp = JSONResponse({"user": user_json(sessions.load_user(conn, result.user_id), csrf)})
        resp.set_cookie(sessions.COOKIE, token, max_age=s.session_hours * 3600, httponly=True, samesite="strict",
                        secure=s.secure_cookies, path="/")
        return resp

    async def logout(request, conn, _):
        sessions.destroy_session(conn, request.cookies.get(sessions.COOKIE))
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(sessions.COOKIE, path="/")
        return resp

    async def me(request, conn, _):
        resolved = sessions.resolve(conn, request.cookies.get(sessions.COOKIE))
        if not resolved:
            return err(401, "Sign in required.")
        return JSONResponse({"user": user_json(*resolved)})

    # ------------------------------------------------------------- knowledge
    async def meta(request, conn, user):
        return JSONResponse({"examples": examples.list(), "scopes": access.scope_options()})

    async def ingest(request, conn, user):
        body = await parse(request, IngestBody)
        return JSONResponse(await run_in_threadpool(svc(conn).ingest, user, body), status_code=201)

    async def pending(request, conn, user):
        return JSONResponse(svc(conn).pending(user))

    async def nugget(request, conn, user):
        nid = request.path_params["nid"]
        k = svc(conn)
        try:
            return JSONResponse({"view": "owner", **k.get_own(user, nid)})
        except NotFound:
            return JSONResponse({"view": "reader", **k.get_visible(user, nid)})

    async def decide(action, request, user, model):
        body = await parse(request, model)           # in a thread: analysis must not block other users
        return JSONResponse(await run_in_threadpool(action, user, request.path_params["nid"], body))

    async def edit(request, conn, user):
        return await decide(svc(conn).edit, request, user, EditBody)

    async def approve(request, conn, user):
        return await decide(svc(conn).approve, request, user, ApproveBody)

    async def reject(request, conn, user):
        return await decide(svc(conn).reject, request, user, RejectBody)

    async def scope(request, conn, user):
        return await decide(svc(conn).change_scope, request, user, ScopeBody)

    async def audit_trail(request, conn, user):
        return JSONResponse(svc(conn).audit_trail(user))

    async def provenance(request, conn, user):
        return JSONResponse(svc(conn).provenance(user, request.path_params["nid"]))

    async def repository(request, conn, user):
        q = request.query_params
        dept = q.get("department_id")
        return JSONResponse(svc(conn).repository(user, q=q.get("q", "")[:100], topic=q.get("topic", "")[:40],
                                                 department_id=int(dept) if dept and dept.isdigit() else None,
                                                 scope=q.get("scope", "") if q.get("scope") in
                                                 ("PRIVATE", "PROJECT_TEAM", "DEPARTMENT", "ORGANISATION") else ""))

    async def facets(request, conn, user):
        return JSONResponse(svc(conn).facets(user))

    async def health(request):
        return JSONResponse({"ok": True})

    async def spa(request):
        if request.url.path.startswith("/api/"):
            return err(404, "Not found.")
        index = STATIC / "index.html"
        if not index.exists():
            return Response("Frontend not built. Run: cd frontend && node build.mjs", status_code=503)
        return FileResponse(index)

    r = lambda path, fn, methods, auth=True: Route(path, handler(fn, auth=auth), methods=methods)  # noqa: E731
    routes = [
        Route("/api/health", health),
        r("/api/auth/login", login, ["POST"], auth=False),
        r("/api/auth/logout", logout, ["POST"], auth=False),
        r("/api/auth/me", me, ["GET"], auth=False),
        r("/api/meta", meta, ["GET"]),
        r("/api/ingest", ingest, ["POST"]),
        r("/api/nuggets/pending", pending, ["GET"]),
        r("/api/nuggets/{nid:int}", nugget, ["GET"]),
        r("/api/nuggets/{nid:int}", edit, ["PATCH"]),
        r("/api/nuggets/{nid:int}/approve", approve, ["POST"]),
        r("/api/nuggets/{nid:int}/reject", reject, ["POST"]),
        r("/api/nuggets/{nid:int}/scope", scope, ["POST"]),
        r("/api/nuggets/{nid:int}/provenance", provenance, ["GET"]),
        r("/api/audit", audit_trail, ["GET"]),
        r("/api/repository", repository, ["GET"]),
        r("/api/repository/facets", facets, ["GET"]),
    ]
    routes.append(Mount("/assets", StaticFiles(directory=STATIC / "assets", check_dir=False), name="assets"))
    routes += [Route("/", spa), Route("/{path:path}", spa)]
    return Starlette(routes=routes, middleware=[Middleware(SecurityHeaders)])
