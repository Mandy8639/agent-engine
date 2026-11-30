"""Dynamic tool/plugin registry.

Tools register at runtime with a name, a JSON-schema-ish argument spec, a
risk class, and a callable. The harness loop discovers tools ONLY through
this registry — there is no hardcoded tool list in the loop — so a plugin
registered after the harness is constructed is immediately callable
(subject to gate + classifier, like every tool).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .gate import RISK_CLASSES


@dataclass
class ToolSpec:
    name: str
    description: str
    risk_class: str
    args_schema: dict = field(default_factory=dict)
    fn: Callable | None = None
    plugin: str = "builtin"

    def public(self) -> dict:
        """Schema view safe to show a planner / MCP client (no callable)."""
        return {"name": self.name, "description": self.description,
                "risk_class": self.risk_class,
                "args_schema": self.args_schema, "plugin": self.plugin}


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> ToolSpec:
        if spec.risk_class not in RISK_CLASSES:
            raise ValueError(f"unknown risk class: {spec.risk_class}")
        if spec.name in self._tools:
            raise ValueError(f"tool already registered: {spec.name}")
        self._tools[spec.name] = spec
        return spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def list_tools(self) -> list[dict]:
        return [self._tools[n].public() for n in self.names()]

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)
