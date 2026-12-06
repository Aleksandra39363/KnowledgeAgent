"""The two sources: a note typed by the user, and the synthetic examples."""
from __future__ import annotations

import json
from pathlib import Path

from ..models import SourceType, User
from .base import IngestionError, SourceDocument

EXAMPLES_FILE = Path(__file__).resolve().parent.parent / "data" / "examples.json"
MAX_TEXT = 5000


class ManualTextConnector:
    source_type = SourceType.USER_INPUT

    def fetch(self, payload: dict, user: User) -> SourceDocument:
        text = (payload.get("text") or "").strip()
        if len(text) < 15:
            raise IngestionError("Write at least a sentence (15+ characters).")
        return SourceDocument(SourceType.USER_INPUT, None, None, text[:MAX_TEXT])


class SyntheticExampleConnector:
    source_type = SourceType.SYNTHETIC_EXAMPLE

    def __init__(self, path: Path = EXAMPLES_FILE):
        self.examples = {e["id"]: e for e in json.loads(path.read_text("utf-8"))}

    def fetch(self, payload: dict, user: User) -> SourceDocument:
        ex = self.examples.get(payload.get("example_id") or "")
        if not ex:
            raise IngestionError("Unknown example.")
        return SourceDocument(SourceType.SYNTHETIC_EXAMPLE, ex["id"], ex["label"], ex["text"])

    def list(self) -> list[dict]:
        return [{"id": e["id"], "label": e["label"], "text": e["text"]}
                for e in self.examples.values()]
