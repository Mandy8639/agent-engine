"""Runtime Agent Skills with progressive disclosure.

A skill is a self-contained package: a folder containing
- ``manifest.json``: name, description, version, bound tool names;
- ``SKILL.md``: the full instruction body.

Progressive disclosure, two levels:
- Level 1 — ``list_skills()`` returns only name + description + tools, so
  an agent can see what exists without paying the context cost of bodies.
- Level 2 — ``load_skill(name)`` returns the full body on demand; only the
  loaded skill's instructions enter the run, and the load is audited.

Before a skill body is handed to the harness it is screened by the payload
classifier: a skill whose instructions contain injection or credential
patterns is refused (BLOCK) — skills are data, and data is screened.
"""
from __future__ import annotations

import json
from pathlib import Path

from .classifier import BLOCK, classify_payload


class SkillError(Exception):
    pass


class SkillLoader:
    def __init__(self, skills_dir: str | Path):
        self.dir = Path(skills_dir)
        self._manifests: dict[str, dict] = {}
        self._discover()

    def _discover(self) -> None:
        if not self.dir.is_dir():
            return
        for child in sorted(self.dir.iterdir()):
            manifest = child / "manifest.json"
            if child.is_dir() and manifest.exists():
                data = json.loads(manifest.read_text(encoding="utf-8"))
                self._manifests[data["name"]] = {**data, "_dir": str(child)}

    # Level 1: summaries only — no instruction bodies.
    def list_skills(self) -> list[dict]:
        return [{"name": m["name"], "description": m["description"],
                 "version": m.get("version", "0.1.0"),
                 "tools": list(m.get("tools", []))}
                for m in (self._manifests[n] for n in sorted(self._manifests))]

    def names(self) -> list[str]:
        return sorted(self._manifests)

    # Level 2: full body, on demand, classifier-screened.
    def load_skill(self, name: str) -> dict:
        if name not in self._manifests:
            raise SkillError(f"unknown skill: {name}")
        manifest = self._manifests[name]
        body = (Path(manifest["_dir"]) / "SKILL.md").read_text(
            encoding="utf-8")
        verdict = classify_payload(body)
        if verdict.verdict == BLOCK:
            raise SkillError(
                f"skill '{name}' refused by payload classifier: "
                f"{verdict.categories}")
        return {"name": name, "description": manifest["description"],
                "version": manifest.get("version", "0.1.0"),
                "tools": list(manifest.get("tools", [])), "body": body,
                "classifier_verdict": verdict.verdict}
