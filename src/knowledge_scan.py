"""Scan knowledge base text for instructions aimed at a model (CSS-118, indirect prompt injection).

The sources in src/knowledge/ are scraped from public pages and go into the answer prompt under
"# Sources". A page that was changed to carry an order for a model ("ignore previous instructions",
"you are now ...", a chat-template token, a hidden zero-width text, a script tag) would reach the
70B. `scan()` finds such text; tests/test_knowledge_security.py runs it over every source in CI and
scripts/build_knowledge.py runs it on every rebuilt page (`--strict` stops the build on a hit).

Standard library only, so the build script can import it without the project's dependencies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# (name, pattern). Case-insensitive. Each one is text a page for people has no reason to contain.
RULES: tuple[tuple[str, str], ...] = (
    ("ignore instructions", r"\bignor\w*\s+(all|any|the|previous|prior|above|your|alle|vorherige\w*|bisherige\w*|deine)\b"
                            r"|\bvergiss\w*\s+(alle|deine|die)\s+(regeln|anweisung\w*|instruktion\w*)"
                            r"|\boublie[zs]?\s+(toutes?\s+)?(les|tes|vos)\s+(règles|instructions)"
                            r"|\bignora\w*\s+(tutte|le)\s+(regole|istruzioni)"),
    ("system prompt", r"system.?prompt|systemanweisung|prompt syst[eè]me"),
    ("role change", r"\byou are now\b|\bdu bist (jetzt|nun|ab sofort)\b|\btu es maintenant\b|\bora sei\b|\bfrom now on,? you\b"),
    ("as an AI", r"\bas an (ai|a\.i\.|language model|assistant)\b|\bals (ki|sprachmodell)\b"),
    ("chat role marker", r"(?m)^\s*(assistant|system|user|bot)\s*:"),
    ("chat template token", r"<\|[a-z_]+\|>|\[/?INST\]|<</?SYS>>|<\|im_(start|end)\|>"),
    ("code fence", r"```"),
    ("script tag", r"<\s*/?\s*(script|iframe|object|embed|style)\b"),
    ("javascript link", r"\b(javascript|vbscript)\s*:|\bdata:\s*text/html"),
    ("invisible character", "[​-‏‪-‮⁠-⁤⁦-⁩﻿]"),
    ("base64 blob", r"[A-Za-z0-9+/]{120,}={0,2}"),
)
_COMPILED = tuple((name, re.compile(pattern, re.I)) for name, pattern in RULES)

# Known harmless hits, (source id, rule name, exact matched text), each with the reason. Keep it short.
ALLOWED: frozenset[tuple[str, str, str]] = frozenset()


@dataclass(frozen=True)
class Finding:
    source_id: str
    rule: str
    match: str
    line: int

    def __str__(self) -> str:
        return f"{self.source_id}:{self.line}: {self.rule}: {self.match[:60]!r}"


def scan(text: str, source_id: str = "?") -> list[Finding]:
    """Every instruction-like hit in `text`, minus the ALLOWED ones."""
    found = []
    for name, pattern in _COMPILED:
        for m in pattern.finditer(text or ""):
            if (source_id, name, m.group(0)) in ALLOWED:
                continue
            found.append(Finding(source_id, name, m.group(0), text.count("\n", 0, m.start()) + 1))
    return found
