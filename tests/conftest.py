import pytest

from agent_engine.factory import build_harness
from agent_engine.tools_builtin import reset_state


@pytest.fixture()
def harness():
    reset_state()
    return build_harness()
