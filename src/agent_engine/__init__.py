"""agent_engine — a secure-by-design agent harness (synthetic demo).

Components:
- Harness: general-purpose plan -> tool call -> observe loop.
- Skills: runtime-loaded Agent Skill packages with progressive disclosure.
- Registry: dynamic tool/plugin registration and discovery.
- Gate: deterministic allow/hold/block permission architecture.
- Classifier: deterministic payload screening of tool inputs AND outputs.
- Executors: local (in-process) and simulated headless (subprocess).
- Audit: structured record of every decision.

All data in this package is SYNTHETIC. The planner is a deterministic
offline stub (no model calls, $0). See README for honest limits.
"""

__version__ = "0.1.0"
