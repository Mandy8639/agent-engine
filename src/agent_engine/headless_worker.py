"""Subprocess worker for the simulated headless executor.

Reads one JSON line {"tool": ..., "args": {...}} on stdin, runs the
built-in tool, writes one JSON line on stdout. Run as:
``python -m agent_engine.headless_worker``.
"""
from __future__ import annotations

import json
import sys


def main() -> int:
    from .tools_builtin import build_registry

    payload = json.loads(sys.stdin.read())
    registry = build_registry()
    spec = registry.get(payload["tool"])
    if spec is None or spec.fn is None:
        print(json.dumps({"ok": False,
                          "error": f"unknown tool: {payload['tool']}"}))
        return 0
    try:
        result = spec.fn(**payload.get("args", {}))
        print(json.dumps({"ok": True, "result": result}))
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
