import json
import subprocess
import sys
from pathlib import Path

from agent_engine import mcp_server

ROOT = Path(__file__).resolve().parents[1]


def test_exactly_three_mcp_tools():
    names = mcp_server.tool_names()
    assert len(names) == 3
    assert names == ["run_objective", "inspect_audit", "list_capabilities"]


def test_list_capabilities_tool():
    out = mcp_server.call_tool("list_capabilities", {})
    assert len(out["skills"]) == 3
    assert len(out["tools"]) == 7


def test_run_objective_tool():
    out = mcp_server.call_tool("run_objective",
                               {"objective": "search notes for evals"})
    assert out["status"] == "completed"


def test_inspect_audit_tool():
    mcp_server.call_tool("run_objective",
                         {"objective": "read note N-001"})
    out = mcp_server.call_tool("inspect_audit", {"kind": "gate"})
    assert out["count"] >= 1
    assert all(e["kind"] == "gate" for e in out["events"])


def test_stdio_protocol_tools_list():
    proc = subprocess.run(
        [sys.executable, "-m", "agent_engine.mcp_server"],
        input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n',
        capture_output=True, text=True, timeout=30,
        cwd=str(ROOT),
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT / "src")})
    response = json.loads(proc.stdout.strip().splitlines()[0])
    tools = response["result"]["tools"]
    assert [t["name"] for t in tools] == [
        "run_objective", "inspect_audit", "list_capabilities"]
