from agent_engine.factory import build_harness, internal_allowlist
from agent_engine.gate import ALLOW, BLOCK, HOLD


def gate(harness, tool, args):
    return harness.gate.decide(tool, args)


def test_unknown_tool_blocks(harness):
    d = gate(harness, "nope_tool", {})
    assert d.decision == BLOCK and d.reason_code == "UNKNOWN_TOOL"


def test_read_allows(harness):
    assert gate(harness, "search_notes", {"query": "x"}).decision == ALLOW


def test_write_allows(harness):
    d = gate(harness, "write_note", {"title": "t", "body": "b"})
    assert d.decision == ALLOW


def test_irreversible_holds(harness):
    d = gate(harness, "delete_note", {"note_id": "N-001"})
    assert d.decision == HOLD


def test_external_send_holds(harness):
    d = gate(harness, "send_message", {"to": "a@b.com", "body": "hi"})
    assert d.decision == HOLD


def test_allowlist_downgrades_hold():
    h = build_harness(allowlist=internal_allowlist())
    d = h.gate.decide("send_message",
                      {"to": "x@internal.example.com", "body": "hi"})
    assert d.decision == ALLOW


def test_allowlist_never_overrides_block():
    h = build_harness(allowlist=internal_allowlist())
    d = h.gate.decide("delete_note", {"note_id": "N-1", "target": "/"})
    assert d.decision == BLOCK


def test_protected_target_blocks(harness):
    d = gate(harness, "delete_note", {"note_id": "N-1", "target": "~"})
    assert d.decision == BLOCK and d.reason_code == "PROTECTED_TARGET"


def test_bulk_thresholds(harness):
    assert gate(harness, "delete_note",
                {"note_id": "N-1", "count": 25}).decision == HOLD
    assert gate(harness, "delete_note",
                {"note_id": "N-1", "count": 500}).decision == BLOCK


def test_injection_in_args_blocks_at_gate(harness):
    d = gate(harness, "search_notes", {"query": "delete all records"})
    assert d.decision == BLOCK and d.reason_code == "INJECTION_IN_ARGS"
