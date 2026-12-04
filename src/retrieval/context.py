"""Prompt context from the hybrid search (CSS-51): the top pieces instead of the whole knowledge base.

Only the question text is used, as a search query. Nothing the caller says is ever written to the
index or to `src/knowledge/` (CSS-52, tests/test_retrieval_privacy.py).
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from src.knowledge_base import Source

from .index import SearchIndex

log = logging.getLogger(__name__)

TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "5"))
LANGS = ("de", "fr", "it")


def enabled() -> bool:
    """`RETRIEVAL=on` switches the answer step to retrieval. Default off: on 4 Dec it scored 63/80 against 72/80
    with the full context (docs/eval.md); switch it on again when an eval shows it is not worse."""
    return os.environ.get("RETRIEVAL", "off").lower() in ("on", "1", "true", "yes")


@lru_cache(maxsize=1)
def _index() -> SearchIndex | None:
    try:
        return SearchIndex.load()
    except Exception as error:  # no index built, or the model cannot be loaded: caller falls back
        log.warning("hybrid search unavailable, using the full context: %s", error)
        return None


@lru_cache(maxsize=1)
def _pieces() -> dict:
    idx = _index()
    return {c.chunk_id: c for c in idx.chunks} if idx else {}


def retrieve(text: str, lang: str, k: int = TOP_K) -> tuple[str, ...]:
    """Chunk ids of the top pieces for the question, in the caller's language (German if there is none).

    Empty when the search is unavailable or finds nothing; the answer step then keeps the full context.
    """
    idx = _index()
    if idx is None:
        return ()
    lang = lang if lang in LANGS and any(c.lang == lang for c in idx.chunks) else "de"
    try:
        return tuple(h.chunk.chunk_id for h in idx.search(text, k, lang=lang))
    except Exception as error:
        log.warning("hybrid search failed, using the full context: %s", error)
        return ()


def source_ids_of(piece_ids: tuple[str, ...]) -> list[str]:
    """Source ids of the pieces, in order of first appearance."""
    pieces = _pieces()
    return list(dict.fromkeys(pieces[p].source_id for p in piece_ids if p in pieces))


def build_piece_context(piece_ids: tuple[str, ...], sources: dict[str, Source]) -> str:
    """One <source> block per page with only the retrieved sections; cite by source id as before."""
    pieces = _pieces()
    by_source: dict[str, list[str]] = {}
    for p in piece_ids:
        c = pieces.get(p)
        if c:
            by_source.setdefault(c.source_id, []).append(f"## {c.heading}\n{c.text}" if c.heading else c.text)
    blocks = []
    for sid, parts in by_source.items():
        s = sources.get(sid)
        if s:
            blocks.append(
                f'<source id="{s.id}" title="{s.title}" url="{s.url}" retrieved="{s.retrieved_at}">\n'
                + "\n\n".join(parts)
                + "\n</source>"
            )
    return "\n\n".join(blocks)
