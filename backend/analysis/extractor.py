"""Rule-based knowledge extraction. NOT an AI model, and labelled as such wherever it is shown."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .detector import is_instruction


@dataclass
class Suggestion:
    title: str
    content: str
    topic_tags: list[str]


_MARKER = re.compile(r"(?i)\b(?:lessons? learned|lesson|tip|takeaway|key learning|recommendation|learning|tanulság|tipp)\s*[:\-–]\s*")
_LEAD_IN = re.compile(r"(?i)^\s*(?:we|i|the team)\s+(?:noticed|found|learned|learnt|realised|realized|observed|"
                      r"saw|discovered)\s+(?:that\s+)?|^\s*it\s+turned\s+out\s+(?:that\s+)?|^\s*(?:note|fyi)\s*[:\-]\s*")
_CUE = re.compile(r"(?i)\b(?:lesson|tip|takeaway|learn\w*|should|recommend\w*|best practice|avoid|reduc\w+|"
                  r"improv\w+|prevent\w*|helps?|helped|always|never|important|make sure|checklist|belong)\b")
_HEDGE = re.compile(r"(?i)\b(?:maybe|might|not sure|heard|rumou?r|i think|perhaps|possibly|unclear)\b|\?")
_SENT = re.compile(r"(?<=[.!?])\s+")
_GENERALISE = {"reduced": "reduces", "improved": "improves", "prevented": "prevents", "caused": "causes",
               "helped": "helps", "increased": "increases", "decreased": "decreases", "avoided": "avoids",
               "shortened": "shortens", "sped up": "speeds up", "lowered": "lowers", "eliminated": "eliminates",
               "made": "makes", "saved": "saves", "cut": "cuts"}
_ARTICLES = {"the", "a", "an", "our", "this", "that"}

TAXONOMY = {
    "Project Management": r"\b(?:project|delays?|milestones?|schedul\w*|stakeholders?|handovers?|deadlines?|scope)\b",
    "Planning": r"\b(?:plann\w*|plans?|phase|roadmap|forecast\w*)\b",
    "Maintenance": r"\bmaintenance|maintain\w*|repairs?|servicing\b",
    "Installation": r"\binstall\w*|commissioning|site (?:visit|survey)s?\b",
    "Software Delivery": r"\b(?:deploy\w*|ci|pipelines?|builds?|releases?|staging|runners?)\b",
    "Security": r"\b(?:credentials?|passwords?|vault|keys?|tokens?|secrets?|access rights?)\b",
    "Customer Support": r"\b(?:customers?|escalat\w*|tickets?|complaints?)\b",
    "Billing": r"\b(?:invoices?|billing|payments?|settlements?)\b",
    "Ways of Working": r"\b(?:retros?|retrospectives?|meetings?|action items?|owners?|stand-?ups?)\b",
    "Vendor Management": r"\b(?:vendors?|suppliers?|pricing|contracts?|lead times?|procurement)\b",
    "Quality": r"\b(?:defects?|quality|inspections?|testing|tests?)\b",
    "Safety": r"\b(?:safety|hazards?|ppe|injur\w*)\b",
    "Documentation": r"\b(?:documentation|checklists?|wiki|runbooks?)\b",
}


def topic_tags(text: str) -> list[str]:
    tags = [t for t, rx in TAXONOMY.items() if re.search(rx, text, re.I)]
    return tags[:4] or ["General"]


def _generalise(s: str) -> str:
    for past, present in _GENERALISE.items():
        s = re.sub(rf"\b{past}\b", present, s, count=1)
    return s


def _clean(s: str) -> str:
    s = _LEAD_IN.sub("", s.strip())
    s = _generalise(s)
    return (s[:1].upper() + s[1:]) if s else s


_CLAUSE = re.compile(r"[,;:]|\s(?:which|because|otherwise|so that|since|when|while|before|after|unless)\s", re.I)


def _title(statement: str) -> str:
    first = _SENT.split(statement)[0]
    if re.match(r"(?i)(?:before|when|if|after|while|once)\b", first) and "," in first:
        first = first.split(",", 1)[1].strip()                 # "Before X, do Y" -> "do Y"
    m = _CLAUSE.search(first)
    if m and len(first[:m.start()].split()) >= 3:          # keep the main clause only
        first = first[:m.start()]
    words = [w for w in re.findall(r"[\w'’/-]+", first) if w.lower() not in _ARTICLES]
    title = " ".join(words[:8])
    return (title[:1].upper() + title[1:] + ("…" if len(words) > 8 else "")) or "Untitled suggestion"


class DeterministicMockExtractor:
    id = "deterministic-mock-v1"

    def extract(self, text: str) -> list[Suggestion]:
        units: list[tuple[str, bool]] = []                     # (statement, explicit marker?)
        for para in [p.strip() for p in re.split(r"\n\s*\n|\n(?=\s*[-*•]\s)", text) if p.strip()]:
            para_clean = " ".join(s for s in _SENT.split(para) if s.strip() and not is_instruction(s))
            if not para_clean:
                continue
            parts = _MARKER.split(para_clean)
            if len(parts) > 1:                                  # explicit "Lesson: ..." markers
                units += [(p.strip(), True) for p in parts[1:] if p.strip()]
            else:                                               # start at the first sentence that teaches something
                sentences = _SENT.split(para_clean.lstrip("-*• ").strip())
                first = next((i for i, x in enumerate(sentences) if _CUE.search(x)), 0)
                units.append((" ".join(sentences[first:]), False))
        cued = [u for u in units if u[1] or _CUE.search(u[0])]
        chosen = (cued or units[:1])[:4]
        out = []
        for statement_src, _marked in chosen:
            sentences = [s for s in _SENT.split(statement_src) if s.strip()][:2]
            statement = " ".join(" ".join(_clean(s) for s in sentences).split())   # unwrap email lines
            words = statement.split()
            if len(words) > 60:
                statement = " ".join(words[:60]) + " …"
            if len(statement) < 10:
                continue
            out.append(Suggestion(title=_title(statement), content=statement, topic_tags=topic_tags(statement_src)))
        return out
