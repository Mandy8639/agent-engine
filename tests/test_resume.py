import pytest


def test_hold_then_approve_executes(harness):
    step = harness.execute_call("delete_note", {"note_id": "N-001"})
    assert step.status == "held" and step.hold_id
    resumed = harness.resume(step.hold_id, approved=True)
    assert resumed.status == "completed"
    assert resumed.output["deleted"] is True


def test_resume_exactly_once(harness):
    step = harness.execute_call("delete_note", {"note_id": "N-001"})
    harness.resume(step.hold_id, approved=True)
    with pytest.raises(RuntimeError):
        harness.resume(step.hold_id, approved=True)


def test_declined_hold_never_executes(harness):
    step = harness.execute_call("delete_note", {"note_id": "N-002"})
    resumed = harness.resume(step.hold_id, approved=False)
    assert resumed.status == "declined"
    check = harness.execute_call("read_note", {"note_id": "N-002"})
    assert check.output["title"] == "Reading list"  # still there
    with pytest.raises(RuntimeError):
        harness.resume(step.hold_id, approved=True)


def test_unknown_hold_raises(harness):
    with pytest.raises(KeyError):
        harness.resume("HOLD-999", approved=True)


def test_hold_is_audited(harness):
    step = harness.execute_call("send_message",
                                {"to": "a@b.com", "body": "hi"})
    harness.resume(step.hold_id, approved=True)
    kinds = [e.kind for e in harness.audit.events]
    assert "hold" in kinds and "resume" in kinds
