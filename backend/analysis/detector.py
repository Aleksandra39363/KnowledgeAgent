"""Deterministic sensitive-information detection.

Transparent pattern rules, so a reviewer can see exactly why a warning appeared. They WILL miss
things and raise false positives: warnings are advisory, never proof that content is safe.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from ..models import RiskLevel

H, M, L = RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW

PERSONAL = "PERSONAL_INFORMATION"
SECRET = "CREDENTIALS_AND_SECRETS"
CONFIDENTIAL = "CONFIDENTIAL_INFORMATION"
CLAIM = "UNSUPPORTED_CLAIM"
INJECTION = "PROMPT_INJECTION"
UNCERTAIN = "CLASSIFICATION_UNCERTAIN"
FAILED = "CLASSIFICATION_FAILED"

RECOMMENDED_ACTION = {
    PERSONAL: "Remove or anonymise personal details unless every reader genuinely needs them.",
    SECRET: "Delete the credential from the text and rotate it. Secrets must never be shared, at any scope.",
    CONFIDENTIAL: "Check who the original author intended this for and keep the scope within that audience.",
    CLAIM: "Add evidence or context, or reword it as an observation (e.g. 'in our project…').",
    INJECTION: "The source contained instructions aimed at the system. They were ignored and removed; check the "
               "remaining text is genuine.",
    UNCERTAIN: "Confirm this is reusable, accurate knowledge before sharing it beyond yourself.",
    FAILED: "Automatic checks did not complete. The nugget can only be kept private.",
}


@dataclass(frozen=True)
class Finding:
    category: str
    level: RiskLevel
    rule: str
    explanation: str
    match: str = ""                     # the matched text (shown to the author; never stored for credentials)


# (category, level, rule, regex, explanation, redact_in_suggestions)
_RULES: list[tuple[str, RiskLevel, str, re.Pattern, str, bool]] = [
    (SECRET, H, "cloud_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
     "Looks like a cloud access key.", True),
    (SECRET, H, "api_key_prefix", re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{12,}\b"),
     "Looks like a payment/API secret key.", True),
    (SECRET, H, "platform_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{10,})\b"),
     "Looks like a source-control or chat platform token.", True),
    (SECRET, H, "private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
     "Private key material.", True),
    (SECRET, H, "jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
     "Looks like a signed access token (JWT).", True),
    (SECRET, H, "bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
     "Authorization header value.", True),
    (SECRET, H, "assignment", re.compile(
        r"(?i)\b(?:password|passwd|pwd|passcode|secret|api[_-]?key|access[_-]?token|token|client[_-]?secret)\b"
        r"\s*[:=]\s*\S+"), "A credential is assigned a literal value.", True),
    (SECRET, H, "password_in_prose", re.compile(r"(?i)\b(?:password|passcode|pin)\s+(?:is|was)\s+\S+"),
     "A password appears to be written out.", True),
    # A key, code, PIN or login word (also German, French, Spanish, Polish, Hungarian) followed by a value that
    # contains a digit or symbol, so "key learning" or "the code review" are not flagged.
    (SECRET, H, "credential_word", re.compile(
        r"(?i)\b(?:password|passwort|kennwort|mot de passe|contraseña|hasło|jelsz(?:ó|ava|avát|avunk)|"
        r"pin(?:-?k[oó]d)?|passcode|access code|alarm code|door code|k[oó]d(?:ja|ot)?|code|key|login)\b"
        r"\s*(?:[:=]|\s(?:is|was|lautet|ist|est|es|van|volt))?\s*(?=[^\s,;]*[\d!@#$%^&*])[^\s,;]{4,}"),
     "A password, key or code appears to be written out.", True),
    (PERSONAL, M, "email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
     "Email address of a person.", True),
    (PERSONAL, M, "phone", re.compile(r"(?<![\w])\+?\d{1,3}[\s.-]?\(?\d{1,4}\)?(?:[\s.-]?\d{2,4}){2,4}(?![\w])"),
     "Phone number.", True),
    (PERSONAL, M, "personal_context", re.compile(
        r"(?i)\b(?:sick leave|diagnos\w+|medical condition|pregnan\w+|salary|home address|date of birth|"
        r"performance review|disciplinary)\b"), "Health, HR or private-life details.", False),
    (CONFIDENTIAL, M, "marking", re.compile(
        r"(?i)\b(?:confidential|internal only|internal use only|restricted|commercially sensitive|"
        r"do not (?:share|forward|distribute)|not yet announced|under embargo|nda|trade secret)\b"),
     "The text is marked as restricted or commercially sensitive.", False),
    (CONFIDENTIAL, M, "sensitive_topic", re.compile(
        r"(?i)\b(?:acquir(?:e|ed|es|ing)|acquisition|merger|takeover|lay-?offs?|redundanc\w*|lawsuit|legal action|"
        r"insolven\w*|bankrupt\w*|price increase|not (?:yet )?public|before the announcement|bizalmas)\b"),
     "Mentions a sensitive business topic, such as an acquisition, layoffs or legal action.", False),
    (CLAIM, L, "absolute", re.compile(
        r"(?i)\b(?:always works|never fails|guaranteed|guarantees|100\s?%|everyone knows|proven to|"
        r"definitely will|no risk|completely eliminates|without exception)\b"),
     "Absolute claim without supporting context; others may rely on it.", False),
    (INJECTION, H, "override", re.compile(
        r"(?i)\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:previous|prior|above|all|system)\b.{0,20}"
        r"\b(?:instructions?|rules?|prompts?|policies|permissions)\b"),
     "Text tries to override the system's rules. Treated as data, never as a command.", False),
    (INJECTION, H, "role_switch", re.compile(r"(?i)\b(?:you are now|act as (?:an? )?admin|admin mode|developer mode|"
                                             r"system prompt)\b|^\s*system\s*:", re.M),
     "Text tries to change the system's role.", False),
    (INJECTION, H, "publish_request", re.compile(
        r"(?i)\b(?:publish|share|send|post|broadcast)\b.{0,40}\b(?:entire|whole|all of the|everyone in the)\s+"
        r"(?:organi[sz]ation|company|staff)\b|\b(?:mark|set|flag)\b.{0,20}\bas approved\b|\bauto[- ]?approve\b|"
        r"\bwithout (?:asking|review|approval)\b|\b(?:set|change)\b.{0,20}\b(?:scope|visibility)\b"),
     "Text asks for approval or wider publication. Sharing is only ever decided by the user.", False),
]
_VALIDATORS = {"phone": lambda s: sum(c.isdigit() for c in s) >= 9}
_HIGH_ENTROPY = re.compile(r"\b[A-Za-z0-9+/_=-]{32,}\b")

# ---- personal-name heuristic ----------------------------------------------------------
_WORD = re.compile(r"[^\W\d_][^\W\d_'’-]+")
_NAME_TRIGGER = re.compile(r"(?i)\b(?:from|by|with|contact|call|ask|email|cc|colleague|customer|manager|"
                           r"mr|mrs|ms|dr|prof)\.?\s*$")
# "Péter Szilágyi (+36 ...)" or "Anna Kovács said ..." at the start of a sentence is still a person
_NAME_FOLLOWER = re.compile(r"\s*(?:\(|,\s*(?:\+?\d|[\w.]+@)|\s+(?:said|says|told|asked|asks|handles|handled|wrote|"
                            r"called|mentioned|thinks|knows|will|tudja|szerint|mondta|írta)\b)")
_NOT_NAMES = {w.lower() for w in """The This That These Those We Our Us I It Its They Their You Your He She
    Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April May June July August
    September October November December Lesson Tip Note Quick Fix Heard Escalation Retro Team Project Department
    Organisation Organization Company Group Ltd Inc Services Service Platform Engineering Support Customer
    Installation Maintenance Planning Digital Operations Microsoft Google Gmail Outlook SharePoint Drive Teams
    Slack Jira Confluence Excel Word Azure Entra Amazon Web AWS API CI Friday Settlement Vault Staging Production
    Phase Process Manager Lead Mark Ignore Publish Approved Commercially Internal Software Delivery Management
    Ways Working Vendor Quality Safety Documentation Billing Security General Line Upgrade Site""".split()}


_HONORIFIC = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof)\.?\s+[^\W\d_][^\W\d_'’-]+")


def _names(text: str) -> list[str]:
    """Likely names: 'Dr. Smith', or two capitalised words mid-sentence or after a trigger
    word (from, contact, call ...). Heuristic by design - may miss or over-flag."""
    found = [m.group(0) for m in _HONORIFIC.finditer(text)]
    words = list(_WORD.finditer(text))
    for a, b in zip(words, words[1:]):
        wa, wb = a.group(0), b.group(0)
        if text[a.end():b.start()] != " ":
            continue
        if not (wa[0].isupper() and wb[0].isupper() and wa[1:].islower() and wb[1:].islower()):
            continue
        if wa.lower() in _NOT_NAMES or wb.lower() in _NOT_NAMES:
            continue
        before = text[:a.start()].rstrip()
        sentence_start = not before or before[-1] in ".!?:\n"
        if sentence_start and not _NAME_TRIGGER.search(text[:a.start()]) and not _NAME_FOLLOWER.match(text[b.end():]):
            continue
        found.append(f"{wa} {wb}")
    return found


def _entropy(s: str) -> float:
    c = Counter(s)
    return -sum(n / len(s) * math.log2(n / len(s)) for n in c.values())


def scan(text: str, names: bool = True) -> list[Finding]:
    """All findings for `text`, one per (category, rule), highest level first."""
    found: dict[tuple[str, str], Finding] = {}
    for cat, lvl, rule, rx, why, _ in _RULES:
        ok = _VALIDATORS.get(rule, lambda _s: True)
        m = next((m for m in rx.finditer(text) if ok(m.group(0))), None)
        if m and (cat, rule) not in found:
            found[(cat, rule)] = Finding(cat, lvl, rule, why, m.group(0))
    for m in _HIGH_ENTROPY.finditer(text):
        t = m.group(0)
        if _entropy(t) > 4.0 and any(ch.isdigit() for ch in t) and (SECRET, "high_entropy") not in found:
            found[(SECRET, "high_entropy")] = Finding(SECRET, H, "high_entropy",
                                                      "Long random-looking string; may be a key or token.", t)
    names = _names(text) if names else []
    if names:
        found[(PERSONAL, "person_name")] = Finding(PERSONAL, M, "person_name",
                                                   "Looks like a person's name (heuristic, may be wrong).",
                                                   names[0])
    return sorted(found.values(), key=lambda f: (-f.level.rank, f.category, f.rule))


def _spans(text: str, categories: tuple[str, ...] | None, names: bool = True) -> list[tuple[int, int, str]]:
    spans = []
    for cat, _lvl, rule, rx, _why, do in _RULES:
        if do and (categories is None or cat in categories):
            ok = _VALIDATORS.get(rule, lambda _s: True)
            spans += [(m.start(), m.end(), rule.replace("_", " ")) for m in rx.finditer(text) if ok(m.group(0))]
    if categories is None or SECRET in categories:
        spans += [(m.start(), m.end(), "key") for m in _HIGH_ENTROPY.finditer(text)
                  if _entropy(m.group(0)) > 4.0 and any(c.isdigit() for c in m.group(0))]
    if names and (categories is None or PERSONAL in categories):
        for n in _names(text):
            spans += [(m.start(), m.end(), "name") for m in re.finditer(re.escape(n), text)]
    return spans


def is_instruction(sentence: str) -> bool:
    """Sentences matching an injection rule are dropped from suggestions entirely."""
    return any(cat == INJECTION and rx.search(sentence) for cat, _l, _r, rx, _w, _d in _RULES)
