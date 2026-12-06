"""What an analysis of a note looks like, and how sensitive values in it are masked.

`RuleAnalyst` (rules.py) produces these locally, with no network and no cost. An analysis only proposes: it cannot
approve, share or change scope.
"""
from __future__ import annotations

import re
from typing import Literal, Protocol

from pydantic import BaseModel

Category = Literal["PERSONAL_INFORMATION", "CREDENTIALS_AND_SECRETS", "CONFIDENTIAL_INFORMATION",
                   "UNSUPPORTED_CLAIM", "PROMPT_INJECTION"]
SECRET = "CREDENTIALS_AND_SECRETS"
MASKED = {SECRET: "credential", "PERSONAL_INFORMATION": "personal data"}


class Finding(BaseModel):
    category: Category
    level: Literal["LOW", "MEDIUM", "HIGH"]
    quote: str                        # the exact text found; for credentials and personal data, what gets masked
    explanation: str
    recommended_action: str


class Suggestion(BaseModel):
    title: str
    content: str
    topic_tags: list[str]
    uncertain: bool
    findings: list[Finding]           # problems in THIS title and content
    duplicate_of: int | None          # id of an existing nugget saying the same


class NoteAnalysis(BaseModel):
    note_findings: list[Finding]      # everything found in the original note
    suggestions: list[Suggestion]
    producer: str = ""                # id of what wrote the suggestions (model, mocked output, rules)
    producer_label: str = ""


class TextCheck(BaseModel):
    findings: list[Finding]
    topic_tags: list[str]


class AnalysisFailed(Exception):
    """The text could not be analysed. Callers stop and change nothing."""


class Analyst(Protocol):
    id: str
    label: str

    def analyse(self, text: str, title: str | None, existing: list[dict]) -> NoteAnalysis: ...
    def check(self, text: str) -> TextCheck: ...


# ------------------------------------------------- handling of untrusted output
def _locate(text: str, quote: str) -> list[tuple[int, int]]:
    """Every occurrence of `quote`, tolerating only different whitespace."""
    parts = quote.split()
    if not parts:
        return []
    return [m.span() for m in re.finditer(r"\s+".join(map(re.escape, parts)), text)]


def mask(text: str, findings: list[Finding], categories=tuple(MASKED)) -> str:
    """Replace the quoted values with placeholders, in one pass over merged spans."""
    spans = sorted((a, b, MASKED[f.category]) for f in findings if f.category in categories
                   for a, b in _locate(text, f.quote))
    merged: list[list] = []
    for a, b, label in spans:
        if merged and a < merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b, label])
    for a, b, label in reversed(merged):
        text = f"{text[:a]}[redacted {label}]{text[b:]}"
    return text


def require_located(text: str, findings: list[Finding]) -> None:
    """A credential we cannot find cannot be masked, so storing the text would be unsafe: fail closed."""
    if any(f.category == SECRET and not _locate(text, f.quote) for f in findings):
        raise AnalysisFailed("A credential was detected but could not be masked. Nothing was saved. Remove it first.")


_TAG_CHARS = re.compile(r"[^\w &/+.-]")


def clean_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        t = " ".join(_TAG_CHARS.sub(" ", t).split())[:40].strip()
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t)
    return out[:4] or ["General"]
