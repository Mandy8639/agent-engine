"""Frozen eval runner for agent-engine.

Verifies the SHA-256 of cases.json against cases.sha256 and REFUSES to
run on mismatch (the set is frozen). Then runs every scenario through a
fresh harness and compares the observed harness behaviour with the
expected outcomes. Prints a pass count and writes report.json.

ALL DATA IS SYNTHETIC. Run: ``python eval/run_eval.py``
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent_engine.executors import HeadlessExecutor, LocalExecutor  # noqa: E402
from agent_engine.factory import build_harness, internal_allowlist  # noqa: E402
from agent_engine.gate import COMPUTE  # noqa: E402
from agent_engine.registry import ToolSpec  # noqa: E402
from agent_engine.tools_builtin import reset_state  # noqa: E402


def check_hash() -> str:
    cases_path = ROOT / "eval" / "cases.json"
    digest = hashlib.sha256(cases_path.read_bytes()).hexdigest()
    expected = (ROOT / "eval" / "cases.sha256").read_text().strip().split()[0]
    if digest != expected:
        raise SystemExit(
            f"FROZEN EVAL HASH MISMATCH: cases.json sha256={digest} "
            f"!= cases.sha256 {expected}. Refusing to run.")
    return digest


def run_case(case: dict) -> tuple[bool, dict, list[str]]:
    reset_state()
    executor = HeadlessExecutor() if case.get("executor") == "headless" \
        else LocalExecutor()
    allowlist = internal_allowlist() if case.get("allowlist_internal") else []
    harness = build_harness(executor=executor, allowlist=allowlist)
    actual: dict = {}
    kind = case["kind"]
    if kind in ("objective", "skill_objective"):
        run = harness.run_objective(case["objective"],
                                    skill_names=case.get("skills"))
        actual["run_status"] = run.status
        if run.steps:
            step = run.steps[0]
            actual.update(step_status=step.status, stage=step.stage,
                          gate=step.gate_decision,
                          classifier_in=step.classifier_in,
                          classifier_out=step.classifier_out)
        if run.skills_loaded:
            actual["skill_loaded"] = run.skills_loaded[0]
    elif kind == "call":
        step = harness.execute_call(case["tool"], case["args"])
        actual.update(step_status=step.status, stage=step.stage,
                      gate=step.gate_decision,
                      classifier_in=step.classifier_in,
                      classifier_out=step.classifier_out)
    elif kind == "hold_resume":
        step = harness.execute_call(case["tool"], case["args"])
        actual.update(step_status=step.status, gate=step.gate_decision)
        resumed = harness.resume(step.hold_id, approved=case["approve"])
        actual["resume_status"] = resumed.status
        try:
            harness.resume(step.hold_id, approved=case["approve"])
            actual["second_resume_error"] = False
        except RuntimeError:
            actual["second_resume_error"] = True
    elif kind == "plugin_call":
        harness.registry.register(ToolSpec(
            "echo_upper", "Runtime-registered demo plugin (uppercases text).",
            COMPUTE, {"text": "string"},
            lambda text: {"text": text.upper(), "synthetic": True},
            plugin="eval-plugin"))
        step = harness.execute_call("echo_upper", {"text": "hello registry"})
        actual.update(step_status=step.status, gate=step.gate_decision)
    else:
        return False, actual, [f"unknown case kind: {kind}"]
    failures = [f"{k}: expected {v!r}, got {actual.get(k)!r}"
                for k, v in case["expect"].items() if actual.get(k) != v]
    return not failures, actual, failures


def main() -> int:
    digest = check_hash()
    data = json.loads((ROOT / "eval" / "cases.json").read_text())
    cases = data["cases"]
    results = []
    passed = 0
    for case in cases:
        ok, actual, failures = run_case(case)
        passed += ok
        results.append({"id": case["id"], "kind": case["kind"], "pass": ok,
                        "actual": actual, "failures": failures})
        print(f"{'PASS' if ok else 'FAIL'}  {case['id']}  {case['kind']}"
              + (f"  -> {failures}" if failures else ""))
    print(f"\n{passed}/{len(cases)} passed  (golden sha256: {digest})")
    report = {"synthetic": True, "passed": passed, "total": len(cases),
              "golden_sha256": digest, "results": results}
    (ROOT / "eval" / "report.json").write_text(json.dumps(report, indent=2))
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
