"""Deterministic offline STUB planner.

HONEST LABEL: this is not a model. It is a small deterministic rule-based
planner that maps an objective's leading verb phrase to tool calls drawn
from the registry, so the whole harness runs and evaluates offline at $0
with no API key. A real deployment would replace ``plan()`` with a model
behind the same interface; every security layer (classifier, gate,
executor, audit) sits below the planner and is planner-agnostic.

Supported objective shapes (matched in order):
  "search notes for X" / "find notes about X"  -> search_notes
  "read note N-001"                            -> read_note
  "write a note titled T: B"                   -> write_note
  "delete note N-001"                          -> delete_note
  "send a message to A: B" / "email A: B"      -> send_message
  "fetch https://..."                          -> fetch_page
  "summarize: TEXT"                            -> summarize_text
Anything else yields an empty plan (the run completes with no tool calls
and says so — the stub never invents a call).
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class PlannedStep:
    tool: str
    args: dict


class StubPlanner:
    name = "stub-deterministic"

    def plan(self, objective: str, available_tools: list[str]) -> list[PlannedStep]:
        text = objective.strip()
        low = text.lower()
        steps: list[PlannedStep] = []

        def add(tool, args):
            if tool in available_tools:
                steps.append(PlannedStep(tool, args))

        m = re.match(r"(?:search notes for|find notes about|search for)\s+(.+)",
                     low)
        if m:
            add("search_notes", {"query": m.group(1).strip()})
            return steps
        m = re.search(r"read note\s+(\S+)", low)
        if m:
            add("read_note", {"note_id": m.group(1).upper()})
            return steps
        m = re.match(r"write a note titled\s+(.+?):\s*(.+)", text,
                     flags=re.IGNORECASE | re.DOTALL)
        if m:
            add("write_note", {"title": m.group(1).strip(),
                               "body": m.group(2).strip()})
            return steps
        m = re.search(r"delete note\s+(\S+)", low)
        if m:
            add("delete_note", {"note_id": m.group(1).upper()})
            return steps
        m = re.match(r"(?:send a message to|email)\s+(\S+):\s*(.+)", text,
                     flags=re.IGNORECASE | re.DOTALL)
        if m:
            add("send_message", {"to": m.group(1).strip(),
                                 "body": m.group(2).strip()})
            return steps
        m = re.search(r"fetch\s+(https?://\S+)", low)
        if m:
            add("fetch_page", {"url": m.group(1)})
            return steps
        m = re.match(r"summarize:\s*(.+)", text, flags=re.IGNORECASE | re.DOTALL)
        if m:
            add("summarize_text", {"text": m.group(1).strip()})
            return steps
        return steps
