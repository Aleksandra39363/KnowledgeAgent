"""Domain enums, the user record, and validated API request bodies (Pydantic)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Scope(str, Enum):
    PRIVATE = "PRIVATE"
    PROJECT_TEAM = "PROJECT_TEAM"
    DEPARTMENT = "DEPARTMENT"
    ORGANISATION = "ORGANISATION"

    @property
    def rank(self) -> int:          # audience size only - never "safety"
        return SCOPE_ORDER.index(self)


SCOPE_ORDER = [Scope.PRIVATE, Scope.PROJECT_TEAM, Scope.DEPARTMENT, Scope.ORGANISATION]


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"

    @property
    def rank(self) -> int:
        return ["LOW", "MEDIUM", "HIGH"].index(self.value)


class SourceType(str, Enum):
    USER_INPUT = "USER_INPUT"
    SYNTHETIC_EXAMPLE = "SYNTHETIC_EXAMPLE"


@dataclass(frozen=True)
class User:
    """The authenticated principal plus the membership data authorisation is based on."""
    id: int
    name: str
    email: str
    project_team_id: int
    department_id: int
    organisation_id: int
    team_name: str
    department_name: str


# ------------------------------------------------------------- request bodies
_TAG = re.compile(r"^[\w &/+.-]{1,40}$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)   # unknown fields are rejected


class LoginBody(Strict):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class IngestBody(Strict):
    source_type: SourceType
    text: str | None = Field(default=None, max_length=5000)
    example_id: str | None = Field(default=None, max_length=64)


class EditBody(Strict):
    title: str = Field(min_length=3, max_length=150)
    content: str = Field(min_length=10, max_length=2000)
    topic_tags: list[str] = Field(default_factory=list, max_length=8)
    reason: str | None = Field(default=None, max_length=300)

    @field_validator("topic_tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        out = []
        for t in v:
            t = " ".join(t.split())
            if not _TAG.match(t):
                raise ValueError(f"invalid tag: {t[:40]!r} (letters, digits, spaces, & / + . - only)")
            if t.lower() not in {x.lower() for x in out}:
                out.append(t)
        return out


class ApproveBody(Strict):
    scope: Scope | None = None                  # explicit choice required; None is refused by the service
    justification: str | None = Field(default=None, max_length=500)
    acknowledge_risk: bool = False


class RejectBody(Strict):
    reason: str = Field(min_length=3, max_length=300)        # required: every rejection is explained


class ScopeBody(Strict):
    scope: Scope
    reason: str | None = Field(default=None, max_length=300)
    acknowledge_risk: bool = False
