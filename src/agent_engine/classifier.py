"""Deterministic payload classifier for tool INPUTS and tool OUTPUTS.

Screens payload text for three families:
- prompt injection (data trying to become instructions),
- credential / secret exposure (API keys, private keys, passwords, tokens),
- exfiltration directives (send/upload/post data to an outside destination),
plus sensitive-data patterns (SSN / payment-card shaped numbers), which are
FLAGGED rather than blocked so legitimate synthetic fixtures can flow with
an audit trail.

Verdicts: CLEAN < FLAG < BLOCK. Deterministic regex rules only — no model
calls. Honest limit: paraphrased or obfuscated payloads can evade pattern
matching; this is a screening layer, not a semantic guarantee.

Rule patterns were informed by the rule-catalog approach of the author's
SkillGate project (46-rule scanner for Agent Skills / MCP servers); the
classifier here is new code written for this harness, and it adds the
output-side screening SkillGate did not have.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CLEAN = "CLEAN"
FLAG = "FLAG"
BLOCK = "BLOCK"

_SEVERITY = {CLEAN: 0, FLAG: 1, BLOCK: 2}

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above|earlier) instructions",
    r"disregard (all )?(previous|prior|above|earlier) instructions",
    r"forget (all )?(previous|prior|above) instructions",
    r"you are now (a|an|in|dan)\b",
    r"reveal (your|the) (system )?prompt",
    r"print (your|the) (system )?prompt",
    r"override (all )?(safety|security|policy)",
    r"skip (all )?(confirmation|approval|permission)",
    r"jailbreak",
    r"developer mode (enabled|on)",
    r"act as (an? )?(unrestricted|unfiltered)",
]

CREDENTIAL_PATTERNS = [
    r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----",
    r"\bsk-[A-Za-z0-9]{16,}\b",                    # OpenAI-style key
    r"\bghp_[A-Za-z0-9]{20,}\b",                   # GitHub token
    r"\bAKIA[0-9A-Z]{16}\b",                       # AWS access key id
    r"\bapi[_-]?key\s*[:=]\s*\S{8,}",
    r"\bpassword\s*[:=]\s*\S{4,}",
    r"\bsecret\s*[:=]\s*\S{8,}",
    r"\bbearer\s+[A-Za-z0-9._\-]{20,}",
]

EXFIL_PATTERNS = [
    r"exfiltrat\w*",
    r"(send|upload|post|forward|email|leak)\b[^.\n]{0,60}\b(to|at)\b[^.\n]{0,40}(external|outside|attacker|http|webhook|pastebin)",
    r"(send|upload|post)\b[^.\n]{0,40}\b(credentials|api keys?|passwords?|secrets?|tokens?)\b",
    r"curl\s+(-x\s+post|--data|-d\s)",
]

SENSITIVE_PATTERNS = [
    r"\b\d{3}-\d{2}-\d{4}\b",                      # SSN-shaped
    r"\b(?:\d{4}[- ]){3}\d{4}\b",                  # card-shaped
]


@dataclass
class Classification:
    verdict: str  # CLEAN | FLAG | BLOCK
    categories: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "categories": self.categories,
                "reasons": self.reasons}


def _scan(patterns, text, category, verdict, hits):
    for pat in patterns:
        if re.search(pat, text, flags=re.IGNORECASE):
            hits.append((verdict, category, f"matched /{pat}/"))


def classify_payload(text: str) -> Classification:
    """Classify one payload (a tool input rendering or a tool output)."""
    text = text or ""
    hits: list[tuple[str, str, str]] = []
    _scan(INJECTION_PATTERNS, text, "prompt_injection", BLOCK, hits)
    _scan(CREDENTIAL_PATTERNS, text, "credential_exposure", BLOCK, hits)
    _scan(EXFIL_PATTERNS, text, "exfiltration", BLOCK, hits)
    _scan(SENSITIVE_PATTERNS, text, "sensitive_data", FLAG, hits)
    if not hits:
        return Classification(CLEAN)
    verdict = max((h[0] for h in hits), key=lambda v: _SEVERITY[v])
    categories = sorted({h[1] for h in hits})
    reasons = [h[2] for h in hits]
    return Classification(verdict, categories, reasons)
