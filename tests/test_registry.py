import pytest

from agent_engine.gate import COMPUTE
from agent_engine.registry import ToolRegistry, ToolSpec


def test_builtin_tools_registered(harness):
    names = harness.registry.names()
    for expected in ("search_notes", "read_note", "write_note",
                     "delete_note", "send_message", "fetch_page",
                     "summarize_text"):
        assert expected in names


def test_dynamic_registration_is_discoverable(harness):
    harness.registry.register(ToolSpec(
        "shout", "demo plugin", COMPUTE, {"text": "string"},
        lambda text: {"text": text.upper()}, plugin="test"))
    listed = {t["name"] for t in harness.registry.list_tools()}
    assert "shout" in listed


def test_duplicate_registration_rejected(harness):
    with pytest.raises(ValueError):
        harness.registry.register(ToolSpec(
            "search_notes", "dup", COMPUTE, {}, lambda: {}))


def test_bad_risk_class_rejected():
    reg = ToolRegistry()
    with pytest.raises(ValueError):
        reg.register(ToolSpec("x", "x", "spicy", {}, lambda: {}))


def test_public_view_hides_callable(harness):
    for tool in harness.registry.list_tools():
        assert "fn" not in tool
