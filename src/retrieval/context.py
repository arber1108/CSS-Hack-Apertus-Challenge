"""Prompt context from the hybrid search (CSS-51): the top pieces instead of the whole knowledge base.

Only the question text is used, as a search query. Nothing the caller says is ever written to the
index or to `src/knowledge/` (CSS-52, tests/test_retrieval_privacy.py).
"""

from __future__ import annotations

import logging
import os
import re
import threading
from functools import lru_cache

from src.knowledge_base import Source

from .index import SearchIndex

log = logging.getLogger(__name__)

TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "5"))
LANGS = ("de", "fr", "it")


def enabled() -> bool:
    """Retrieval is the default (A/B of 4 Dec after the new BAG pages: 71/80 against 63/80 with the full
    context, 70B median 5.4 s against 7.2 s, docs/eval.md). `RETRIEVAL=off` returns to the full context."""
    return os.environ.get("RETRIEVAL", "on").lower() not in ("off", "0", "false", "no")


def warm_up() -> bool:
    """Load the index and bge-m3 and embed one query, so the first caller does not wait (~75 s on a laptop).

    Called at server start; returns False if the search is off or unavailable (the answer step then
    uses the full context)."""
    if not enabled():
        return False
    if _index() is None:
        return False
    _pieces()
    return True


_LOAD_LOCK = threading.Lock()  # warm-up thread and a first question must not load bge-m3 twice
_UNSET = object()
_loaded: object = _UNSET


def _index() -> SearchIndex | None:
    """The index with bge-m3 loaded (once per process; the model loads on its first query embedding)."""
    global _loaded
    if _loaded is _UNSET:
        with _LOAD_LOCK:
            if _loaded is _UNSET:
                try:
                    idx = SearchIndex.load()
                    if idx.embedder is not None and idx.embeddings is not None:
                        idx.embedder.encode(["Franchise"])  # loads the model now, under the lock
                    _loaded = idx
                except Exception as error:  # no index, or the model cannot be loaded: caller falls back
                    log.warning("hybrid search unavailable, using the full context: %s", error)
                    _loaded = None
    return _loaded  # type: ignore[return-value]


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


def pieces_matching(source_id: str, pattern: re.Pattern[str]) -> tuple[str, ...]:
    """Chunk ids of one page whose text matches `pattern`, in index order; empty without an index.

    For a rule a topic brief names (CSS-176): its piece goes into the prompt even when the search ranks
    other pieces higher. Selected by text, not by number, so a rebuilt index still finds it.
    """
    return tuple(cid for cid, c in _pieces().items() if c.source_id == source_id and pattern.search(c.text))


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
