"""Does the search find the expected page? (CSS-53) Needs the index, not Apertus.

    uv run --group search python -m src.retrieval check [-k 5]

For every text-set case that expects an answer and lists sources, the question is searched like
the answer step does (top k, caller's language) and the case counts as found when one expected
source is among the hits (same rule as `answer_eval`). Prints the misses with what was found instead.
"""

from __future__ import annotations

from src.testset import load_cases

from .context import TOP_K
from .index import SearchIndex

_LANG = {"gsw": "de", "de": "de", "fr": "fr", "it": "it"}


def check(index: SearchIndex, k: int = TOP_K) -> tuple[int, int, list[dict]]:
    """(found, total, misses)."""
    cases = [c for c in load_cases() if c.get("sources") and c["expected_behaviour"] == "answer"]
    misses = []
    for c in cases:
        lang = _LANG.get(c["language"], "de")
        hits = index.search(c["input"], k, lang=lang)
        got = list(dict.fromkeys(h.chunk.source_id for h in hits))
        if not set(c["sources"]) & set(got):
            misses.append({"id": c["id"], "input": c["input"], "expected": c["sources"], "got": got})
    return len(cases) - len(misses), len(cases), misses
