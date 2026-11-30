"""MCP server exposing the harness through EXACTLY 3 tools.

Implemented with the standard library only, speaking the MCP JSON-RPC
surface over stdio (initialize / tools/list / tools/call) — no third-party
dependency, so it runs anywhere the package runs. The three tools:

1. ``run_objective``      — run an objective through the secured harness.
2. ``inspect_audit``      — read the structured audit log (optionally by kind).
3. ``list_capabilities``  — list skills (level-1 disclosure) + registered tools.

Run: ``python -m agent_engine.mcp_server``
"""
from __future__ import annotations

import json
import sys

from .factory import build_harness

_harness = build_harness()

TOOLS = [
    {"name": "run_objective",
     "description": "Run an objective through the secure harness "
                    "(classifier + gate + executor + audit).",
     "inputSchema": {"type": "object",
                     "properties": {
                         "objective": {"type": "string"},
                         "skills": {"type": "array",
                                    "items": {"type": "string"}}},
                     "required": ["objective"]}},
    {"name": "inspect_audit",
     "description": "Return audit-log events, optionally filtered by kind.",
     "inputSchema": {"type": "object",
                     "properties": {"kind": {"type": "string"}}}},
    {"name": "list_capabilities",
     "description": "List Agent Skills (summaries only) and registered "
                    "tools with risk classes.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def call_tool(name: str, arguments: dict) -> dict:
    if name == "run_objective":
        run = _harness.run_objective(arguments["objective"],
                                     skill_names=arguments.get("skills"))
        return run.to_dict()
    if name == "inspect_audit":
        kind = arguments.get("kind")
        events = _harness.audit.to_list()
        if kind:
            events = [e for e in events if e["kind"] == kind]
        return {"events": events, "count": len(events)}
    if name == "list_capabilities":
        return {"skills": _harness.list_skills(),
                "tools": _harness.registry.list_tools()}
    raise KeyError(f"unknown MCP tool: {name}")


def tool_names() -> list[str]:
    return [t["name"] for t in TOOLS]


def handle(request: dict) -> dict | None:
    method = request.get("method", "")
    rid = request.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "agent-engine", "version": "0.1.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params", {})
        try:
            result = call_tool(params.get("name", ""),
                               params.get("arguments", {}))
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text",
                             "text": json.dumps(result, default=str)}],
                "structuredContent": result}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid, "error": {
                "code": -32602, "message": str(exc)}}
    if method.startswith("notifications/"):
        return None
    return {"jsonrpc": "2.0", "id": rid, "error": {
        "code": -32601, "message": f"method not found: {method}"}}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(request)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
