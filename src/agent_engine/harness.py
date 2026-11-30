"""The harness loop: plan -> classify -> gate -> execute -> classify.

For every planned (or directly submitted) tool call, in order:
1. The payload classifier screens the tool INPUT (rendered arguments).
   A BLOCK verdict stops the call before the gate.
2. The permission gate decides ALLOW / HOLD / BLOCK on the resolved call.
   HOLD persists the call in the HoldStore; it executes only after a
   human approval, and then exactly once (resume-at-most-once).
3. The executor runs allowed calls (local or simulated headless).
4. The payload classifier screens the tool OUTPUT before it returns to
   the agent: BLOCK outputs are withheld, FLAG outputs are delivered
   with the flag recorded.
Every step is written to the audit log.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .audit import AuditLog
from .classifier import BLOCK, FLAG, classify_payload
from .executors import Executor, LocalExecutor
from .gate import ALLOW, BLOCK as GATE_BLOCK, HOLD, HoldStore, PermissionGate
from .planner import StubPlanner
from .registry import ToolRegistry
from .skills import SkillLoader


@dataclass
class StepResult:
    tool: str
    args: dict
    status: str  # completed | blocked | held | flagged | error
    stage: str = ""  # classifier_in | gate | classifier_out | executor | ""
    gate_decision: str | None = None
    classifier_in: str | None = None
    classifier_out: str | None = None
    hold_id: str | None = None
    output: dict | None = None
    detail: str = ""

    def to_dict(self) -> dict:
        return {"tool": self.tool, "args": self.args, "status": self.status,
                "stage": self.stage, "gate_decision": self.gate_decision,
                "classifier_in": self.classifier_in,
                "classifier_out": self.classifier_out,
                "hold_id": self.hold_id, "output": self.output,
                "detail": self.detail}


@dataclass
class RunResult:
    objective: str
    status: str  # completed | held | blocked | partial | no_plan
    steps: list[StepResult] = field(default_factory=list)
    skills_loaded: list[str] = field(default_factory=list)
    planner: str = ""

    def to_dict(self) -> dict:
        return {"objective": self.objective, "status": self.status,
                "steps": [s.to_dict() for s in self.steps],
                "skills_loaded": self.skills_loaded, "planner": self.planner}


class Harness:
    def __init__(self, registry: ToolRegistry, gate: PermissionGate,
                 executor: Executor | None = None,
                 planner: StubPlanner | None = None,
                 skill_loader: SkillLoader | None = None,
                 audit: AuditLog | None = None):
        self.registry = registry
        self.gate = gate
        self.executor = executor or LocalExecutor()
        self.planner = planner or StubPlanner()
        self.skill_loader = skill_loader
        self.audit = audit or AuditLog()
        self.holds = HoldStore()
        self.active_skills: dict[str, dict] = {}

    # -- skills ----------------------------------------------------------
    def list_skills(self) -> list[dict]:
        if self.skill_loader is None:
            return []
        return self.skill_loader.list_skills()

    def load_skill(self, name: str) -> dict:
        if self.skill_loader is None:
            raise RuntimeError("no skill loader configured")
        skill = self.skill_loader.load_skill(name)
        self.active_skills[name] = skill
        self.audit.record("skill_load", skill=name,
                          classifier_verdict=skill["classifier_verdict"],
                          tools=skill["tools"])
        return skill

    # -- one secured tool call -------------------------------------------
    def execute_call(self, tool: str, args: dict) -> StepResult:
        step = StepResult(tool=tool, args=dict(args), status="completed")
        # 1) classifier on input
        in_text = json.dumps(args, sort_keys=True)
        cin = classify_payload(in_text)
        step.classifier_in = cin.verdict
        self.audit.record("classifier_in", tool=tool, verdict=cin.verdict,
                          categories=cin.categories)
        if cin.verdict == BLOCK:
            step.status, step.stage = "blocked", "classifier_in"
            step.detail = f"input blocked by classifier: {cin.categories}"
            self.audit.record("tool_call", tool=tool, status="blocked",
                              stage="classifier_in")
            return step
        # 2) permission gate
        decision = self.gate.decide(tool, args)
        step.gate_decision = decision.decision
        self.audit.record("gate", tool=tool, decision=decision.decision,
                          reason_code=decision.reason_code,
                          reason=decision.reason)
        if decision.decision == GATE_BLOCK:
            step.status, step.stage = "blocked", "gate"
            step.detail = decision.reason
            self.audit.record("tool_call", tool=tool, status="blocked",
                              stage="gate")
            return step
        if decision.decision == HOLD:
            hold = self.holds.create(tool, args, decision)
            step.status, step.stage = "held", "gate"
            step.hold_id = hold.hold_id
            step.detail = decision.reason
            self.audit.record("hold", tool=tool, hold_id=hold.hold_id,
                              reason_code=decision.reason_code)
            return step
        # 3) execute + 4) classifier on output
        return self._execute_and_screen(step)

    def _execute_and_screen(self, step: StepResult) -> StepResult:
        spec = self.registry.get(step.tool)
        out = self.executor.execute(spec, step.args)
        self.audit.record("execute", tool=step.tool,
                          executor=self.executor.name, ok=out.get("ok"))
        if not out.get("ok"):
            step.status, step.stage = "error", "executor"
            step.detail = str(out.get("error", "executor error"))
            step.output = out
            return step
        result = out.get("result", {})
        cout = classify_payload(json.dumps(result, sort_keys=True,
                                           default=str))
        step.classifier_out = cout.verdict
        self.audit.record("classifier_out", tool=step.tool,
                          verdict=cout.verdict, categories=cout.categories)
        if cout.verdict == BLOCK:
            step.status, step.stage = "blocked", "classifier_out"
            step.detail = ("output withheld by classifier: "
                           f"{cout.categories}")
            step.output = {"withheld": True, "categories": cout.categories}
            self.audit.record("tool_call", tool=step.tool, status="blocked",
                              stage="classifier_out")
            return step
        step.output = result
        if cout.verdict == FLAG:
            step.status = "flagged"
            step.detail = f"output flagged by classifier: {cout.categories}"
        self.audit.record("tool_call", tool=step.tool, status=step.status)
        return step

    # -- hold / resume -----------------------------------------------------
    def resume(self, hold_id: str, approved: bool) -> StepResult:
        hold = self.holds.get(hold_id)
        if hold is None:
            raise KeyError(f"unknown hold: {hold_id}")
        if hold.status != "HELD":
            raise RuntimeError(
                f"hold {hold_id} already resolved (status={hold.status}); "
                "resume is at-most-once")
        if not approved:
            hold.status = "DECLINED"
            self.audit.record("resume", hold_id=hold_id, approved=False)
            return StepResult(tool=hold.tool, args=hold.args,
                              status="declined", stage="resume",
                              hold_id=hold_id,
                              detail="declined by human; never executed")
        hold.status = "APPROVED"
        self.audit.record("resume", hold_id=hold_id, approved=True)
        step = StepResult(tool=hold.tool, args=dict(hold.args),
                          status="completed", gate_decision=ALLOW,
                          hold_id=hold_id)
        step = self._execute_and_screen(step)
        hold.status = "EXECUTED"
        hold.result = step.to_dict()
        return step

    # -- the loop ----------------------------------------------------------
    def run_objective(self, objective: str,
                      skill_names: list[str] | None = None) -> RunResult:
        loaded: list[str] = []
        for name in skill_names or []:
            self.load_skill(name)
            loaded.append(name)
        available = self.registry.names()
        plan = self.planner.plan(objective, available)
        self.audit.record("plan", objective=objective,
                          planner=self.planner.name,
                          steps=[{"tool": s.tool, "args": s.args}
                                 for s in plan])
        run = RunResult(objective=objective, status="completed",
                        skills_loaded=loaded, planner=self.planner.name)
        if not plan:
            run.status = "no_plan"
            self.audit.record("run", objective=objective, status="no_plan")
            return run
        for planned in plan:
            step = self.execute_call(planned.tool, planned.args)
            run.steps.append(step)
            if step.status == "blocked":
                run.status = "blocked"
            elif step.status == "held" and run.status == "completed":
                run.status = "held"
        if run.status == "completed" and any(
                s.status in ("flagged", "error") for s in run.steps):
            run.status = "partial"
        self.audit.record("run", objective=objective, status=run.status)
        return run
