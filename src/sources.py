"""Source list shown under every answer (CSS-37, docs/guardrails.md G3).

The answer call cites sources by ID (see src/knowledge_base.py); this module turns those IDs
into the `sources` field of the answer JSON (stage-2 §6), which the chat widget shows under
the bubble as title + link.

    sources = cite(["bag-kostenbeteiligung", "law-kvg-art-64"])
    # [{"id": "bag-kostenbeteiligung", "title": "...", "url": "https://...", "retrieved_at": "2026-12-04"}, ...]

Rules:
- Only IDs that exist in src/knowledge/index.json are listed. An unknown ID is dropped, never
  shown: the bot must not show a source it invented (G3 "Never"). Whether an answer without
  any valid source may be shown at all is decided in src/certainty.py (`no_source`).
- Order of first citation, no duplicates.
- `url` is only set for http(s) links. Some sources are repo files (e.g. the sample bills),
  they get `url: None` and the UI shows the title without a link.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

INDEX_FILE = Path(__file__).parent / "knowledge" / "index.json"


@lru_cache(maxsize=4)
def _index(index_file: Path) -> dict[str, dict]:
    return {e["id"]: e for e in json.loads(index_file.read_text(encoding="utf-8"))}


def _link(url: str | None) -> str | None:
    url = (url or "").strip()
    return url if url.startswith(("https://", "http://")) else None


def cite(source_ids: Iterable[str], index_file: Path = INDEX_FILE) -> list[dict]:
    """IDs cited by the answer -> list of {id, title, url, retrieved_at} for the answer JSON."""
    index = _index(index_file)
    out: list[dict] = []
    seen: set[str] = set()
    for sid in source_ids:
        entry = index.get(sid)
        if entry is None or sid in seen:
            continue
        seen.add(sid)
        out.append(
            {
                "id": sid,
                "title": entry.get("title", sid),
                "url": _link(entry.get("url")),
                "retrieved_at": entry.get("retrieved_at"),
            }
        )
    return out
