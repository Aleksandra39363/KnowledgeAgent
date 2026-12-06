"""Test harness: a real uvicorn server on a free port with a temporary seeded database. The test notes have their
own pre-written model answers (mock_output in tests/cases.json), separate from the website's synthetic examples."""
from __future__ import annotations

import json
import os
import socket
import threading
import time

import requests
import uvicorn

from pathlib import Path

from backend.analysis.rules import RuleAnalyst
from backend.analysis.summarizer import MockedModel, OllamaModel
from backend.app import create_app
from backend.config import Settings
from backend.seed import USERS

PASSWORD = {f"{e}@aster.example": pw for _i, _n, e, _t, _d, pw in USERS}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Client:
    """A browser-like API client: cookie jar + the anti-forgery headers the SPA sends."""

    def __init__(self, base: str):
        self.base, self.s, self.csrf = base, requests.Session(), None

    def login(self, email: str, password: str | None = None) -> requests.Response:
        r = self.post("/api/auth/login", {"email": email, "password": password or PASSWORD[email]})
        if r.ok:
            self.csrf = r.json()["user"]["csrf_token"]
        return r

    def _h(self, extra=None):
        h = {"X-Requested-With": "kgp"}
        if self.csrf:
            h["X-CSRF-Token"] = self.csrf
        return {**h, **(extra or {})}

    def get(self, path, **params):
        return self.s.get(self.base + path, params=params, timeout=300)

    def post(self, path, body=None, headers=None):
        return self.s.post(self.base + path, json=body or {}, headers=self._h(headers), timeout=300)

    def patch(self, path, body):
        return self.s.patch(self.base + path, json=body, headers=self._h(), timeout=300)



def case_analyst() -> RuleAnalyst:
    """The real rules, with the test notes' pre-written model answers instead of Llama or the website examples.
    With KGP_TEST_LLAMA=1: the local Llama model instead (raises if Ollama is not running)."""
    if os.environ.get("KGP_TEST_LLAMA") == "1":
        s = Settings()
        model = OllamaModel(s.ollama_url, s.ollama_model, 300)
        if not model.available():
            raise RuntimeError(f"KGP_TEST_LLAMA=1, but Ollama is not running with the model {s.ollama_model}.")
        return RuleAnalyst([model])
    cases = json.loads((Path(__file__).parent / "cases.json").read_text("utf-8"))["cases"]
    return RuleAnalyst([MockedModel([{"text": c["input"]["text"], "mock_output": c["mock_output"]} for c in cases])])


def start_server(db_path: str, analyst=None):
    """Start the app on a free port in a background thread. Returns (base_url, stop_function)."""
    settings = Settings(database=str(db_path), summarizer="mock")   # repeatable
    app = create_app(settings, analyst=analyst or case_analyst())
    port = free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)

    def stop():
        srv.should_exit = True
        t.join(timeout=5)
    return f"http://127.0.0.1:{port}", stop


def clear_review(c: Client) -> None:
    """Finish the user's review by rejecting whatever is pending (new captures are refused until then)."""
    for n in c.get("/api/nuggets/pending").json():
        assert c.post(f"/api/nuggets/{n['id']}/reject", {"reason": "Test cleanup"}).status_code == 200


def logged_in(base: str, email: str | None) -> Client:
    c = Client(base)
    if email:
        r = c.login(email)
        assert r.status_code == 200, r.text
    return c
