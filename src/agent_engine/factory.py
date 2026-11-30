"""Assemble a ready-to-run harness with the built-in tools and skills."""
from __future__ import annotations

from pathlib import Path

from .audit import AuditLog
from .executors import LocalExecutor
from .gate import AllowlistEntry, PermissionGate
from .harness import Harness
from .skills import SkillLoader
from .tools_builtin import build_registry

DEFAULT_SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"


def build_harness(executor=None, skills_dir=None, allowlist=None,
                  audit: AuditLog | None = None) -> Harness:
    registry = build_registry()
    gate = PermissionGate(registry, allowlist=allowlist or [])
    loader = SkillLoader(skills_dir or DEFAULT_SKILLS_DIR)
    return Harness(registry=registry, gate=gate,
                   executor=executor or LocalExecutor(),
                   skill_loader=loader, audit=audit)


def internal_allowlist() -> list[AllowlistEntry]:
    """Example scoped allowlist: sends to the synthetic internal domain."""
    return [AllowlistEntry("send_message", "domain=internal.example.com")]
