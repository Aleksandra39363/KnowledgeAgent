"""Connector interface. A connector turns a submission into a SourceDocument; nothing else.

The knowledge service (analysis, approval, access control) only ever sees SourceDocuments,
so adding a connector never changes those parts.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..models import SourceType, User


class IngestionError(Exception):
    """A user-facing refusal (text too short, unknown example, nothing to extract ...)."""


@dataclass
class SourceDocument:
    source_type: SourceType
    source_reference: str | None      # example id (shown as provenance)
    title: str | None
    text: str                         # the note, already length-limited by the connector


class Connector(Protocol):
    source_type: SourceType

    def fetch(self, payload: dict, user: User) -> SourceDocument: ...


class ConnectorRegistry:
    def __init__(self):
        self._by_type: dict[SourceType, Connector] = {}

    def register(self, connector: Connector) -> None:
        self._by_type[connector.source_type] = connector

    def get(self, source_type: SourceType) -> Connector:
        c = self._by_type.get(source_type)
        if c is None:
            raise IngestionError("Unknown source type.")
        return c
