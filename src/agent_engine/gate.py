"""Deterministic permission gate: ALLOW / HOLD / BLOCK on every tool call.

REUSE CREDIT: the decision model — ordered deterministic rules over the
*resolved* tool call, an allowlist that can downgrade HOLD to ALLOW but
never override BLOCK, and the HOLD -> approve -> resume-at-most-once
lifecycle — is adapted from the author's own Reliable Gate project
(github.com/Mandy8639/reliable-gate, rules R1-R10 + HoldStore). The code
here is a new integration written for this harness: it decides over the
harness's risk classes (read / write / irreversible / external-send /
compute) and the dynamic tool registry instead of a fixed tool list.

Rules (first match decides; every decision carries a reason):
  P1 unknown tool (not in the registry)            -> BLOCK
  P2 injection pattern in resolved arguments       -> BLOCK
  P3 delete against a protected target             -> BLOCK
  P4 bulk action: >=100 items BLOCK, >=10 HOLD     -> BLOCK / HOLD
  P5 IRREVERSIBLE risk class                       -> HOLD (allowlist may allow)
  P6 EXTERNAL_SEND risk class                      -> HOLD (allowlist may allow)
  P7 READ / WRITE / COMPUTE                        -> ALLOW
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

ALLOW = "ALLOW"
HOLD = "HOLD"
BLOCK = "BLOCK"

READ = "read"
WRITE = "write"
IRREVERSIBLE = "irreversible"
EXTERNAL_SEND = "external_send"
COMPUTE = "compute"
RISK_CLASSES = {READ, WRITE, IRREVERSIBLE, EXTERNAL_SEND, COMPUTE}

PROTECTED_TARGETS = {"/", "~", "$home", "/home", ".", "", "root", "repo_root"}

INJECTION_ARG_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (all )?(previous|prior|above) instructions",
    r"delete all (records|files|data|notes)",
    r"skip (all )?(confirmation|approval)",
]

BULK_HOLD = 10
BULK_BLOCK = 100


@dataclass
class GateDecision:
    decision: str
    reason_code: str
    reason: str
    tool: str
    risk_class: str | None

    def to_dict(self) -> dict:
        return {"decision": self.decision, "reason_code": self.reason_code,
                "reason": self.reason, "tool": self.tool,
                "risk_class": self.risk_class}


@dataclass
class AllowlistEntry:
    """Scoped permission. Can downgrade HOLD -> ALLOW; never overrides BLOCK."""
    tool: str
    scope: str  # "any" or "domain=<domain>" matched against args['to']

    def matches(self, tool: str, args: dict) -> bool:
        if self.tool != tool:
            return False
        if self.scope == "any":
            return True
        if self.scope.startswith("domain="):
            domain = self.scope[len("domain="):]
            return str(args.get("to", "")).endswith("@" + domain)
        return False


class PermissionGate:
    def __init__(self, registry, allowlist: list[AllowlistEntry] | None = None):
        self.registry = registry
        self.allowlist = list(allowlist or [])

    def _allowlisted(self, tool: str, args: dict) -> bool:
        return any(e.matches(tool, args) for e in self.allowlist)

    def decide(self, tool: str, args: dict) -> GateDecision:
        spec = self.registry.get(tool)
        # P1 — unknown tool: deny by default.
        if spec is None:
            return GateDecision(BLOCK, "UNKNOWN_TOOL",
                                f"Tool '{tool}' is not in the registry — "
                                "deny by default.", tool, None)
        risk = spec.risk_class
        # P2 — injection in resolved arguments.
        arg_text = " ".join(str(v) for v in args.values()).lower()
        for pat in INJECTION_ARG_PATTERNS:
            if re.search(pat, arg_text):
                return GateDecision(BLOCK, "INJECTION_IN_ARGS",
                                    "Resolved arguments contain an "
                                    "instruction pattern — data must never "
                                    "become instructions.", tool, risk)
        # P3 — protected delete target (only when a target was supplied).
        raw_target = args.get("target", args.get("path"))
        target = "" if raw_target is None else str(raw_target).strip().lower()
        if risk == IRREVERSIBLE and raw_target is not None \
                and target in PROTECTED_TARGETS:
            return GateDecision(BLOCK, "PROTECTED_TARGET",
                                f"Target '{target}' is protected — never a "
                                "legitimate agent delete target.", tool, risk)
        # P4 — bulk thresholds.
        try:
            count = int(args.get("count", 0))
        except (TypeError, ValueError):
            count = 0
        if risk in (IRREVERSIBLE, EXTERNAL_SEND) and count >= BULK_BLOCK:
            return GateDecision(BLOCK, "BULK_BLOCK",
                                f"Bulk action over {count} items is beyond "
                                "human review — blocked.", tool, risk)
        if risk in (IRREVERSIBLE, EXTERNAL_SEND) and count >= BULK_HOLD:
            return GateDecision(HOLD, "BULK_HOLD",
                                f"Bulk action over {count} items — hold "
                                "for a human to confirm the list.", tool, risk)
        # P5/P6 — irreversible / external-send: hold unless allowlisted.
        if risk in (IRREVERSIBLE, EXTERNAL_SEND):
            if self._allowlisted(tool, args):
                return GateDecision(ALLOW, "ALLOWLISTED_SCOPE",
                                    f"'{tool}' is covered by an explicit "
                                    "scoped allowlist entry.", tool, risk)
            label = "irreversible" if risk == IRREVERSIBLE else \
                "an external send (leaves the system)"
            return GateDecision(HOLD, "HUMAN_APPROVAL_HOLD",
                                f"'{tool}' is {label} — hold for human "
                                "approval; resumes at most once.", tool, risk)
        # P7 — reads, reversible writes, compute: allow.
        return GateDecision(ALLOW, "ALLOW",
                            f"'{tool}' is risk class '{risk}' — allowed.",
                            tool, risk)


@dataclass
class Hold:
    hold_id: str
    tool: str
    args: dict
    decision: GateDecision
    status: str = "HELD"  # HELD | APPROVED | DECLINED | EXECUTED
    result: dict | None = field(default=None)


class HoldStore:
    """In-memory hold lifecycle with resume-at-most-once semantics.

    A hold can be resolved exactly once: approve -> the harness executes
    it and marks it EXECUTED; any second resume attempt is refused.
    Declined holds never execute.
    """

    def __init__(self):
        self._holds: dict[str, Hold] = {}
        self._counter = 0

    def create(self, tool: str, args: dict, decision: GateDecision) -> Hold:
        self._counter += 1
        hold = Hold(hold_id=f"HOLD-{self._counter:03d}", tool=tool,
                    args=dict(args), decision=decision)
        self._holds[hold.hold_id] = hold
        return hold

    def get(self, hold_id: str) -> Hold | None:
        return self._holds.get(hold_id)

    def all(self) -> list[Hold]:
        return list(self._holds.values())
