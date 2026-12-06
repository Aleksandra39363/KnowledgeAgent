"""The analyst: a model (or mocked model output) summarises the note into one nugget; deterministic rules find
names, passwords and other sensitive text, and recognise knowledge that already exists. If no model is available,
the rule-based extractor writes the nugget instead."""
from __future__ import annotations

import functools
import re

from . import detector
from .base import AnalysisFailed, Finding, NoteAnalysis, Suggestion, TextCheck
from .extractor import _HEDGE, DeterministicMockExtractor, topic_tags
from .summarizer import Draft

SIMILAR = 0.85
_FILLER = set("a an the and or to of in on at for with is are be was were it this that which so as by we our i".split())
# Two lessons that differ in one of these are different lessons, however similar the rest is.
_DECISIVE = set("no not never always without before after during until unless only avoid more less increase decrease "
                "start stop first last".split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+(?:['’]t)?", text.lower()) if w not in _FILLER}


def _decisive(words: set[str]) -> set[str]:
    return {"not" if w.endswith(("n't", "n’t")) else w for w in words
            if w in _DECISIVE or w.endswith(("n't", "n’t")) or any(c.isdigit() for c in w)}


def same_lesson(a: str, b: str) -> bool:
    x, y = _words(a), _words(b)
    return bool(x and y) and _decisive(x) == _decisive(y) and len(x & y) / len(x | y) >= SIMILAR


def _findings(text: str, only: tuple[str, ...] | None = None, names: bool = True) -> list[Finding]:
    """One finding per credential / personal value, one per rule for everything else. Each carries the text it
    matched, so the warning can show it; credential values are later masked and never shown."""
    why = {}
    out = []
    for f in detector.scan(text, names):
        if only and f.category not in only:
            continue
        why.setdefault(f.category, f)
        if f.category not in (detector.SECRET, detector.PERSONAL) or f.rule == "personal_context":
            out.append(Finding(category=f.category, level=f.level.value, quote=f.match, explanation=f.explanation,
                               recommended_action=detector.RECOMMENDED_ACTION[f.category]))
    reasons = {f.rule.replace("_", " "): f for f in detector.scan(text, names)}
    for category in (detector.SECRET, detector.PERSONAL):
        if category not in why:
            continue
        merged: list[list] = []
        for start, end, label in sorted(detector._spans(text, (category,), names)):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(end, merged[-1][1])
            else:
                merged.append([start, end, label])
        for start, end, label in merged:
            f = reasons.get({"name": "person name", "key": "high entropy"}.get(label, label), why[category])
            out.append(Finding(category=category, level=f.level.value, quote=text[start:end],
                               explanation=f.explanation, recommended_action=detector.RECOMMENDED_ACTION[category]))
            # "password: X" -> also hide X on its own, in case a summary repeats the value without its label
            value = re.split(r"[\s:=]+", text[start:end].strip())[-1].strip(" .,;'\"")
            if category == detector.SECRET and value != text[start:end] and len(value) >= 4:
                out.append(Finding(category=category, level=f.level.value, quote=value, explanation=f.explanation,
                                   recommended_action=detector.RECOMMENDED_ACTION[category]))
    return out


def _guarded(fn):
    @functools.wraps(fn)
    def inner(*args):
        try:
            return fn(*args)
        except Exception as e:                        # a failed check must never look like a clean one
            raise AnalysisFailed("The automatic checks failed on this text. Nothing was changed.") from e
    return inner


def _without_instructions(text: str) -> str:
    """A model can be talked into repeating an injected command; such sentences never reach the nugget."""
    return " ".join(x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x and not detector.is_instruction(x))


def _rule_draft(text: str) -> Draft | None:
    """Last resort when no model is available: join the lessons the rules find into one nugget."""
    found = DeterministicMockExtractor().extract(text)
    if not found:
        return None
    tags = list(dict.fromkeys(t for x in found for t in x.topic_tags))
    return Draft(title=found[0].title, summary=" ".join(x.content for x in found[:3]), tags=tags[:4])


class RuleAnalyst:
    id, label = "rules-v2", "Rule-based extractor (not an AI model)"

    def __init__(self, models=()):
        self.models = list(models)          # tried in order; the first that is available writes the nugget

    def _draft(self, text: str, title: str | None) -> tuple[Draft | None, str, str]:
        for m in self.models:
            if m.available():
                draft = m.summarise(text, title)
                if draft is not None:
                    return draft, m.id, m.label
        return _rule_draft(text), self.id, self.label

    def analyse(self, text: str, title: str | None, existing: list[dict]) -> NoteAnalysis:
        draft, producer, label = self._draft(text, title)       # model errors are already user-readable
        return self._checked(text, title, existing, draft, producer, label)

    @_guarded
    def _checked(self, text, title, existing, draft, producer, label) -> NoteAnalysis:
        # Titles are checked for credentials only: the name heuristic misfires on Title Case headings.
        note = _findings(text) + (_findings(title, (detector.SECRET,)) if title else [])
        out: list[Suggestion] = []
        summary = _without_instructions(draft.summary) if draft else ""
        if draft and summary:
            known = next((e["id"] for e in existing if same_lesson(summary, e["content"])
                          or same_lesson(summary, e.get("suggested_content") or "")), None)
            out.append(Suggestion(title=_without_instructions(draft.title) or "Untitled", content=summary,
                                  topic_tags=draft.tags or topic_tags(summary), duplicate_of=known,
                                  uncertain=bool(_HEDGE.search(text)),
                                  # no name guess on the title: it misfires on Title Case ("Compressor Room")
                                  findings=_findings(summary) + _findings(draft.title, names=False)))
        return NoteAnalysis(note_findings=note, suggestions=out, producer=producer, producer_label=label)

    @_guarded
    def check(self, text: str) -> TextCheck:
        return TextCheck(findings=_findings(text), topic_tags=topic_tags(text))
