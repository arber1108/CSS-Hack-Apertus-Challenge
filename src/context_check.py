"""Is the expected source in the answer prompt? (CSS-104) Needs the search index, not Apertus.

    uv run --group search python -m src.context_check [--search-only]

`python -m src.retrieval check` asks whether the search alone finds an expected source in its top 5.
The answer prompt holds more than that: `select_context` always adds the main page of the caller's
language (`_CORE`, whole), the always-sources and the topic pages. This check counts a case as found
when an expected source is among the source IDs of the prompt, built exactly as the answer step does,
with the case's history (follow-ups such as t068). `--search-only` counts only the pages the search
found (with the follow-up query), to compare with `src.retrieval check`.
"""

from __future__ import annotations

import argparse
import os

from src import answer
from src.retrieval import context
from src.testset import load_cases

_LANG = {"gsw": "de", "de": "de", "fr": "fr", "it": "it", "en": "en"}


def _history(case: dict) -> list[dict[str, str]]:
    return [{"role": t["role"], "content": t.get("content", t.get("text", ""))} for t in case.get("history") or []]


def check(search_only: bool = False) -> tuple[int, int, list[dict]]:
    """(found, total, misses) over the text-set cases that expect an answer and list sources."""
    os.environ.setdefault("RETRIEVAL", "on")
    cases = [c for c in load_cases() if c.get("sources") and c["expected_behaviour"] == "answer"]
    misses = []
    for c in cases:
        ids, pieces = answer.select_context(c["input"], _LANG.get(c["language"], "de"), _history(c))
        got = context.source_ids_of(pieces) if search_only else ids
        if not set(c["sources"]) & set(got):
            misses.append({"id": c["id"], "input": c["input"], "expected": c["sources"], "got": got})
    return len(cases) - len(misses), len(cases), misses


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m src.context_check")
    p.add_argument("--search-only", action="store_true", help="count only the pages the search found")
    a = p.parse_args()
    if context._index() is None:
        raise SystemExit("no search index: uv run --group search python -m src.retrieval build")
    found, total, misses = check(a.search_only)
    print(f"{found}/{total} cases: an expected source is in the {'search hits' if a.search_only else 'answer prompt'}")
    for m in misses:
        print(f"  MISS {m['id']}: {m['input']}\n       expected {m['expected']}\n       got      {m['got']}")


if __name__ == "__main__":
    main()
