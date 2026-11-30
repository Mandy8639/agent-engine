"""Structured audit log: every harness decision is recorded.

Events cover skill loads, registry lookups, classifier verdicts, gate
verdicts, executor runs, holds and resumes. The log is inspectable
in-memory, serialisable to JSON, and optionally appended to a JSONL file.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field


@dataclass
class AuditEvent:
    seq: int
    ts: float
    kind: str  # skill_load | tool_call | gate | classifier_in | classifier_out
    #          | execute | hold | resume | plan | run
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class AuditLog:
    def __init__(self, path: str | None = None):
        self.events: list[AuditEvent] = []
        self._path = path

    def record(self, kind: str, **detail) -> AuditEvent:
        ev = AuditEvent(seq=len(self.events) + 1, ts=time.time(), kind=kind,
                        detail=detail)
        self.events.append(ev)
        if self._path:
            with open(self._path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(ev.to_dict()) + "\n")
        return ev

    def by_kind(self, kind: str) -> list[AuditEvent]:
        return [e for e in self.events if e.kind == kind]

    def to_list(self) -> list[dict]:
        return [e.to_dict() for e in self.events]
