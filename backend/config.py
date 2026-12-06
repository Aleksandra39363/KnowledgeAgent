"""Runtime configuration from environment variables (no secrets in code)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@dataclass
class Settings:
    database: str = field(default_factory=lambda: os.environ.get("KGP_DB", str(ROOT / "data" / "knowledge.sqlite3")))
    session_hours: int = field(default_factory=lambda: int(os.environ.get("KGP_SESSION_HOURS", "8")))
    secure_cookies: bool = field(default_factory=lambda: os.environ.get("KGP_SECURE_COOKIES", "0") == "1")
    # Who writes the nugget: auto (synthetic examples: mocked output; own notes: local model; no model: rules)
    #                        | ollama | mock | rules
    summarizer: str = field(default_factory=lambda: os.environ.get("KGP_SUMMARIZER", "auto"))
    ollama_url: str = field(default_factory=lambda: os.environ.get("KGP_OLLAMA_URL", "http://127.0.0.1:11434"))
    ollama_model: str = field(default_factory=lambda: os.environ.get("KGP_OLLAMA_MODEL", "llama3.2"))
    ollama_timeout_s: float = field(default_factory=lambda: float(os.environ.get("KGP_OLLAMA_TIMEOUT", "180")))
    # Login throttling
    login_max_failures: int = 5
    login_window_s: int = 15 * 60
