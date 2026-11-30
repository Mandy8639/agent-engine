"""Executor abstraction: one interface, two executors.

- ``LocalExecutor`` — runs the tool callable in-process. Fast, used by the
  eval and tests.
- ``HeadlessExecutor`` — SIMULATED headless: it runs the tool call in a
  separate local subprocess (``python -m agent_engine.headless_worker``)
  with the call serialised as JSON over stdin/stdout, the way a headless
  cloud executor would be invoked. It is honestly a local subprocess, NOT
  a cloud service, and it can only run built-in tools (callables are not
  serialisable); that limit is stated, not hidden.

Both return the same result shape, so the harness loop is executor-blind.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from abc import ABC, abstractmethod
from pathlib import Path

from .registry import ToolSpec


class Executor(ABC):
    name = "base"

    @abstractmethod
    def execute(self, spec: ToolSpec, args: dict) -> dict:
        raise NotImplementedError


class LocalExecutor(Executor):
    name = "local"

    def execute(self, spec: ToolSpec, args: dict) -> dict:
        if spec.fn is None:
            return {"error": f"tool {spec.name} has no callable"}
        try:
            return {"ok": True, "executor": self.name,
                    "result": spec.fn(**args)}
        except Exception as exc:  # tool errors are observations, not crashes
            return {"ok": False, "executor": self.name,
                    "error": f"{type(exc).__name__}: {exc}"}


class HeadlessExecutor(Executor):
    """Simulated headless executor: subprocess, JSON over stdio."""

    name = "headless-simulated"
    BUILTIN_ONLY = True

    def execute(self, spec: ToolSpec, args: dict) -> dict:
        if spec.plugin != "builtin":
            return {"ok": False, "executor": self.name,
                    "error": "simulated headless executor runs built-in "
                             "tools only (callables are not serialisable)"}
        payload = json.dumps({"tool": spec.name, "args": args})
        env = dict(os.environ)
        src_root = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = src_root + os.pathsep + env.get("PYTHONPATH", "")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "agent_engine.headless_worker"],
                input=payload, capture_output=True, text=True, timeout=30,
                env=env)
        except Exception as exc:
            return {"ok": False, "executor": self.name,
                    "error": f"{type(exc).__name__}: {exc}"}
        if proc.returncode != 0:
            return {"ok": False, "executor": self.name,
                    "error": (proc.stderr or "worker failed").strip()[:400]}
        out = json.loads(proc.stdout)
        out["executor"] = self.name
        return out
