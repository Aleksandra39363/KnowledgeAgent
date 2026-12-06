"""Risk policy. WHAT is sensitive is decided by the rules in analysis/; what a finding MEANS for sharing is defined here.

  assess()/suggest_scope() - what the system RECOMMENDS (advisory, always narrow)
  check_share()            - whether a USER-REQUESTED share may happen (enforced)
Detection can miss things, so nothing is ever shared without an explicit, permitted user decision.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..analysis.base import SECRET, Finding, Suggestion, mask
from ..models import RiskLevel, Scope, User

PERSONAL = "PERSONAL_INFORMATION"
CONFIDENTIAL = "CONFIDENTIAL_INFORMATION"
CLAIM = "UNSUPPORTED_CLAIM"
INJECTION = "PROMPT_INJECTION"
UNCERTAIN = "CLASSIFICATION_UNCERTAIN"
FAILED = "CLASSIFICATION_FAILED"
CONTEXT = {UNCERTAIN, FAILED}        # independent of wording, so they survive edits
TEXT_RULE, SOURCE_RULE = "scan:suggestion", "scan:source"
# A rule may rate a finding higher than this, never lower.
MIN_LEVEL = {SECRET: RiskLevel.HIGH, INJECTION: RiskLevel.HIGH, PERSONAL: RiskLevel.MEDIUM,
             CONFIDENTIAL: RiskLevel.MEDIUM}
MAX_SUGGESTED = Scope.PROJECT_TEAM        # the system never suggests more than the narrowest useful audience


@dataclass
class Assessment:
    findings: list[dict]
    classification_ok: bool = True

    @property
    def level(self) -> RiskLevel:
        return max((RiskLevel(f["level"]) for f in self.findings), key=lambda x: x.rank, default=RiskLevel.LOW)

    @property
    def flags(self) -> list[str]:
        return sorted({f["category"] for f in self.findings})


def _finding(category: str, level: RiskLevel, rule: str, explanation: str, action: str, quote: str = "") -> dict:
    return {"category": category, "level": level.value, "rule": rule, "explanation": explanation,
            "recommended_action": action, "quote": quote}


def convert(findings: list[Finding], rule: str, sensitive: list[Finding] | None = None) -> list[dict]:
    """Detected findings -> stored findings. Each keeps the text it matched, so the author can see what was found,
    except credentials: their value is never stored or shown."""
    sensitive, out = sensitive or findings, []
    for f in findings:
        level = max(RiskLevel(f.level), MIN_LEVEL.get(f.category, RiskLevel.LOW), key=lambda x: x.rank)
        quote = "" if f.category == SECRET else mask(f.quote, sensitive, (SECRET,))[:300]
        item = _finding(f.category, level, rule, mask(f.explanation, sensitive, (SECRET,))[:500],
                        mask(f.recommended_action, sensitive, (SECRET,))[:500], quote)
        if item not in out:
            out.append(item)
    return sorted(out, key=lambda x: -RiskLevel(x["level"]).rank)


def assess(s: Suggestion, note_findings: list[Finding],
           sensitive: list[Finding] | None = None) -> Assessment:
    """Warnings about the suggestion itself, plus sensitive findings anywhere in its note (these taint everything
    derived from the note, conservative by design). Unsupported claims stay with their own suggestion."""
    sensitive = sensitive or [*note_findings, *s.findings]
    found = convert(s.findings, TEXT_RULE, sensitive)
    found += convert([f for f in note_findings if f.category != CLAIM], SOURCE_RULE, sensitive)
    if s.uncertain:
        found.append(_finding(UNCERTAIN, RiskLevel.MEDIUM, "scan:uncertain",
                              "It is unclear whether this is accurate, reusable knowledge.",
                              "Confirm it before sharing it beyond yourself."))
    return Assessment(found)


def after_edit(findings: list[Finding], carried: list[dict]) -> Assessment:
    return Assessment(convert(findings, TEXT_RULE) + [c for c in carried if c["category"] in CONTEXT],
                      not any(c["category"] == FAILED for c in carried))


def current_text(stored: list[dict], human_edited: bool) -> Assessment:
    """The findings that apply to the nugget's CURRENT text. Source findings describe the original note and are
    enforced through initial_level."""
    def applies(f: dict) -> bool:
        if f["category"] in CONTEXT:
            return True
        return f["rule"] != SOURCE_RULE
    return Assessment([f for f in stored if applies(f)], not any(f["category"] == FAILED for f in stored))


LABEL = {PERSONAL: "Personal information", SECRET: "A credential or secret", CONFIDENTIAL: "Confidential information",
         CLAIM: "An unsupported claim", INJECTION: "An instruction aimed at the system",
         UNCERTAIN: "Uncertain knowledge", FAILED: "Failed checks"}
WHY_PRIVATE = {
    PERSONAL: "Personal data should only reach people who genuinely need it.",
    SECRET: "A credential must never be shared, at any scope. It is hidden in the nugget.",
    CONFIDENTIAL: "The text is marked as restricted, so its intended audience is unknown.",
    CLAIM: "Others might rely on an absolute claim that has no evidence.",
    INJECTION: "The note tries to change how it is shared. It is kept as plain text and has no effect: "
               "only you decide who sees a nugget.",
    UNCERTAIN: "It may be a rumour or an opinion rather than reusable knowledge.",
    FAILED: "The automatic checks did not complete.",
}


def explain_scope(assessment: Assessment) -> list[str]:
    """Why suggest_scope() chose what it chose, in plain sentences, one per reason."""
    if suggest_scope(assessment) is not Scope.PRIVATE:
        return ["No sensitive content, unsupported claim or uncertainty was found, so the narrowest shared audience "
                "is suggested: your project team.",
                "Department and Organisation are never suggested automatically. Only you can choose them."]
    out = []
    for category in [FAILED, SECRET, INJECTION, PERSONAL, CONFIDENTIAL, UNCERTAIN, CLAIM]:
        hits = [f for f in assessment.findings if f["category"] == category]
        if not hits and not (category == FAILED and not assessment.classification_ok):
            continue
        quotes = list(dict.fromkeys(f["quote"] for f in hits if f.get("quote")))[:3]
        where = " in the original note" if hits and all(f["rule"] == SOURCE_RULE for f in hits) else ""
        seen = f" (“{'”, “'.join(quotes)}”)" if quotes else ""
        out.append(f"{LABEL[category]} was found{where}{seen}. {WHY_PRIVATE[category]}")
    return out + ["So Private is suggested. You can still choose a wider audience where the rules allow it."]


def suggest_scope(assessment: Assessment) -> Scope:
    if not assessment.classification_ok or assessment.level is not RiskLevel.LOW or CLAIM in assessment.flags:
        return Scope.PRIVATE
    return MAX_SUGGESTED


class ShareRefused(Exception):
    def __init__(self, message: str, http_status: int = 422):
        super().__init__(message)
        self.http_status = http_status


def check_share(user: User, requested: Scope | None, *, current: Assessment, initial_level: RiskLevel,
                human_edited: bool, acknowledged: bool) -> None:
    """Raise ShareRefused unless this explicit user decision may proceed."""
    if requested is None:
        raise ShareRefused("Choose a sharing scope explicitly. There is no default.")
    if requested is Scope.PRIVATE:
        if SECRET in current.flags:
            raise ShareRefused("The text still contains a credential. Remove it before saving.")
        return
    if not current.classification_ok:
        raise ShareRefused("Risk classification did not complete, so this nugget can only be kept private.")
    high_now = {f["category"] for f in current.findings if f["level"] == "HIGH"}
    if high_now:
        raise ShareRefused(f"The current text still triggers a high-risk warning ({', '.join(sorted(high_now))}). "
                           "Edit the content before sharing.")
    if initial_level is RiskLevel.HIGH and not human_edited:
        raise ShareRefused("This nugget was generated from high-risk content. Review and edit it before sharing.")
    risky = max(current.level, initial_level, key=lambda x: x.rank)
    if risky is not RiskLevel.LOW and not acknowledged:
        raise ShareRefused("This nugget has risk warnings. Confirm that you reviewed them before sharing.")
