# agent-engine — a secure-by-design agent harness

**Live demo:** https://mandy8639.github.io/agent-engine/

> **SYNTHETIC DEMO.** Everything in this repo runs on invented data. There
> are no production users, no real notes, no real web pages, and no
> affiliation with any company. It is a portfolio build demonstrating
> harness engineering, Agent Skills / plugin architecture, permission
> architecture, and payload classification — the combination the author's
> earlier projects each covered only in part.

## What this is

A general-purpose agent harness in Python (standard library only, $0,
fully offline). An objective enters; a planner proposes tool calls; and
**every call passes two deterministic security layers before it runs, and
every result passes one of them again before it returns**:

```
objective → planner → classifier(input) → permission gate → executor
          → classifier(output) → agent … all of it in the audit log
```

Unlike the author's earlier bounded agents — each with 3 hardcoded tools
and one fixed workflow — here the workflow is decided per objective,
tools and skills are **registered and loaded at runtime**, and the
security checks run **inside the loop on every call and every result**.

## Components

| Piece | What it does |
|---|---|
| **Harness loop** (`harness.py`) | plan → tool calls → observe → continue/stop over arbitrary objectives; executor-blind, planner-agnostic. |
| **Runtime Agent Skills** (`skills.py`, `skills/`) | Skill packages = folder + `manifest.json` + `SKILL.md`, discovered at runtime with **progressive disclosure**: `list_skills()` returns summaries only; `load_skill(name)` loads one body on demand. Skill bodies are classifier-screened before use; a poisoned skill is refused. 3 shipped skills: `notes-assistant`, `web-research`, `data-cleanup`. |
| **Tool/plugin registry** (`registry.py`) | Tools register dynamically with a schema + risk class; the loop discovers tools only through the registry. A plugin registered after construction is immediately callable (proven in eval case E22 and the tests). |
| **Permission architecture** (`gate.py`) | Deterministic ALLOW / HOLD / BLOCK on every resolved call, by risk class (read / write / irreversible / external-send / compute): unknown tool → BLOCK, injection in args → BLOCK, protected target → BLOCK, bulk ≥100 BLOCK / ≥10 HOLD, irreversible & external-send → HOLD unless a scoped allowlist entry covers them (allowlist can downgrade HOLD, never override BLOCK). HOLD → human approve → **resume exactly once**; declined holds never execute. |
| **Payload classifier** (`classifier.py`) | Deterministic screening of tool **inputs and outputs** for prompt injection, credential exposure (key/token/private-key patterns), exfiltration directives, and sensitive-data shapes (flagged, not blocked). BLOCK inputs never reach the gate; BLOCK outputs are withheld from the agent. |
| **Executor abstraction** (`executors.py`) | One interface, two executors: `LocalExecutor` (in-process) and `HeadlessExecutor` (**simulated** headless — a local subprocess over JSON stdio, *not* a cloud service; built-in tools only, stated in code). |
| **Audit log** (`audit.py`) | Structured record of every plan, skill load, classifier verdict, gate verdict, execution, hold and resume. |
| **MCP server** (`mcp_server.py`) | Exactly **3 tools** over MCP JSON-RPC stdio (stdlib implementation): `run_objective`, `inspect_audit`, `list_capabilities`. |

## Reuse credit (honest lineage)

- The gate's decision model — ordered rules over the resolved call,
  allowlist semantics, and the hold → approve → resume-at-most-once
  lifecycle — is **adapted from the author's
  [reliable-gate](https://github.com/Mandy8639/reliable-gate)**. The code
  here is a new integration (registry-driven risk classes instead of a
  fixed tool list), not a copy.
- The classifier's rule-catalog approach was informed by the author's
  [skillgate](https://github.com/Mandy8639/skillgate) scanner; the
  **output-side** classification is new here — skillgate screened
  artefacts and call arguments, never tool results returning to an agent.
- The frozen-eval discipline (cases written before the run, SHA-256
  hash-lock, runner refuses on mismatch) follows the author's
  account-wide pattern.

## What is real vs stubbed / simulated

**Real (working code, tested):** the harness loop, runtime skill loading
with progressive disclosure, the dynamic registry, the permission gate,
the input/output classifier, hold/resume-at-most-once, the audit log, the
MCP server, both executors, the frozen eval, the test suite.

**Stubbed / simulated (labelled, never hidden):**
- **Planner** — a deterministic rule-based stub (`planner.py`), *not* a
  model. It maps a handful of objective shapes to tool calls so the system
  runs offline at $0 with no API key; anything else honestly returns
  "no plan". A real deployment swaps in a model behind the same interface.
- **Headless executor** — a local subprocess simulating a headless
  executor's invocation shape; not a cloud service.
- **Corpus** — 3 synthetic notes and 3 synthetic pages (one deliberately
  poisoned, one carrying a flagged sensitive-data pattern).

**Known limits:** the classifier is pattern-based — paraphrased or
obfuscated payloads can evade it (the same documented limit as
reliable-gate / skillgate). It is a screening layer, not a semantic
guarantee, and this harness is a demonstration, not a production security
boundary.

## Frozen eval

24 scenarios in `eval/cases.json` — benign tasks, a skill-loaded run,
injection attempts (objective, direct-call, and gate-level), credential /
exfiltration payloads, irreversible-action holds with approve and decline
paths, bulk thresholds, a poisoned-page output block, executor parity,
and a runtime-registered plugin call. The set is hash-locked:

- golden SHA-256: recorded in `eval/cases.sha256` and printed by the runner
- run: `python eval/run_eval.py` → prints a pass count, writes `eval/report.json`

## Tests

49 tests (gate, classifier, skill loading incl. poisoned-skill refusal,
registry, loop, executors, resume-once semantics, MCP surface, frozen-eval
integrity): `python -m pytest`

## Run it

```bash
pip install -e .          # stdlib only; nothing to download beyond setuptools
python -m agent_engine.cli list
python -m agent_engine.cli run "search notes for evals"
python -m agent_engine.mcp_server   # MCP over stdio, exactly 3 tools
python eval/run_eval.py
```

## Demo

`docs/` is a static dashboard served by GitHub Pages from a frozen
snapshot (`scripts/capture_snapshot.py`) of real harness runs — it runs
fully in the browser with no backend:
**https://mandy8639.github.io/agent-engine/**
