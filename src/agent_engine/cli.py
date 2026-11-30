"""Tiny CLI: run one objective, or list skills/tools.

Usage:
  python -m agent_engine.cli list
  python -m agent_engine.cli run "search notes for evals"
"""
from __future__ import annotations

import json
import sys

from .factory import build_harness


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    harness = build_harness()
    if argv and argv[0] == "list":
        print(json.dumps({"skills": harness.list_skills(),
                          "tools": harness.registry.list_tools()}, indent=2))
        return 0
    if len(argv) >= 2 and argv[0] == "run":
        run = harness.run_objective(" ".join(argv[1:]))
        print(json.dumps(run.to_dict(), indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
